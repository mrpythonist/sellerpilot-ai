"""Agent handlers (v1.0.1 to v1.0.5).

Each handler implements one agent's analyze step. A handler reads
stored data through the tool registry, calls the deterministic
intelligence modules where the work is deterministic, and returns
a structured decision plus the action the engine should execute
after approval. Handlers never publish, send, refund, or cancel
anything themselves; the engine performs controlled actions only
after the approval gate and the permission check.
"""

import json
import uuid

from sqlalchemy.orm import Session

from ..database import utcnow
from ..models import (
    CompetitorSnapshot,
    CompetitorTracking,
    Conversation,
    CustomerMessage,
    Listing,
    ListingDraft,
    ListingQualityScore,
    Order,
    OrderException,
    Product,
    ProductResearchResult,
    ProductWatchlist,
    ResearchRun,
    Store,
    SupportTemplate,
)
from .competitors import capture_snapshot, compare_snapshots
from .listing import suggest_attributes, suggest_description, suggest_keywords, suggest_title
from .orders import resolution_recommendations
from .state import DecisionOutput
from .support import is_sensitive, render_template


def _decision(
    *,
    analysis: str,
    recommendation: str,
    confidence: float,
    confidence_reason: str,
    evidence: dict,
    data_sources: list[str],
    risk: str = "No specific risk recorded.",
    required_permission: str = "observe",
    estimated_financial_impact_minor: int | None = None,
    financial_impact_calculable: bool = False,
) -> dict:
    return DecisionOutput(
        analysis=analysis,
        recommendation=recommendation,
        confidence=confidence,
        confidence_reason=confidence_reason,
        evidence=evidence,
        data_sources={"items": data_sources},
        risk_assessment=risk,
        required_permission=required_permission,
        estimated_financial_impact_minor=estimated_financial_impact_minor,
        financial_impact_calculable=financial_impact_calculable,
    ).model_dump()


def _products_for_inputs(db: Session, org, inputs: dict):
    product_ids = inputs.get("product_ids") or []
    if product_ids:
        products = [
            db.query(Product).filter_by(id=uuid.UUID(pid), organization_id=org.id).first() for pid in product_ids
        ]
        return [product for product in products if product is not None]
    return db.query(Product).filter_by(organization_id=org.id).order_by(Product.created_at.desc()).limit(20).all()


def handle_product_research(db: Session, org, run, config, inputs: dict, tools, router) -> dict:
    """v1.0.1: discover and evaluate opportunities from stored evidence."""
    products = _products_for_inputs(db, org, inputs)
    ranked = []
    for product in products:
        research = tools.call("research_compute", product_id=str(product.id))
        if research.get("error"):
            continue
        matches = tools.call("supplier_matches", product_id=str(product.id))
        inventory = tools.call("inventory_evaluate", product_id=str(product.id))
        ranked.append(
            {
                "product_id": str(product.id),
                "product_name": product.name,
                "total_score": research.get("total_score"),
                "confidence": research.get("confidence_score"),
                "dimension_scores": research.get("dimension_scores"),
                "missing_data": research.get("missing_data"),
                "supplier_matches": len(matches.get("matches", [])),
                "inventory_levels": len(inventory.get("levels", [])),
            }
        )
    ranked.sort(key=lambda row: (row["total_score"] is not None, row["total_score"] or 0), reverse=True)
    research_run = ResearchRun(
        organization_id=org.id,
        trigger="agent" if run.trigger == "manual" else run.trigger,
        scope_json={"product_ids": [row["product_id"] for row in ranked], "agent_run_id": str(run.id)},
        status="completed",
        results_count=len(ranked),
        started_at=utcnow(),
    )
    db.add(research_run)
    db.flush()
    for row in ranked:
        dimensions = row["dimension_scores"] or {}
        db.add(
            ProductResearchResult(
                organization_id=org.id,
                research_run_id=research_run.id,
                product_id=uuid.UUID(row["product_id"]),
                demand_score=dimensions.get("demand"),
                sales_velocity=dimensions.get("sales_velocity"),
                trend_momentum=dimensions.get("trend_momentum"),
                competition_score=dimensions.get("competition"),
                supplier_match_score=dimensions.get("exact_supplier_match"),
                profitability_score=dimensions.get("profitability"),
                risk_score=dimensions.get("returns_risk"),
                confidence_score=row["confidence"] or 0.0,
                total_score=row["total_score"],
                data_sources_json={
                    "items": ["products", "listings", "orders", "inventory_levels", "supplier_products"]
                },
                missing_data_json={"items": row["missing_data"] or []},
                dimension_scores_json=dimensions,
                evidence_json={
                    "supplier_matches": row["supplier_matches"],
                    "inventory_levels": row["inventory_levels"],
                },
            )
        )
    for product_id in inputs.get("watchlist_product_ids") or []:
        existing = (
            db.query(ProductWatchlist).filter_by(organization_id=org.id, product_id=uuid.UUID(product_id)).first()
        )
        if existing is None:
            db.add(ProductWatchlist(organization_id=org.id, product_id=uuid.UUID(product_id)))
    db.flush()
    top = ranked[0] if ranked else None
    confidence = round(sum(row["confidence"] or 0 for row in ranked) / len(ranked), 4) if ranked else 0.0
    return {
        "decision": _decision(
            analysis=f"Evaluated {len(ranked)} products from stored listings, orders, inventory, and supplier data.",
            recommendation=(
                f"Review {top['product_name']} first (score {top['total_score']})."
                if top
                else "No products had enough stored data to evaluate."
            ),
            confidence=confidence,
            confidence_reason="Mean of the per-product research confidence values.",
            evidence={"ranked_products": ranked, "research_run_id": str(research_run.id)},
            data_sources=["products", "listings", "orders", "inventory_levels", "supplier_products"],
            risk="Scores use stored data only. A dimension is missing when its input was unavailable.",
        ),
        "action_type": None,
        "action_payload": {},
        "requires_approval": False,
        "execute_kind": None,
        "output": {"ranked_products": ranked, "research_run_id": str(research_run.id)},
    }


