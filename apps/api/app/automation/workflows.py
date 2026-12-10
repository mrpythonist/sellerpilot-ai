"""Multi-agent workflow runner (v1.1).

A workflow is a named sequence of steps. A step delegates to one
agent through the Phase 4 engine (start_agent_run, trigger
agent_handoff, sharing one correlation_id across the whole workflow),
or runs a deterministic service function from the inventory or
listing operations modules. After the steps, a finalize function
builds a persistent decision with the shared decision engine and,
when the recommendation needs a state change, an approval.

No step executes a state change. Execution happens only after a human
approves, through execute_approved_workflow_action, which re-checks
the permission engine and records the outcome, including
not_supported when no adapter can do the job.
"""

import time
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..agents.engine import start_agent_run
from ..agents.permissions import check_permission
from ..audit import write_audit
from ..models import (
    Approval,
    CompetitorSnapshot,
    Decision,
    ExecutionHistory,
    Listing,
    Organization,
    Product,
    ProductSupplierMapping,
    PurchaseOrder,
    Supplier,
    User,
    WorkflowRun,
    WorkflowStep,
)
from .decisions import build_decision, confidence_from_evidence

WORKFLOWS = {
    "supplier_price_increase": {
        "description": (
            "A supplier price increase is detected, margins are "
            "recalculated with the deterministic profit module, "
            "competitor prices are checked, and the decision engine "
            "evaluates alternatives before any action is proposed."
        ),
        "steps": [
            {"name": "detect_supplier_change", "agent": "supplier_intelligence"},
            {"name": "recalculate_profit", "agent": "profit_intelligence"},
            {"name": "check_competitor_prices", "agent": "competitor_intelligence"},
        ],
    },
    "inventory_reorder": {
        "description": (
            "A stock threshold trigger checks the level, forecasts the "
            "reorder quantity, compares suppliers, and prepares a "
            "purchase order for approval. Nothing is ordered until a "
            "human approves it."
        ),
        "steps": [
            {"name": "check_stock_threshold", "service": "check_stock_threshold"},
            {"name": "forecast_and_compare", "service": "forecast_and_compare"},
            {"name": "prepare_purchase_order", "service": "prepare_purchase_order"},
        ],
    },
    "listing_optimization": {
        "description": (
            "Scheduled listing analysis scores listings, competitor "
            "prices are compared, and change recommendations are "
            "prepared as drafts. Updates need approval, and an approved "
            "publish that no adapter supports is recorded as "
            "not_supported, never as done."
        ),
        "steps": [
            {"name": "analyze_listings", "service": "analyze_listings"},
            {"name": "compare_competitor_prices", "service": "compare_competitor_prices"},
        ],
    },
}


def _finish(run: WorkflowRun, status: str) -> None:
    run.status = status
    run.finished_at = datetime.now(timezone.utc)


def _run_step(db: Session, org: Organization, run: WorkflowRun, step_spec: dict, inputs: dict, context: dict) -> dict:
    """Run one workflow step and record it. Returns the step output."""
    from .inventory_ops import SERVICE_STEPS as INVENTORY_STEPS
    from .listing_ops import SERVICE_STEPS as LISTING_STEPS

    services = {**INVENTORY_STEPS, **LISTING_STEPS}
    step = WorkflowStep(
        workflow_run_id=run.id,
        step_name=step_spec["name"],
        agent_name=step_spec.get("agent"),
        status="running",
        input_json=inputs,
    )
    db.add(step)
    db.flush()
    started = time.monotonic()
    output: dict = {}
    try:
        if step_spec.get("agent"):
            agent_run = start_agent_run(
                db,
                org,
                step_spec["agent"],
                trigger="agent_handoff",
                inputs=inputs,
                correlation_id=run.correlation_id,
            )
            step.agent_run_id = agent_run.id
            output = dict(agent_run.output_json or {})
            output["_agent_run_status"] = agent_run.status
            if agent_run.status == "completed":
                step.status = "completed"
            elif agent_run.status == "waiting_approval":
                step.status = "waiting_approval"
            else:
                step.status = "failed"
                step.error_message = agent_run.error_message or f"Agent run ended {agent_run.status}."
        else:
            handler = services[step_spec["service"]]
            output = handler(db, org, run, inputs, context) or {}
            step.status = "completed"
    except Exception as exc:  # noqa: BLE001 - recorded on the step, not swallowed
        db.rollback()
        step = db.query(WorkflowStep).filter_by(id=step.id).first()
        step.status = "failed"
        step.error_message = str(exc)
        step.duration_ms = int((time.monotonic() - started) * 1000)
        db.flush()
        raise
    step.output_json = output
    step.duration_ms = int((time.monotonic() - started) * 1000)
    db.flush()
    return output


