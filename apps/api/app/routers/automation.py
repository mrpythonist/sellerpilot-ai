"""Automation, workflows, and purchase orders (v1.1).

Workflow approvals live here, not in the decisions router: a
workflow approval has no agent run to resume, so approving it
executes the workflow's approved action through
execute_approved_workflow_action, which re-checks permissions and
records the outcome. The decisions router's approval endpoints are
only for approvals tied to a waiting agent run.
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..audit import write_audit
from ..automation import (
    WORKFLOWS,
    execute_approved_workflow_action,
    process_event,
    record_event,
    run_workflow,
    verify_workflow,
)
from ..automation.decisions import build_decision, confidence_from_evidence
from ..automation.inventory_ops import (
    build_purchase_recommendation,
    cancel_purchase_order,
    create_purchase_order,
    receive_purchase_order,
)
from ..automation.listing_ops import create_rollback_draft, verify_listing_change
from ..billing.service import PlanLimitExceeded
from ..database import get_db
from ..deps import get_current_user, get_organization, require_min_role
from ..intelligence.profit import ProfitInputs, calculate_profit
from ..models import (
    Approval,
    AutomationEvent,
    AutomationRule,
    AutomationSettings,
    Decision,
    Listing,
    ListingDraft,
    Organization,
    OrganizationMembership,
    Product,
    PurchaseOrder,
    PurchaseOrderItem,
    Supplier,
    SupplierProduct,
    User,
    WorkflowRun,
    WorkflowStep,
)
from ..schemas import (
    ApprovalDecisionIn,
    AutomationEventIn,
    AutomationRuleIn,
    AutomationRuleUpdateIn,
    AutomationSettingsIn,
    PurchaseOrderCreateIn,
    WorkflowRunIn,
)
from .agents import _decision_out
from .decisions import _approval_out

router = APIRouter(prefix="/api/v1/automation", tags=["automation"])

TRIGGER_TYPES = (
    "supplier_price_change",
    "stock_threshold",
    "listing_quality",
    "competitor_price_change",
    "order_exception",
    "schedule",
)


def _rule_out(rule: AutomationRule) -> dict:
    return {
        "id": str(rule.id),
        "organization_id": str(rule.organization_id),
        "name": rule.name,
        "trigger_type": rule.trigger_type,
        "enabled": rule.enabled,
        "priority": rule.priority,
        "condition_json": rule.condition_json,
        "action_json": rule.action_json,
        "created_at": rule.created_at.isoformat(),
        "updated_at": rule.updated_at.isoformat(),
    }


def _event_out(event: AutomationEvent) -> dict:
    return {
        "id": str(event.id),
        "organization_id": str(event.organization_id),
        "event_type": event.event_type,
        "source_type": event.source_type,
        "source_id": event.source_id,
        "payload_json": event.payload_json,
        "status": event.status,
        "processed_at": event.processed_at.isoformat() if event.processed_at else None,
        "error_message": event.error_message,
        "created_at": event.created_at.isoformat(),
    }


def _workflow_out(run: WorkflowRun, db: Session) -> dict:
    steps = db.query(WorkflowStep).filter_by(workflow_run_id=run.id).order_by(WorkflowStep.created_at.asc()).all()
    return {
        "id": str(run.id),
        "organization_id": str(run.organization_id),
        "workflow_name": run.workflow_name,
        "trigger": run.trigger,
        "status": run.status,
        "correlation_id": run.correlation_id,
        "event_id": str(run.event_id) if run.event_id else None,
        "input_json": run.input_json,
        "output_json": run.output_json,
        "decision_id": str(run.decision_id) if run.decision_id else None,
        "error_code": run.error_code,
        "error_message": run.error_message,
        "started_at": run.started_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "steps": [
            {
                "id": str(step.id),
                "step_name": step.step_name,
                "agent_name": step.agent_name,
                "agent_run_id": str(step.agent_run_id) if step.agent_run_id else None,
                "status": step.status,
                "input_json": step.input_json,
                "output_json": step.output_json,
                "duration_ms": step.duration_ms,
                "error_message": step.error_message,
            }
            for step in steps
        ],
    }


def _purchase_order_out(po: PurchaseOrder, db: Session) -> dict:
    items = db.query(PurchaseOrderItem).filter_by(purchase_order_id=po.id).all()
    supplier = db.get(Supplier, po.supplier_id) if po.supplier_id else None
    return {
        "id": str(po.id),
        "organization_id": str(po.organization_id),
        "supplier_id": str(po.supplier_id),
        "supplier_name": supplier.name if supplier else None,
        "store_id": str(po.store_id) if po.store_id else None,
        "status": po.status,
        "total_minor": po.total_minor,
        "currency_code": po.currency_code,
        "approval_id": str(po.approval_id) if po.approval_id else None,
        "decision_id": str(po.decision_id) if po.decision_id else None,
        "notes": po.notes,
        "created_at": po.created_at.isoformat(),
        "updated_at": po.updated_at.isoformat(),
        "items": [
            {
                "id": str(item.id),
                "product_id": str(item.product_id),
                "variant_id": str(item.variant_id) if item.variant_id else None,
                "quantity": item.quantity,
                "unit_cost_minor": item.unit_cost_minor,
                "total_minor": item.total_minor,
            }
            for item in items
        ],
    }


def _settings_out(settings: AutomationSettings) -> dict:
    return {
        "id": str(settings.id),
        "organization_id": str(settings.organization_id),
        "enabled": settings.enabled,
        "auto_execute_limit_minor": settings.auto_execute_limit_minor,
        "notify_on_decision": settings.notify_on_decision,
        "updated_at": settings.updated_at.isoformat(),
    }


def _get_settings(db: Session, org: Organization) -> AutomationSettings:
    settings = db.query(AutomationSettings).filter_by(organization_id=org.id).first()
    if settings is None:
        settings = AutomationSettings(organization_id=org.id)
        db.add(settings)
        db.flush()
    return settings


# ---------------------------------------------------------------------------
# Workflows
# ---------------------------------------------------------------------------


@router.get("/workflows")
def list_workflows(
    organization_id: uuid.UUID,
    workflow_name: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    query = db.query(WorkflowRun).filter_by(organization_id=org.id)
    if workflow_name:
        query = query.filter_by(workflow_name=workflow_name)
    if status:
        query = query.filter_by(status=status)
    runs = query.order_by(WorkflowRun.started_at.desc()).limit(limit).all()
    return {
        "data": [_workflow_out(run, db) for run in runs],
        "workflows": {name: definition["description"] for name, definition in WORKFLOWS.items()},
    }


@router.get("/workflows/{run_id}")
def get_workflow(
    run_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    run = db.query(WorkflowRun).filter_by(id=run_id, organization_id=org.id).first()
    if run is None:
        raise HTTPException(status_code=404, detail="Workflow run not found.")
    return {"data": _workflow_out(run, db)}


@router.post("/workflows/run", status_code=201)
def start_workflow(
    payload: WorkflowRunIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.workflow_name not in WORKFLOWS:
        raise HTTPException(status_code=400, detail=f"Unknown workflow: {payload.workflow_name}.")
    try:
        run = run_workflow(db, org, payload.workflow_name, trigger=payload.trigger, inputs=payload.inputs, user=user)
    except PlanLimitExceeded as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    db.refresh(run)
    write_audit(
        db,
        action="automation.workflow_started",
        resource_type="workflow_run",
        resource_id=str(run.id),
        result=run.status,
        organization_id=org.id,
        user_id=user.id,
        details={"workflow_name": run.workflow_name, "trigger": run.trigger},
    )
    db.commit()
    return {"data": _workflow_out(run, db)}


@router.post("/workflows/{run_id}/cancel")
def cancel_workflow(
    run_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = db.query(WorkflowRun).filter_by(id=run_id, organization_id=org.id).first()
    if run is None:
        raise HTTPException(status_code=404, detail="Workflow run not found.")
    if run.status not in ("running", "waiting_approval"):
        raise HTTPException(status_code=409, detail=f"Workflow run is {run.status} and cannot be cancelled.")
    run.status = "cancelled"
    run.finished_at = datetime.now(timezone.utc)
    decision = db.get(Decision, run.decision_id) if run.decision_id else None
    if decision is not None:
        pending = db.query(Approval).filter_by(decision_id=decision.id, status="pending").all()
        for approval in pending:
            approval.status = "rejected"
            approval.decided_by_user_id = user.id
            approval.decided_at = datetime.now(timezone.utc)
            approval.decision_reason = "Workflow run was cancelled."
        if decision.execution_status == "pending":
            decision.execution_status = "rejected"
            decision.verification_result = "The workflow run was cancelled before execution."
    db.commit()
    db.refresh(run)
    return {"data": _workflow_out(run, db)}


@router.get("/workflows/{run_id}/verify")
def verify_workflow_run(
    run_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    run = db.query(WorkflowRun).filter_by(id=run_id, organization_id=org.id).first()
    if run is None:
        raise HTTPException(status_code=404, detail="Workflow run not found.")
    return {"data": verify_workflow(db, org, run)}


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------


@router.get("/rules")
def list_rules(
    organization_id: uuid.UUID,
    trigger_type: str | None = Query(default=None),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    query = db.query(AutomationRule).filter_by(organization_id=org.id)
    if trigger_type:
        query = query.filter_by(trigger_type=trigger_type)
    rules = query.order_by(AutomationRule.priority.desc(), AutomationRule.created_at.asc()).all()
    return {"data": [_rule_out(rule) for rule in rules]}


@router.post("/rules", status_code=201)
def create_rule(
    payload: AutomationRuleIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.trigger_type not in TRIGGER_TYPES:
        raise HTTPException(status_code=400, detail=f"Unknown trigger type: {payload.trigger_type}.")
    if not isinstance(payload.action_json, dict) or payload.action_json.get("workflow") not in WORKFLOWS:
        raise HTTPException(
            status_code=400,
            detail='action_json must name a known workflow, for example {"workflow": "inventory_reorder"}.',
        )
    existing = db.query(AutomationRule).filter_by(organization_id=org.id, name=payload.name).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="A rule with this name already exists.")
    rule = AutomationRule(
        organization_id=org.id,
        name=payload.name,
        trigger_type=payload.trigger_type,
        enabled=payload.enabled,
        priority=payload.priority,
        condition_json=payload.condition_json,
        action_json=payload.action_json,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return {"data": _rule_out(rule)}


@router.patch("/rules/{rule_id}")
def update_rule(
    rule_id: uuid.UUID,
    payload: AutomationRuleUpdateIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rule = db.query(AutomationRule).filter_by(id=rule_id, organization_id=org.id).first()
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found.")
    updates = payload.model_dump(exclude_unset=True)
    if "trigger_type" in updates and updates["trigger_type"] not in TRIGGER_TYPES:
        raise HTTPException(status_code=400, detail=f"Unknown trigger type: {updates['trigger_type']}.")
    if "action_json" in updates:
        action = updates["action_json"] or {}
        if not isinstance(action, dict) or action.get("workflow") not in WORKFLOWS:
            raise HTTPException(status_code=400, detail="action_json must name a known workflow.")
    for field, value in updates.items():
        setattr(rule, field, value)
    db.commit()
    db.refresh(rule)
    return {"data": _rule_out(rule)}


@router.delete("/rules/{rule_id}")
def delete_rule(
    rule_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rule = db.query(AutomationRule).filter_by(id=rule_id, organization_id=org.id).first()
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found.")
    db.delete(rule)
    db.commit()
    return {"data": {"deleted": True, "id": str(rule_id)}}


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------


@router.get("/events")
def list_events(
    organization_id: uuid.UUID,
    event_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    query = db.query(AutomationEvent).filter_by(organization_id=org.id)
    if event_type:
        query = query.filter_by(event_type=event_type)
    if status:
        query = query.filter_by(status=status)
    events = query.order_by(AutomationEvent.created_at.desc()).limit(limit).all()
    return {"data": [_event_out(event) for event in events]}


@router.post("/events", status_code=201)
def ingest_event(
    payload: AutomationEventIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.event_type not in TRIGGER_TYPES:
        raise HTTPException(status_code=400, detail=f"Unknown event type: {payload.event_type}.")
    event, created = record_event(
        db,
        org,
        event_type=payload.event_type,
        source_type=payload.source_type,
        source_id=payload.source_id,
        payload=payload.payload,
    )
    runs = []
    if created:
        runs = process_event(db, org, event, user=user)
    db.commit()
    db.refresh(event)
    return {
        "data": _event_out(event),
        "created": created,
        "workflow_runs": [str(run.id) for run in runs],
    }


@router.post("/events/{event_id}/process")
def process_stored_event(
    event_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event = db.query(AutomationEvent).filter_by(id=event_id, organization_id=org.id).first()
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found.")
    if event.status == "processed":
        raise HTTPException(status_code=409, detail="Event was already processed.")
    runs = process_event(db, org, event, user=user)
    db.commit()
    db.refresh(event)
    return {"data": _event_out(event), "workflow_runs": [str(run.id) for run in runs]}


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


@router.get("/config")
def get_config(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    settings = _get_settings(db, org)
    db.commit()
    return {"data": _settings_out(settings)}


@router.patch("/config")
def update_config(
    payload: AutomationSettingsIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = _get_settings(db, org)
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(settings, field, value)
    db.commit()
    db.refresh(settings)
    return {"data": _settings_out(settings)}


# ---------------------------------------------------------------------------
# Purchase orders
# ---------------------------------------------------------------------------


@router.get("/purchase-orders")
def list_purchase_orders(
    organization_id: uuid.UUID,
    status: str | None = Query(default=None),
    supplier_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    query = db.query(PurchaseOrder).filter_by(organization_id=org.id)
    if status:
        query = query.filter_by(status=status)
    if supplier_id:
        query = query.filter_by(supplier_id=supplier_id)
    orders = query.order_by(PurchaseOrder.created_at.desc()).limit(limit).all()
    return {"data": [_purchase_order_out(po, db) for po in orders]}


@router.get("/purchase-orders/{po_id}")
def get_purchase_order(
    po_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    po = db.query(PurchaseOrder).filter_by(id=po_id, organization_id=org.id).first()
    if po is None:
        raise HTTPException(status_code=404, detail="Purchase order not found.")
    return {"data": _purchase_order_out(po, db)}


def _get_purchase_order(po_id: uuid.UUID, org: Organization, db: Session) -> PurchaseOrder:
    po = db.query(PurchaseOrder).filter_by(id=po_id, organization_id=org.id).first()
    if po is None:
        raise HTTPException(status_code=404, detail="Purchase order not found.")
    return po


@router.post("/purchase-orders", status_code=201)
def create_purchase_order_endpoint(
    payload: PurchaseOrderCreateIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    product = db.get(Product, payload.product_id)
    if product is None or product.organization_id != org.id:
        raise HTTPException(status_code=404, detail="Product not found.")
    recommendation = build_purchase_recommendation(db, org, payload.product_id, payload.store_id)
    if payload.supplier_id is not None:
        supplier = db.get(Supplier, payload.supplier_id)
        if supplier is None or supplier.organization_id != org.id:
            raise HTTPException(status_code=404, detail="Supplier not found.")
        unit_cost = payload.unit_cost_minor
        if unit_cost is None:
            supplier_product = (
                db.query(SupplierProduct)
                .filter_by(organization_id=org.id, supplier_id=payload.supplier_id)
                .order_by(SupplierProduct.price_minor.asc())
                .first()
            )
            if supplier_product is None or supplier_product.price_minor is None:
                raise HTTPException(
                    status_code=422,
                    detail="No stored price exists for this supplier, so a purchase order cannot be priced.",
                )
            unit_cost = supplier_product.price_minor
        recommendation["supplier_id"] = str(payload.supplier_id)
        recommendation["supplier_name"] = supplier.name
        recommendation["unit_cost_minor"] = unit_cost
    if payload.quantity is not None:
        recommendation["recommended_quantity"] = payload.quantity
        recommendation["total_minor"] = (recommendation.get("unit_cost_minor") or 0) * payload.quantity
    po = create_purchase_order(db, org, recommendation, user=user)
    if po is None:
        raise HTTPException(
            status_code=422,
            detail="No purchase order could be prepared: no reorder quantity or no supplier with a stored price.",
        )
    db.commit()
    db.refresh(po)
    return {"data": _purchase_order_out(po, db)}


@router.post("/purchase-orders/{po_id}/submit")
def submit_purchase_order(
    po_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    po = _get_purchase_order(po_id, org, db)
    if po.status != "draft":
        raise HTTPException(status_code=409, detail=f"Purchase order is {po.status}, not a draft.")
    items = db.query(PurchaseOrderItem).filter_by(purchase_order_id=po.id).all()
    if not items:
        raise HTTPException(status_code=422, detail="Purchase order has no items.")
    supplier = db.get(Supplier, po.supplier_id)
    item = items[0]
    product = db.get(Product, item.product_id)
    listing = (
        db.query(Listing).filter_by(organization_id=org.id, product_id=item.product_id, store_id=po.store_id).first()
    )
    expected_margin = None
    if listing is not None:
        profit = calculate_profit(
            ProfitInputs(selling_price_minor=listing.price_minor, product_cost_minor=item.unit_cost_minor)
        )
        expected_margin = profit.net_contribution_minor * item.quantity
    evidence = {
        "purchase_order_id": str(po.id),
        "supplier_id": str(po.supplier_id),
        "supplier_name": supplier.name if supplier else None,
        "product_id": str(item.product_id),
        "product_name": product.name if product else None,
        "quantity": item.quantity,
        "unit_cost_minor": item.unit_cost_minor,
        "total_minor": po.total_minor,
        "currency_code": po.currency_code,
    }
    available = ["purchase_order"]
    if expected_margin is not None:
        available.append("profit_estimate")
    confidence, confidence_reason = confidence_from_evidence(
        available, ["purchase_order", "profit_estimate", "supplier_comparison"]
    )
    decision, approval = build_decision(
        db,
        org,
        trigger="manual",
        evidence=evidence,
        data_sources=["purchase_orders", "supplier_prices", "products"],
        analysis=(
            f"Purchase order for {item.quantity} units of {product.name if product else 'an unknown product'} "
            f"from {supplier.name if supplier else 'an unknown supplier'} for a total of {po.total_minor} minor units. "
            "The supplier is not contacted by any adapter; the seller sends the order outside the system."
        ),
        recommendation=f"Approve the purchase order of {po.total_minor} minor units.",
        confidence=confidence,
        confidence_reason=confidence_reason,
        estimated_financial_impact_minor=expected_margin,
        financial_impact_calculable=expected_margin is not None,
        risk_assessment=(
            "The order total is checked against the spending limit before approval can be granted. "
            "Delivery depends on the seller sending the order to the supplier."
        ),
        required_permission="execute",
        action_type="purchase",
        action_payload={"purchase_order_id": str(po.id), "chosen_action": "purchase"},
        requires_approval=True,
        requested_by=user,
    )
    po.approval_id = approval.id if approval is not None else None
    po.decision_id = decision.id
    po.status = "pending_approval"
    db.commit()
    db.refresh(po)
    return {"data": _purchase_order_out(po, db), "decision": _decision_out(decision)}


@router.post("/purchase-orders/{po_id}/receive")
def receive_purchase_order_endpoint(
    po_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    po = _get_purchase_order(po_id, org, db)
    result = receive_purchase_order(db, org, po, user=user)
    if not result.get("received"):
        raise HTTPException(status_code=409, detail=result.get("reason", "Purchase order cannot be received."))
    db.commit()
    db.refresh(po)
    return {"data": _purchase_order_out(po, db), "received": result.get("items")}


@router.post("/purchase-orders/{po_id}/cancel")
def cancel_purchase_order_endpoint(
    po_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    po = _get_purchase_order(po_id, org, db)
    result = cancel_purchase_order(db, org, po, user=user)
    if not result.get("cancelled"):
        raise HTTPException(status_code=409, detail=result.get("reason", "Purchase order cannot be cancelled."))
    db.commit()
    db.refresh(po)
    return {"data": _purchase_order_out(po, db)}


# ---------------------------------------------------------------------------
# Workflow approvals
# ---------------------------------------------------------------------------


@router.post("/approvals/{approval_id}/approve")
def approve_workflow_approval(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    approval = db.query(Approval).filter_by(id=approval_id, organization_id=org.id).first()
    if approval is None:
        raise HTTPException(status_code=404, detail="Approval not found.")
    if approval.status != "pending":
        raise HTTPException(status_code=409, detail=f"Approval is already {approval.status}.")
    if approval.agent_run_id is not None:
        raise HTTPException(
            status_code=409,
            detail="This approval belongs to an agent run; decide it through the agent approval endpoint.",
        )
    workflow_run_id = (approval.action_payload_json or {}).get("workflow_run_id")
    approval.status = "approved"
    approval.decided_by_user_id = user.id
    approval.decided_at = datetime.now(timezone.utc)
    approval.decision_reason = payload.reason
    db.flush()
    run = db.query(WorkflowRun).filter_by(id=uuid.UUID(str(workflow_run_id))).first() if workflow_run_id else None
    result = None
    if run is not None:
        # Drafts approved through this workflow are marked approved so
        # the publish attempt can run; the attempt itself still goes
        # through the adapter and is recorded honestly.
        for draft_id in (approval.action_payload_json or {}).get("draft_ids") or []:
            draft = db.get(ListingDraft, uuid.UUID(str(draft_id)))
            if draft is not None and draft.status == "draft":
                draft.status = "approved"
                draft.approved_by_user_id = user.id
                draft.approved_at = datetime.now(timezone.utc)
        db.flush()
        result = execute_approved_workflow_action(db, org, run, approval, user=user)
    elif approval.action_type == "purchase":
        # A purchase order submitted on its own, outside a workflow,
        # is executed here the same way: permission check, then the
        # order is marked ordered.
        from ..automation.inventory_ops import execute_purchase_order

        po_id = (approval.action_payload_json or {}).get("purchase_order_id")
        po = db.get(PurchaseOrder, uuid.UUID(str(po_id))) if po_id else None
        decision = db.get(Decision, approval.decision_id) if approval.decision_id else None
        if po is not None:
            result = execute_purchase_order(db, org, po, approval=approval, decision=decision, user=user)
    db.commit()
    db.refresh(approval)
    response = {"data": _approval_out(approval)}
    if run is not None:
        db.refresh(run)
        response["workflow_run"] = _workflow_out(run, db)
    if result is not None:
        response["execution"] = result
    return response


@router.post("/approvals/{approval_id}/reject")
def reject_workflow_approval(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    approval = db.query(Approval).filter_by(id=approval_id, organization_id=org.id).first()
    if approval is None:
        raise HTTPException(status_code=404, detail="Approval not found.")
    if approval.status != "pending":
        raise HTTPException(status_code=409, detail=f"Approval is already {approval.status}.")
    if approval.agent_run_id is not None:
        raise HTTPException(
            status_code=409,
            detail="This approval belongs to an agent run; decide it through the agent approval endpoint.",
        )
    approval.status = "rejected"
    approval.decided_by_user_id = user.id
    approval.decided_at = datetime.now(timezone.utc)
    approval.decision_reason = payload.reason
    workflow_run_id = (approval.action_payload_json or {}).get("workflow_run_id")
    run = db.query(WorkflowRun).filter_by(id=uuid.UUID(str(workflow_run_id))).first() if workflow_run_id else None
    if run is not None:
        run.status = "rejected"
        run.finished_at = datetime.now(timezone.utc)
        decision = db.get(Decision, run.decision_id) if run.decision_id else None
        if decision is not None:
            decision.execution_status = "rejected"
            decision.verification_result = "The seller rejected the recommended action."
    db.commit()
    db.refresh(approval)
    response = {"data": _approval_out(approval)}
    if run is not None:
        db.refresh(run)
        response["workflow_run"] = _workflow_out(run, db)
    return response


# ---------------------------------------------------------------------------
# Listing rollback
# ---------------------------------------------------------------------------


@router.post("/listings/drafts/{draft_id}/rollback")
def rollback_draft(
    draft_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    draft = db.query(ListingDraft).filter_by(id=draft_id, organization_id=org.id).first()
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found.")
    if draft.status not in ("published", "publish_failed", "approved"):
        raise HTTPException(
            status_code=409,
            detail=f"Only a published, approved, or failed draft can be rolled back; this draft is {draft.status}.",
        )
    rollback = create_rollback_draft(db, org, draft, user=user)
    verification = verify_listing_change(db, org, draft)
    db.commit()
    db.refresh(rollback)
    return {
        "data": {
            "rollback_draft_id": str(rollback.id),
            "listing_id": str(rollback.listing_id),
            "title": rollback.title,
            "status": rollback.status,
            "note": (
                "The rollback is a new draft restoring the listing's current title and description. "
                "No provider supports a rollback endpoint, so the draft must be approved and published "
                "like any other change, "
                "and the same adapter limit applies."
            ),
            "verification": verification,
        }
    }