def handle_competitor_intelligence(db: Session, org, run, config, inputs: dict, tools, router) -> dict:
    """v1.0.2: capture snapshots from stored listings and detect changes."""
    tracking_ids = inputs.get("tracking_ids") or []
    query = db.query(CompetitorTracking).filter_by(organization_id=org.id, enabled=True)
    if tracking_ids:
        query = query.filter(CompetitorTracking.id.in_([uuid.UUID(tid) for tid in tracking_ids]))
    trackings = query.all()
    all_changes = []
    snapshots_made = 0
    unavailable = 0
    for tracking in trackings:
        previous = (
            db.query(CompetitorSnapshot)
            .filter_by(organization_id=org.id, tracking_id=tracking.id)
            .order_by(CompetitorSnapshot.captured_at.desc())
            .first()
        )
        snapshot = capture_snapshot(db, org.id, tracking)
        if snapshot is None:
            unavailable += 1
            all_changes.append(
                {
                    "tracking_id": str(tracking.id),
                    "change": "data_unavailable",
                    "detail": "No stored listing exists for this competitor listing, so no snapshot was captured.",
                    "field": None,
                    "old_value": None,
                    "new_value": None,
                }
            )
            continue
        snapshots_made += 1
        db.flush()
        changes = compare_snapshots(previous, snapshot)
        for change in changes:
            change["tracking_id"] = str(tracking.id)
            all_changes.append(change)
    price_changes = [change for change in all_changes if change["change"].startswith("price_")]
    confidence = 0.9 if snapshots_made and unavailable == 0 else (0.5 if snapshots_made else 0.0)
    return {
        "decision": _decision(
            analysis=(
                f"Captured {snapshots_made} competitor snapshots from stored listings; "
                f"{unavailable} trackings had no stored listing."
            ),
            recommendation=(
                f"Review {len(price_changes)} price changes and {len(all_changes) - len(price_changes)} other changes."
                if all_changes
                else "No competitor changes were detected in this run."
            ),
            confidence=confidence,
            confidence_reason=(
                "Confidence is high when every enabled tracking has a stored listing, "
                "and lower when data is unavailable."
            ),
            evidence={"changes": all_changes, "snapshots_captured": snapshots_made, "unavailable": unavailable},
            data_sources=["competitor_trackings", "competitor_snapshots", "listings"],
            risk=(
                "Snapshots come from stored listings synced from permitted sources. "
                "Review data is unavailable unless the provider returns it."
            ),
        ),
        "action_type": None,
        "action_payload": {},
        "requires_approval": False,
        "execute_kind": None,
        "output": {"changes": all_changes, "snapshots_captured": snapshots_made, "unavailable": unavailable},
    }