def run_workflow(
    db: Session,
    org: Organization,
    workflow_name: str,
    *,
    trigger: str = "manual",
    inputs: dict | None = None,
    event_id=None,
    user: User | None = None,
    correlation_id: str | None = None,
) -> WorkflowRun:
    """Start and run a workflow to its decision, or to waiting approval.

    The caller commits. A workflow that delegates to an agent run which
    pauses for approval stops with status waiting_approval; the run
    resumes through the normal approval flow, and the workflow run is
    finished by execute_approved_workflow_action or verify_workflow.
    """
    if workflow_name not in WORKFLOWS:
        raise ValueError(f"Unknown workflow: {workflow_name}.")
    definition = WORKFLOWS[workflow_name]
    # The plan limit for workflow executions is enforced before the
    # run is created: an organization at its monthly limit gets
    # PlanLimitExceeded instead of a run.
    from ..billing.service import enforce_limit, record_usage

    enforce_limit(db, org, "workflow_executions")
    run = WorkflowRun(
        organization_id=org.id,
        workflow_name=workflow_name,
        trigger=trigger,
        status="running",
        correlation_id=correlation_id or uuid.uuid4().hex,
        event_id=event_id,
        input_json=inputs or {},
    )
    db.add(run)
    db.flush()
    record_usage(db, org, "workflow_executions", 1)
    context: dict = {"steps": {}, "inputs": dict(inputs or {})}
    try:
        for step_spec in definition["steps"]:
            step_inputs = dict(inputs or {})
            step_inputs.update(context["steps"].get("previous_output") or {})
            output = _run_step(db, org, run, step_spec, step_inputs, context)
            context["steps"][step_spec["name"]] = output
            context["steps"]["previous_output"] = output
            step_row = (
                db.query(WorkflowStep)
                .filter_by(workflow_run_id=run.id, step_name=step_spec["name"])
                .order_by(WorkflowStep.created_at.desc())
                .first()
            )
            if step_row is not None and step_row.status == "waiting_approval":
                _finish(run, "waiting_approval")
                run.output_json = {"steps": context["steps"]}
                db.flush()
                return run
            if step_row is not None and step_row.status == "failed":
                run.error_code = "workflow_step_failed"
                run.error_message = step_row.error_message
                _finish(run, "failed")
                run.output_json = {"steps": context["steps"]}
                db.flush()
                return run
        finalize = _FINALIZERS[workflow_name]
        finalize(db, org, run, inputs or {}, context, user)
        db.flush()
    except Exception as exc:  # noqa: BLE001 - recorded on the run, not swallowed
        db.rollback()
        run = db.query(WorkflowRun).filter_by(id=run.id).first()
        run.error_code = "workflow_failed"
        run.error_message = str(exc)
        _finish(run, "failed")
        db.flush()
        raise
    return run


# ---------------------------------------------------------------------------
# Supplier price increase finalizer
# ---------------------------------------------------------------------------


def _price_to_restore_margin(
    old_selling_minor: int, old_net_minor: int, new_cost_minor: int, inputs: dict
) -> int | None:
    """Smallest selling price that restores the old net per unit.

    Steps up in 100 minor-unit increments from the old selling price.
    Fees are rate based, so the exact price is found by trying prices
    with the deterministic profit module, not by guessing a formula.
    Returns None when no price within twice the old price restores it.
    """
    from ..intelligence.profit import ProfitInputs, calculate_profit

    price = old_selling_minor
    for _ in range(200):
        result = calculate_profit(
            ProfitInputs(
                selling_price_minor=price,
                product_cost_minor=new_cost_minor,
            )
        )
        if result.net_contribution_minor >= old_net_minor:
            return price
        price += 100
        if price > old_selling_minor * 2:
            return None
    return None


def _record_no_action_execution(db, org, decision) -> None:
    """Record that a decision needed no action, so verification can confirm it.

    A decision that ends with "nothing to do" still gets an execution
    history row, verified, so verify_workflow can tell the difference
    between "verified as no action needed" and "never executed".
    """
    db.add(
        ExecutionHistory(
            organization_id=org.id,
            decision_id=decision.id,
            action_type="other",
            status="executed",
            result_json={"action": "none_required", "reason": "The decision required no state change."},
            verified=True,
            verified_at=datetime.now(timezone.utc),
        )
    )
    db.flush()


def _finalize_supplier_price_increase(db, org, run, inputs, context, user) -> None:
    from ..intelligence.inventory import evaluate_level
    from ..intelligence.profit import ProfitInputs, calculate_profit
    from .inventory_ops import compare_suppliers_for_product

    supplier_id = inputs.get("supplier_id")
    product_id = inputs.get("product_id")
    store_id = inputs.get("store_id")
    old_price = inputs.get("old_price_minor")
    new_price = inputs.get("new_price_minor")
    product = db.get(Product, uuid.UUID(str(product_id))) if product_id else None
    supplier = db.get(Supplier, uuid.UUID(str(supplier_id))) if supplier_id else None
    listing = None
    if product_id and store_id:
        listing = (
            db.query(Listing)
            .filter_by(organization_id=org.id, product_id=uuid.UUID(str(product_id)), store_id=uuid.UUID(str(store_id)))
            .first()
        )
    selling_price = listing.price_minor if listing is not None else None
    evidence: dict = {
        "supplier_id": supplier_id,
        "supplier_name": supplier.name if supplier else None,
        "product_id": product_id,
        "product_name": product.name if product else None,
        "old_price_minor": old_price,
        "new_price_minor": new_price,
        "selling_price_minor": selling_price,
        "supplier_step": context["steps"].get("detect_supplier_change", {}),
        "profit_step": context["steps"].get("recalculate_profit", {}),
        "competitor_step": context["steps"].get("check_competitor_prices", {}),
    }
    available = ["supplier_price_change"]
    if old_price is not None and new_price is not None and selling_price is not None:
        old_profit = calculate_profit(ProfitInputs(selling_price_minor=selling_price, product_cost_minor=old_price))
        new_profit = calculate_profit(ProfitInputs(selling_price_minor=selling_price, product_cost_minor=new_price))
        evidence["old_net_per_unit_minor"] = old_profit.net_contribution_minor
        evidence["new_net_per_unit_minor"] = new_profit.net_contribution_minor
        evidence["old_margin_bps"] = old_profit.margin_bps
        evidence["new_margin_bps"] = new_profit.margin_bps
        evidence["new_break_even_price_minor"] = new_profit.break_even_price_minor
        available.append("profit_recalculation")
    else:
        old_profit = None
        new_profit = None
    competitor_prices = []
    snapshots = (
        db.query(CompetitorSnapshot)
        .filter_by(organization_id=org.id)
        .order_by(CompetitorSnapshot.captured_at.desc())
        .limit(50)
        .all()
    )
    seen_trackings: set = set()
    for snapshot in snapshots:
        if snapshot.tracking_id in seen_trackings:
            continue
        seen_trackings.add(snapshot.tracking_id)
        if snapshot.price_minor is not None:
            competitor_prices.append(snapshot.price_minor)
    if competitor_prices:
        evidence["competitor_prices_minor"] = competitor_prices
        evidence["competitor_min_price_minor"] = min(competitor_prices)
        evidence["competitor_max_price_minor"] = max(competitor_prices)
        available.append("competitor_prices")
    alternatives: list[dict] = []
    if new_profit is not None:
        alternatives.append(
            {
                "action": "keep_supplier",
                "label": "Keep the supplier and absorb the new cost.",
                "net_per_unit_minor": new_profit.net_contribution_minor,
                "margin_bps": new_profit.margin_bps,
            }
        )
    alternative_supplier = None
    if product is not None and supplier_id is not None:
        comparisons = compare_suppliers_for_product(
            db, org, product.id, exclude_supplier_id=uuid.UUID(str(supplier_id))
        )
        if comparisons:
            best = comparisons[0]
            alternative_supplier = best
            if selling_price is not None and best.get("price_minor") is not None:
                alt_profit = calculate_profit(
                    ProfitInputs(selling_price_minor=selling_price, product_cost_minor=best["price_minor"])
                )
                alternatives.append(
                    {
                        "action": "switch_supplier",
                        "label": f"Switch to {best.get('supplier_name')} at {best['price_minor']} minor units.",
                        "net_per_unit_minor": alt_profit.net_contribution_minor,
                        "margin_bps": alt_profit.margin_bps,
                        "alternative_supplier_id": best.get("supplier_id"),
                        "alternative_supplier_product_id": best.get("supplier_product_id"),
                    }
                )
    restore_price = None
    if old_profit is not None and new_profit is not None and selling_price is not None:
        restore_price = _price_to_restore_margin(selling_price, old_profit.net_contribution_minor, new_price, inputs)
        if restore_price is not None:
            restore_profit = calculate_profit(
                ProfitInputs(selling_price_minor=restore_price, product_cost_minor=new_price)
            )
            alternatives.append(
                {
                    "action": "raise_price",
                    "label": f"Raise the selling price to {restore_price} minor units to restore the old margin.",
                    "net_per_unit_minor": restore_profit.net_contribution_minor,
                    "margin_bps": restore_profit.margin_bps,
                    "new_selling_price_minor": restore_price,
                }
            )
    evidence["alternatives"] = alternatives
    chosen = None
    if alternatives:
        executable = [alt for alt in alternatives if alt["action"] != "keep_supplier"]
        keep = next((alt for alt in alternatives if alt["action"] == "keep_supplier"), None)
        if keep is not None and keep["net_per_unit_minor"] >= 0:
            chosen = keep
        elif executable:
            chosen = max(executable, key=lambda alt: alt["net_per_unit_minor"])
        else:
            chosen = keep
    impact_minor = None
    impact_calculable = False
    if product is not None and store_id is not None and new_profit is not None and old_profit is not None:
        from ..models import InventoryLevel

        level = (
            db.query(InventoryLevel)
            .filter_by(
                organization_id=org.id,
                product_id=product.id,
                store_id=uuid.UUID(str(store_id)),
            )
            .first()
        )
        velocity = None
        if level is not None:
            velocity = evaluate_level(db, level).get("velocity_per_day")
        if velocity:
            impact_minor = int((new_profit.net_contribution_minor - old_profit.net_contribution_minor) * velocity * 30)
            impact_calculable = True
            evidence["velocity_per_day"] = velocity
    expected = ["supplier_price_change", "profit_recalculation", "competitor_prices"]
    confidence, confidence_reason = confidence_from_evidence(available, expected)
    risk_parts = []
    if "competitor_prices" not in available:
        risk_parts.append("No competitor prices were available, so the market check is missing.")
    if alternative_supplier is None and chosen is not None and chosen["action"] == "keep_supplier":
        risk_parts.append("No alternative supplier was found in stored data, so switching is not an option.")
    if chosen is not None and chosen["action"] == "raise_price" and competitor_prices:
        if chosen.get("new_selling_price_minor", 0) > max(competitor_prices):
            risk_parts.append("The raised price is above every tracked competitor price.")
    risk_parts.append("Publishing and price updates are not supported by any marketplace adapter yet.")
    if chosen is None:
        analysis = (
            "The supplier price change could not be evaluated: no selling price is stored for this product, "
            "so no margin could be calculated."
        )
        recommendation = "No action can be recommended. Store a selling price for the product first."
        decision, _approval = build_decision(
            db,
            org,
            trigger="supplier_price_change",
            evidence=evidence,
            data_sources=["supplier_prices", "listings", "competitor_snapshots"],
            analysis=analysis,
            recommendation=recommendation,
            confidence=confidence,
            confidence_reason=confidence_reason,
            estimated_financial_impact_minor=None,
            financial_impact_calculable=False,
            risk_assessment=" ".join(risk_parts),
            required_permission="execute",
            workflow_run_id=run.id,
        )
        decision.execution_status = "executed"
        decision.verification_result = "No action was required or possible, so nothing was executed."
        _record_no_action_execution(db, org, decision)
        run.decision_id = decision.id
        run.output_json = {"decision_id": str(decision.id), "alternatives": alternatives, "chosen_action": None}
        _finish(run, "completed")
        return
    action = chosen["action"]
    if action == "keep_supplier":
        analysis = (
            f"The supplier price moved from {old_price} to {new_price} minor units. "
            f"At the stored selling price of {selling_price}, the net per unit is "
            f"{new_profit.net_contribution_minor} minor units, still non-negative, so absorbing the change "
            "keeps the listing profitable."
        )
        recommendation = "Keep the current supplier and absorb the new cost. No price change and no supplier switch."
        decision, _approval = build_decision(
            db,
            org,
            trigger="supplier_price_change",
            evidence=evidence,
            data_sources=["supplier_prices", "listings", "competitor_snapshots"],
            analysis=analysis,
            recommendation=recommendation,
            confidence=confidence,
            confidence_reason=confidence_reason,
            estimated_financial_impact_minor=impact_minor,
            financial_impact_calculable=impact_calculable,
            risk_assessment=" ".join(risk_parts),
            required_permission="execute",
            workflow_run_id=run.id,
        )
        decision.execution_status = "executed"
        decision.verification_result = "No action was required: the supplier was kept and nothing was changed."
        _record_no_action_execution(db, org, decision)
        run.decision_id = decision.id
        run.output_json = {
            "decision_id": str(decision.id),
            "alternatives": alternatives,
            "chosen_action": "keep_supplier",
        }
        _finish(run, "completed")
        return
    action_type = "supplier_switch" if action == "switch_supplier" else "price_change"
    analysis = (
        f"The supplier price moved from {old_price} to {new_price} minor units. "
        f"Keeping the supplier leaves a net of {new_profit.net_contribution_minor} minor units per unit. "
        f"The recommended alternative is: {chosen['label']}"
    )
    recommendation = f"{chosen['label']} This needs human approval before anything changes."
    payload = {
        "chosen_action": action,
        "product_id": str(product.id) if product else None,
        "store_id": str(store_id) if store_id else None,
        "supplier_id": str(supplier_id) if supplier_id else None,
        "new_price_minor": new_price,
        "new_selling_price_minor": chosen.get("new_selling_price_minor"),
        "alternative_supplier_id": chosen.get("alternative_supplier_id"),
        "alternative_supplier_product_id": chosen.get("alternative_supplier_product_id"),
    }
    decision, _approval = build_decision(
        db,
        org,
        trigger="supplier_price_change",
        evidence=evidence,
        data_sources=["supplier_prices", "listings", "competitor_snapshots"],
        analysis=analysis,
        recommendation=recommendation,
        confidence=confidence,
        confidence_reason=confidence_reason,
        estimated_financial_impact_minor=impact_minor,
        financial_impact_calculable=impact_calculable,
        risk_assessment=" ".join(risk_parts),
        required_permission="execute",
        action_type=action_type,
        action_payload=payload,
        requires_approval=True,
        requested_by=user,
        workflow_run_id=run.id,
    )
    run.decision_id = decision.id
    run.output_json = {"decision_id": str(decision.id), "alternatives": alternatives, "chosen_action": action}
    _finish(run, "waiting_approval")