def handle_listing_optimization(db: Session, org, run, config, inputs: dict, tools, router) -> dict:
    """v1.0.3: score listings and prepare drafts for approval."""
    listing_ids = inputs.get("listing_ids") or []
    query = db.query(Listing).filter_by(organization_id=org.id)
    if listing_ids:
        query = query.filter(Listing.id.in_([uuid.UUID(lid) for lid in listing_ids]))
    listings = query.order_by(Listing.created_at.desc()).limit(20).all()
    drafts = []
    scores = []
    for listing in listings:
        product = db.get(Product, listing.product_id) if listing.product_id else None
        result = tools.call("listing_quality", listing_id=str(listing.id))
        score_row = ListingQualityScore(
            organization_id=org.id,
            listing_id=listing.id,
            score=result.get("score", 0),
            completeness_score=result.get("completeness_score", 0),
            issues_json={"items": result.get("issue_list", [])},
        )
        db.add(score_row)
        scores.append(
            {"listing_id": str(listing.id), "score": result.get("score", 0), "issues": result.get("issue_list", [])}
        )
        if product is None:
            continue
        store = db.get(Store, listing.store_id) if listing.store_id else None
        provider = store.provider if store is not None else "shopify"
        title = suggest_title(product, provider)
        description = suggest_description(product)
        polished, tokens, provider = router.complete(
            task="listing_title",
            payload={
                "title": title,
                "product_name": product.name,
                "brand": product.brand,
                "category": product.category,
            },
            token_budget=config.token_budget,
        )
        try:
            title = json.loads(polished)["title"]
        except (ValueError, KeyError):
            title = title
        draft = ListingDraft(
            organization_id=org.id,
            listing_id=listing.id,
            agent_run_id=run.id,
            title=title,
            description=description,
            keywords_json={"items": suggest_keywords(product)},
            attributes_json=suggest_attributes(product),
            status="draft",
        )
        db.add(draft)
        db.flush()
        drafts.append({"draft_id": str(draft.id), "listing_id": str(listing.id), "title": title})
    db.flush()
    average_score = round(sum(row["score"] for row in scores) / len(scores)) if scores else 0
    return {
        "decision": _decision(
            analysis=(
                f"Scored {len(scores)} listings (average score {average_score}) "
                f"and prepared {len(drafts)} drafts from stored product fields."
            ),
            recommendation="Review the drafts in the Approval Centre. Publishing needs approval for each draft.",
            confidence=0.9 if listings else 0.0,
            confidence_reason="Scores are deterministic from stored listing and product fields.",
            evidence={"scores": scores, "drafts": drafts},
            data_sources=["listings", "products"],
            risk=(
                "Drafts are built from stored fields only. Publishing is not supported "
                "by any adapter yet, so an approved publish is recorded as not supported."
            ),
            required_permission="execute",
        ),
        "action_type": "listing_publish",
        "action_payload": {"draft_ids": [draft["draft_id"] for draft in drafts]},
        "requires_approval": True,
        "execute_kind": "publish_drafts" if drafts else None,
        "output": {"scores": scores, "drafts": drafts},
    }


def handle_customer_support(db: Session, org, run, config, inputs: dict, tools, router) -> dict:
    """v1.0.4: classify messages, draft replies, escalate sensitive cases."""
    conversation_ids = inputs.get("conversation_ids") or []
    query = db.query(Conversation).filter_by(organization_id=org.id, status="open")
    if conversation_ids:
        query = query.filter(Conversation.id.in_([uuid.UUID(cid) for cid in conversation_ids]))
    conversations = query.order_by(Conversation.last_message_at.desc()).limit(20).all()
    replies = []
    escalated = 0
    for conversation in conversations:
        latest = (
            db.query(CustomerMessage)
            .filter_by(conversation_id=conversation.id, direction="inbound")
            .order_by(CustomerMessage.created_at.desc())
            .first()
        )
        if latest is None:
            continue
        classification = tools.call("support_classify", body=latest.body)
        latest.classification = classification["classification"]
        order_context = {}
        if conversation.order_id:
            order_context = tools.call("support_order_context", order_id=str(conversation.order_id))
        template = (
            db.query(SupportTemplate)
            .filter_by(organization_id=org.id, category=classification["classification"])
            .first()
        )
        if template is not None:
            reply_text = render_template(
                template.body_template,
                {"order_number": order_context.get("order_number", ""), "customer_name": ""},
            )
        else:
            draft = tools.call(
                "support_draft_reply",
                classification=classification["classification"],
                order_number=order_context.get("order_number"),
            )
            reply_text = draft.get("reply", "")
        sensitive = is_sensitive(classification["classification"]) or classification.get("sensitive", False)
        if sensitive:
            conversation.status = "escalated"
            escalated += 1
        replies.append(
            {
                "conversation_id": str(conversation.id),
                "message_id": str(latest.id),
                "classification": classification["classification"],
                "sensitive": sensitive,
                "reply": reply_text,
                "order_number": order_context.get("order_number"),
            }
        )
    db.flush()
    return {
        "decision": _decision(
            analysis=f"Classified {len(replies)} open conversations. {escalated} were escalated as sensitive.",
            recommendation=(
                "Approve the routine replies to send them. Sensitive cases need a human reply."
                if replies
                else "No open conversations with inbound messages were found."
            ),
            confidence=0.9 if replies else 0.0,
            confidence_reason="Classification is deterministic keyword matching on the message body.",
            evidence={"replies": replies},
            data_sources=["conversations", "customer_messages", "orders", "support_templates"],
            risk=(
                "Sensitive cases (refunds, disputes, legal) are always escalated "
                "and never auto-sent. Message sending is not supported by any adapter yet."
            ),
            required_permission="execute",
        ),
        "action_type": "message_send",
        "action_payload": {
            "replies": [
                {"conversation_id": reply["conversation_id"], "message_id": reply["message_id"], "body": reply["reply"]}
                for reply in replies
                if not reply["sensitive"]
            ]
        },
        "requires_approval": True,
        "execute_kind": "send_messages" if any(not reply["sensitive"] for reply in replies) else None,
        "output": {"replies": replies, "escalated": escalated},
    }