def _finalize_inventory_reorder(db, org, run, inputs, context, user) -> None:
    purchase_order = context["steps"].get("prepare_purchase_order", {})
    po_id = purchase_order.get("purchase_order_id")
    recommendation = context["steps"].get("forecast_and_compare", {})
    if not po_id:
        decision, _approval = build_decision(
            db,
            org,
            trigger="stock_threshold",
            evidence={"recommendation": recommendation, "inputs": inputs},
            data_sources=["inventory_levels", "orders", "supplier_prices"],
            analysis=(
                "No purchase order could be prepared: the stock check found no item below threshold, "
                "or no supplier price is stored."
            ),
            recommendation="No order is recommended. Check the stored inventory levels and supplier prices.",
            confidence=0.0,
            confidence_reason="No reorder recommendation was produced, so there is nothing to decide on.",
            estimated_financial_impact_minor=None,
            financial_impact_calculable=False,
            risk_assessment="No order was prepared, so no money is at risk.",
            required_permission="execute",
            workflow_run_id=run.id,
        )
        decision.execution_status = "executed"
        decision.verification_result = "No action was required: no purchase order was prepared."
        _record_no_action_execution(db, org, decision)
        run.decision_id = decision.id
        run.output_json = {"decision_id": str(decision.id), "purchase_order_id": None}
        _finish(run, "completed")
        return
    po = db.get(PurchaseOrder, uuid.UUID(str(po_id)))
    supplier = db.get(Supplier, po.supplier_id) if po is not None else None
    evidence = {
        "purchase_order_id": po_id,
        "supplier_id": str(po.supplier_id) if po is not None else None,
        "supplier_name": supplier.name if supplier else None,
        "total_minor": po.total_minor if po is not None else None,
        "currency_code": po.currency_code if po is not None else None,
        "recommendation": recommendation,
        "stock_check": context["steps"].get("check_stock_threshold", {}),
    }
    expected = ["stock_level", "reorder_forecast", "supplier_comparison"]
    available = []
    if recommendation.get("available") is not None:
        available.append("stock_level")
    if recommendation.get("recommended_quantity"):
        available.append("reorder_forecast")
    if recommendation.get("supplier_comparison"):
        available.append("supplier_comparison")
    confidence, confidence_reason = confidence_from_evidence(available, expected)
    total = po.total_minor if po is not None else 0
    impact = recommendation.get("expected_margin_minor")
    decision, _approval = build_decision(
        db,
        org,
        trigger="stock_threshold",
        evidence=evidence,
        data_sources=["inventory_levels", "orders", "supplier_prices", "products"],
        analysis=(
            f"Stock for {recommendation.get('product_name')} is below threshold: "
            f"{recommendation.get('available')} units available, "
            f"{recommendation.get('days_of_inventory')} days of stock, "
            f"reorder quantity {recommendation.get('recommended_quantity')} from "
            f"{supplier.name if supplier else 'an unknown supplier'} "
            f"for a total of {total} minor units."
        ),
        recommendation=(
            f"Approve the purchase order of {total} minor units. The supplier is not contacted by any adapter; "
            "the seller sends the order outside the system."
        ),
        confidence=confidence,
        confidence_reason=confidence_reason,
        estimated_financial_impact_minor=impact if isinstance(impact, int) else None,
        financial_impact_calculable=isinstance(impact, int),
        risk_assessment=(
            "The order total is checked against the spending limit before approval can be granted. "
            "The supplier is not contacted automatically, so delivery depends on the seller sending the order."
        ),
        required_permission="execute",
        action_type="purchase",
        action_payload={"purchase_order_id": po_id, "chosen_action": "purchase"},
        requires_approval=True,
        requested_by=user,
        workflow_run_id=run.id,
    )
    if po is not None:
        po.approval_id = _approval.id if _approval is not None else None
        po.decision_id = decision.id
        po.status = "pending_approval"
    run.decision_id = decision.id
    run.output_json = {"decision_id": str(decision.id), "purchase_order_id": po_id, "chosen_action": "purchase"}
    _finish(run, "waiting_approval")


def _finalize_listing_optimization(db, org, run, inputs, context, user) -> None:
    analysis_step = context["steps"].get("analyze_listings", {})
    drafts = analysis_step.get("drafts", [])
    scores = analysis_step.get("scores", [])
    comparison = context["steps"].get("compare_competitor_prices", {})
    if not drafts:
        decision, _approval = build_decision(
            db,
            org,
            trigger="schedule",
            evidence={"scores": scores, "comparison": comparison, "inputs": inputs},
            data_sources=["listings", "products", "competitor_snapshots"],
            analysis=(
                f"Scheduled listing analysis scored {len(scores)} listings and found none below the quality "
                "threshold, so no drafts were prepared."
            ),
            recommendation="No listing changes are needed right now.",
            confidence=0.9 if scores else 0.0,
            confidence_reason="Scores are deterministic from stored listing and product fields."
            if scores
            else "No listings were scored.",
            estimated_financial_impact_minor=None,
            financial_impact_calculable=False,
            risk_assessment="No changes were proposed, so no listing is at risk.",
            required_permission="execute",
            workflow_run_id=run.id,
        )
        decision.execution_status = "executed"
        decision.verification_result = "No action was required: no drafts were prepared."
        _record_no_action_execution(db, org, decision)
        run.decision_id = decision.id
        run.output_json = {"decision_id": str(decision.id), "draft_ids": [], "chosen_action": None}
        _finish(run, "completed")
        return
    average_score = round(sum(row.get("score", 0) for row in scores) / len(scores)) if scores else 0
    decision, _approval = build_decision(
        db,
        org,
        trigger="schedule",
        evidence={"scores": scores, "drafts": drafts, "comparison": comparison, "inputs": inputs},
        data_sources=["listings", "products", "competitor_snapshots"],
        analysis=(
            f"Scheduled listing analysis scored {len(scores)} listings (average score {average_score}) "
            f"and prepared {len(drafts)} change drafts for listings below the quality threshold. "
            f"Competitor prices were compared for the affected products."
        ),
        recommendation=(
            "Review the drafts in the Approval Centre. Publishing needs approval for each draft, and no adapter "
            "supports publishing yet, so an approved publish is recorded as not supported."
        ),
        confidence=0.9,
        confidence_reason="Scores are deterministic from stored listing and product fields.",
        estimated_financial_impact_minor=None,
        financial_impact_calculable=False,
        risk_assessment=(
            "Drafts are built from stored fields only. Publishing is not supported by any adapter yet, "
            "so an approved publish is recorded as not supported rather than claimed as done."
        ),
        required_permission="execute",
        action_type="listing_publish",
        action_payload={"draft_ids": [draft["draft_id"] for draft in drafts], "chosen_action": "listing_publish"},
        requires_approval=True,
        requested_by=user,
        workflow_run_id=run.id,
    )
    run.decision_id = decision.id
    run.output_json = {
        "decision_id": str(decision.id),
        "draft_ids": [draft["draft_id"] for draft in drafts],
        "chosen_action": "listing_publish",
    }
    _finish(run, "waiting_approval")