def handle_order_operations(db: Session, org, run, config, inputs: dict, tools, router) -> dict:
    """v1.0.5: detect order exceptions and recommend resolutions."""
    order_ids = inputs.get("order_ids") or []
    query = db.query(Order).filter_by(organization_id=org.id)
    if order_ids:
        query = query.filter(Order.id.in_([uuid.UUID(oid) for oid in order_ids]))
    orders = query.order_by(Order.created_at.desc()).limit(50).all()
    created = []
    for order in orders:
        found = tools.call("order_exceptions_detect", order_id=str(order.id))
        for found_exception in found.get("exceptions", []):
            existing = (
                db.query(OrderException)
                .filter_by(
                    organization_id=org.id,
                    order_id=order.id,
                    exception_type=found_exception["exception_type"],
                    status="open",
                )
                .first()
            )
            if existing is not None:
                created.append(
                    {
                        "exception_id": str(existing.id),
                        "order_id": str(order.id),
                        "exception_type": found_exception["exception_type"],
                        "severity": found_exception["severity"],
                        "existing": True,
                    }
                )
                continue
            exception = OrderException(
                organization_id=org.id,
                order_id=order.id,
                exception_type=found_exception["exception_type"],
                severity=found_exception["severity"],
                status="open",
                details_json={"detail": found_exception["detail"], "evidence": found_exception["evidence"]},
            )
            db.add(exception)
            db.flush()
            created.append(
                {
                    "exception_id": str(exception.id),
                    "order_id": str(order.id),
                    "exception_type": found_exception["exception_type"],
                    "severity": found_exception["severity"],
                    "existing": False,
                    "resolutions": resolution_recommendations(found_exception["exception_type"]),
                }
            )
    db.flush()
    critical = [row for row in created if row["severity"] == "critical"]
    return {
        "decision": _decision(
            analysis=(
                f"Checked {len(orders)} orders and found {len(created)} open exceptions " f"({len(critical)} critical)."
            ),
            recommendation=(
                "Approve the recommended resolutions to mark exceptions in progress. "
                "Cancellations and refunds need approval and are never executed without it."
            ),
            confidence=0.9 if orders else 0.0,
            confidence_reason=(
                "Exceptions are detected with deterministic rules over stored orders, "
                "inventory, and supplier records."
            ),
            evidence={"exceptions": created},
            data_sources=["orders", "order_items", "inventory_levels"],
            risk=(
                "Resolutions are recommendations. Marketplace cancellation and refund "
                "actions are not supported by any adapter yet."
            ),
            required_permission="execute",
        ),
        "action_type": "other",
        "action_payload": {
            "exception_ids": [row["exception_id"] for row in created],
            "resolutions": {row["exception_id"]: resolution_recommendations(row["exception_type"]) for row in created},
        },
        "requires_approval": True,
        "execute_kind": "resolve_exceptions" if created else None,
        "output": {"exceptions": created, "orders_checked": len(orders)},
    }


HANDLERS = {
    "product_research": handle_product_research,
    "competitor_intelligence": handle_competitor_intelligence,
    "listing_optimization": handle_listing_optimization,
    "customer_support": handle_customer_support,
    "order_operations": handle_order_operations,
}