_FINALIZERS = {
    "supplier_price_increase": _finalize_supplier_price_increase,
    "inventory_reorder": _finalize_inventory_reorder,
    "listing_optimization": _finalize_listing_optimization,
}


# ---------------------------------------------------------------------------
# Approved execution and verification
# ---------------------------------------------------------------------------


def _record_execution(db, org, *, decision, approval, action_type, status, result, verified, agent_run_id=None):
    history = ExecutionHistory(
        organization_id=org.id,
        agent_run_id=agent_run_id,
        decision_id=decision.id if decision is not None else None,
        approval_id=approval.id if approval is not None else None,
        action_type=action_type,
        status=status,
        result_json=result,
        verified=verified,
        verified_at=datetime.now(timezone.utc) if verified else None,
    )
    db.add(history)
    db.flush()
    return history


def execute_approved_workflow_action(
    db: Session, org: Organization, run: WorkflowRun, approval: Approval, user: User | None = None
) -> dict:
    """Execute the action a human approved for a workflow run.

    The permission check runs again here, with approval_granted=True.
    A denied check leaves the workflow waiting and records the denial.
    Every outcome is written to execution history and to the decision,
    and the workflow run is finished with the verification result.
    """
    from .listing_ops import attempt_publish_draft

    decision = db.get(Decision, run.decision_id) if run.decision_id else None
    payload = dict(approval.action_payload_json or {})
    chosen = payload.get("chosen_action") or approval.action_type
    result: dict = {"chosen_action": chosen}
    if run.workflow_name == "supplier_price_increase":
        if chosen == "switch_supplier":
            check = check_permission(
                db,
                organization_id=org.id,
                agent_name="supplier_intelligence",
                action_type="supplier_switch",
                approval_granted=True,
            )
            if not check["allowed"]:
                result.update({"executed": False, "reason": check["reason"]})
                if decision is not None:
                    decision.execution_status = "failed"
                    decision.verification_result = f"Execution was denied: {check['reason']}"
                _record_execution(
                    db,
                    org,
                    decision=decision,
                    approval=approval,
                    action_type="supplier_switch",
                    status="denied",
                    result=result,
                    verified=False,
                )
                _finish(run, "failed")
                run.output_json = {**run.output_json, "execution": result}
                return result
            product_id = payload.get("product_id")
            old_supplier_id = payload.get("supplier_id")
            alt_supplier_id = payload.get("alternative_supplier_id")
            alt_supplier_product_id = payload.get("alternative_supplier_product_id")
            # The switch is a change to our own stored sourcing data:
            # the old supplier's mapping for this product is removed
            # and the alternative supplier's mapping is recorded.
            # ProductSupplierMapping has no primary flag, so the set of
            # mappings is the sourcing record. The supplier itself is
            # never deleted, and no adapter is contacted.
            old_mappings = (
                db.query(ProductSupplierMapping)
                .filter_by(
                    organization_id=org.id,
                    product_id=uuid.UUID(str(product_id)),
                    supplier_id=uuid.UUID(str(old_supplier_id)),
                )
                .all()
            )
            for mapping in old_mappings:
                db.delete(mapping)
            new_mapping = (
                db.query(ProductSupplierMapping)
                .filter_by(
                    organization_id=org.id,
                    product_id=uuid.UUID(str(product_id)),
                    supplier_id=uuid.UUID(str(alt_supplier_id)),
                )
                .first()
            )
            if new_mapping is None:
                new_mapping = ProductSupplierMapping(
                    organization_id=org.id,
                    product_id=uuid.UUID(str(product_id)),
                    supplier_id=uuid.UUID(str(alt_supplier_id)),
                    supplier_product_id=alt_supplier_product_id,
                    match_type="manual",
                    match_confidence=1.0,
                )
                db.add(new_mapping)
            db.flush()
            old_remaining = (
                db.query(ProductSupplierMapping)
                .filter_by(
                    organization_id=org.id,
                    product_id=uuid.UUID(str(product_id)),
                    supplier_id=uuid.UUID(str(old_supplier_id)),
                )
                .count()
            )
            new_present = (
                db.query(ProductSupplierMapping)
                .filter_by(
                    organization_id=org.id,
                    product_id=uuid.UUID(str(product_id)),
                    supplier_id=uuid.UUID(str(alt_supplier_id)),
                )
                .first()
            )
            verified = old_remaining == 0 and new_present is not None
            result.update(
                {
                    "executed": True,
                    "verified": verified,
                    "supplier_id": alt_supplier_id,
                    "removed_mappings": len(old_mappings),
                }
            )
            if decision is not None:
                decision.execution_status = "executed" if verified else "unverified"
                decision.verification_result = (
                    "The product's supplier mapping now points to the alternative supplier; "
                    "the old supplier's mapping for this product was removed."
                    if verified
                    else "The supplier mapping could not be verified after the switch."
                )
            _record_execution(
                db,
                org,
                decision=decision,
                approval=approval,
                action_type="supplier_switch",
                status="executed",
                result=result,
                verified=verified,
            )
            write_audit(
                db,
                action="automation.supplier_switch",
                resource_type="workflow_run",
                resource_id=str(run.id),
                result="executed",
                organization_id=org.id,
                user_id=user.id if user else None,
                details=result,
            )
        elif chosen == "raise_price":
            check = check_permission(
                db,
                organization_id=org.id,
                agent_name="listing_optimization",
                action_type="price_change",
                approval_granted=True,
            )
            if not check["allowed"]:
                result.update({"executed": False, "reason": check["reason"]})
                if decision is not None:
                    decision.execution_status = "failed"
                    decision.verification_result = f"Execution was denied: {check['reason']}"
                _record_execution(
                    db,
                    org,
                    decision=decision,
                    approval=approval,
                    action_type="price_change",
                    status="denied",
                    result=result,
                    verified=False,
                )
                _finish(run, "failed")
                run.output_json = {**run.output_json, "execution": result}
                return result
            result.update(
                {
                    "executed": False,
                    "status": "not_supported",
                    "reason": "No marketplace adapter supports price updates yet. The listing was not changed.",
                }
            )
            if decision is not None:
                decision.execution_status = "unverified"
                decision.verification_result = (
                    "Price update is not supported by any marketplace adapter yet. The listing was not changed."
                )
            _record_execution(
                db,
                org,
                decision=decision,
                approval=approval,
                action_type="price_change",
                status="not_supported",
                result=result,
                verified=False,
            )
        else:
            result.update({"executed": False, "reason": f"Unknown chosen action: {chosen}."})
            if decision is not None:
                decision.execution_status = "failed"
                decision.verification_result = result["reason"]
    elif run.workflow_name == "inventory_reorder":
        from .inventory_ops import execute_purchase_order

        po_id = payload.get("purchase_order_id")
        po = db.get(PurchaseOrder, uuid.UUID(str(po_id))) if po_id else None
        if po is None:
            result.update({"executed": False, "reason": "The purchase order no longer exists."})
            if decision is not None:
                decision.execution_status = "failed"
                decision.verification_result = result["reason"]
            _finish(run, "failed")
            run.output_json = {**run.output_json, "execution": result}
            db.flush()
            return result
        po_result = execute_purchase_order(db, org, po, approval=approval, decision=decision, user=user)
        result.update(po_result)
        if not po_result.get("executed"):
            _finish(run, "failed")
            run.output_json = {**run.output_json, "execution": result}
            db.flush()
            return result
    elif run.workflow_name == "listing_optimization":
        draft_ids = payload.get("draft_ids") or []
        outcomes = []
        for draft_id in draft_ids:
            outcomes.append(attempt_publish_draft(db, org, draft_id, approval=approval, decision=decision, user=user))
        all_verified = bool(outcomes) and all(row.get("verified") for row in outcomes)
        result.update({"executed": True, "drafts": outcomes, "verified": all_verified})
        if decision is not None:
            denied = next((row for row in outcomes if row.get("result") == "denied"), None)
            not_supported = any(row.get("result") == "not_supported" for row in outcomes)
            if denied is not None:
                decision.execution_status = "failed"
                decision.verification_result = (
                    f"Execution was denied: {denied.get('reason', 'permission check failed')}."
                )
            elif not_supported:
                decision.execution_status = "unverified"
                decision.verification_result = (
                    "Publishing is not supported by any marketplace adapter yet. "
                    "The drafts are recorded as publish_failed and the listings were not changed."
                )
            elif all_verified:
                decision.execution_status = "executed"
                decision.verification_result = "Every approved draft was published and verified."
            else:
                decision.execution_status = "unverified"
                decision.verification_result = "The publish results could not be verified against the listings."
    else:
        result.update({"executed": False, "reason": f"No execution handler for workflow {run.workflow_name}."})
        if decision is not None:
            decision.execution_status = "failed"
            decision.verification_result = result["reason"]
    _finish(run, "completed" if result.get("executed") or result.get("status") == "not_supported" else "failed")
    run.output_json = {**run.output_json, "execution": result}
    db.flush()
    return result


def verify_workflow(db: Session, org: Organization, run: WorkflowRun) -> dict:
    """Re-read the workflow's decision and execution rows and verify them.

    Verification means re-reading stored rows, never trusting the
    in-memory result. A workflow whose decision has no execution
    history yet is reported as unverified.
    """
    decision = db.get(Decision, run.decision_id) if run.decision_id else None
    history = []
    if decision is not None:
        history = (
            db.query(ExecutionHistory)
            .filter_by(organization_id=org.id, decision_id=decision.id)
            .order_by(ExecutionHistory.created_at.asc())
            .all()
        )
    if decision is None:
        return {"verified": False, "reason": "The workflow has no decision to verify."}
    if not history:
        return {
            "verified": False,
            "reason": "No execution history exists for this decision, so nothing can be verified.",
            "execution_status": decision.execution_status,
            "verification_result": decision.verification_result,
        }
    verified = all(row.verified for row in history)
    summary = {
        "verified": verified,
        "execution_status": decision.execution_status,
        "verification_result": decision.verification_result,
        "executions": [
            {"action_type": row.action_type, "status": row.status, "verified": row.verified} for row in history
        ],
    }
    return summary
