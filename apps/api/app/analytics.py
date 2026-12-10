"""Analytics dashboard data (v1.2.2).

Every figure comes from stored rows only. A section with no data is
returned with available false and a reason, never with invented
numbers. Profit figures reuse the stored deterministic profit
calculations from Phase 3; financial impact reuses the stored
decision values from Phase 5. Nothing here calls a language model.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from .models import (
    AgentRun,
    Approval,
    CompetitorSnapshot,
    CompetitorTracking,
    Conversation,
    CustomerMessage,
    Decision,
    InventoryAlert,
    InventoryLevel,
    Listing,
    Order,
    OrderException,
    OrderItem,
    Organization,
    Product,
    ProfitCalculation,
    ReorderRecommendation,
    Store,
    Supplier,
    SupplierAvailability,
    SupplierPrice,
    SupplierReliabilityScore,
)


def _section(available: bool, reason: str | None, data: dict) -> dict:
    return {"available": available, "reason": reason, "data": data}


def build_analytics(db: Session, org: Organization, days: int = 30) -> dict:
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    org_id = org.id

    stores = db.query(Store).filter_by(organization_id=org_id, deleted_at=None).all()
    if stores:
        store_rows = []
        for store in stores:
            orders = (
                db.query(func.count(Order.id), func.coalesce(func.sum(Order.total_minor), 0))
                .filter(Order.organization_id == org_id, Order.store_id == store.id, Order.created_at >= start)
                .first()
            )
            store_rows.append(
                {
                    "store_id": str(store.id),
                    "name": store.name,
                    "provider": store.provider,
                    "status": store.status,
                    "orders": orders[0],
                    "revenue_minor": int(orders[1] or 0),
                    "listings": db.query(Listing).filter_by(organization_id=org_id, store_id=store.id).count(),
                    "last_synced_at": store.last_synced_at.isoformat() if store.last_synced_at else None,
                }
            )
        store_section = _section(True, None, {"stores": store_rows})
    else:
        store_section = _section(False, "No stores exist for this organization yet.", {"stores": []})

    order_items = (
        db.query(
            OrderItem.product_id,
            func.coalesce(func.sum(OrderItem.quantity), 0),
            func.coalesce(func.sum(OrderItem.quantity * func.coalesce(OrderItem.price_minor, 0)), 0),
        )
        .join(Order, OrderItem.order_id == Order.id)
        .filter(Order.organization_id == org_id, Order.created_at >= start)
        .group_by(OrderItem.product_id)
        .order_by(func.sum(OrderItem.quantity * func.coalesce(OrderItem.price_minor, 0)).desc())
        .limit(10)
        .all()
    )
    if order_items:
        product_rows = []
        for product_id, units, revenue in order_items:
            product = db.get(Product, product_id)
            latest_profit = (
                db.query(ProfitCalculation)
                .filter_by(organization_id=org_id, product_id=product_id)
                .order_by(ProfitCalculation.created_at.desc())
                .first()
            )
            product_rows.append(
                {
                    "product_id": str(product_id),
                    "name": product.name if product else None,
                    "units_sold": int(units or 0),
                    "revenue_minor": int(revenue or 0),
                    "latest_net_contribution_minor": (latest_profit.net_contribution_minor if latest_profit else None),
                }
            )
        product_section = _section(True, None, {"products": product_rows})
    else:
        product_section = _section(
            False, "No order items exist in this period, so product performance is unavailable.", {"products": []}
        )

    profit_row = (
        db.query(
            func.count(ProfitCalculation.id),
            func.coalesce(func.sum(ProfitCalculation.gross_profit_minor), 0),
            func.coalesce(func.sum(ProfitCalculation.net_contribution_minor), 0),
        )
        .filter(
            ProfitCalculation.organization_id == org_id,
            ProfitCalculation.created_at >= start,
            ProfitCalculation.created_at < end,
        )
        .first()
    )
    if profit_row[0]:
        profit_section = _section(
            True,
            None,
            {
                "calculations": profit_row[0],
                "gross_profit_minor": int(profit_row[1]),
                "net_contribution_minor": int(profit_row[2]),
            },
        )
    else:
        profit_section = _section(
            False,
            "No profit calculations exist in this period.",
            {"calculations": 0, "gross_profit_minor": 0, "net_contribution_minor": 0},
        )

    levels = db.query(InventoryLevel).filter_by(organization_id=org_id).all()
    if levels:
        inventory_section = _section(
            True,
            None,
            {
                "products_tracked": len(levels),
                "units_on_hand": sum(level.quantity_on_hand for level in levels),
                "units_available": sum(level.quantity_available for level in levels),
                "stockouts": sum(1 for level in levels if level.quantity_available == 0),
                "open_alerts": db.query(InventoryAlert).filter_by(organization_id=org_id, status="open").count(),
                "open_reorder_recommendations": db.query(ReorderRecommendation)
                .filter_by(organization_id=org_id, status="open")
                .count(),
            },
        )
    else:
        inventory_section = _section(False, "No inventory levels are stored yet.", {"products_tracked": 0})

    suppliers = db.query(Supplier).filter_by(organization_id=org_id, deleted_at=None).all()
    if suppliers:
        supplier_rows = []
        for supplier in suppliers:
            score = (
                db.query(SupplierReliabilityScore)
                .filter_by(organization_id=org_id, supplier_id=supplier.id)
                .order_by(SupplierReliabilityScore.calculated_at.desc())
                .first()
            )
            price_changes = (
                db.query(func.count(SupplierPrice.id))
                .filter(
                    SupplierPrice.organization_id == org_id,
                    SupplierPrice.supplier_id == supplier.id,
                    SupplierPrice.recorded_at >= start,
                )
                .scalar()
                or 0
            )
            latest_availability = (
                db.query(SupplierAvailability)
                .filter_by(organization_id=org_id, supplier_id=supplier.id)
                .order_by(SupplierAvailability.recorded_at.desc())
                .first()
            )
            supplier_rows.append(
                {
                    "supplier_id": str(supplier.id),
                    "name": supplier.name,
                    "reliability_score": score.score if score else None,
                    "price_changes_in_period": price_changes,
                    "latest_in_stock": latest_availability.in_stock if latest_availability else None,
                }
            )
        supplier_section = _section(True, None, {"suppliers": supplier_rows})
    else:
        supplier_section = _section(False, "No suppliers are stored yet.", {"suppliers": []})

    trackings = db.query(CompetitorTracking).filter_by(organization_id=org_id).all()
    if trackings:
        competitor_rows = []
        for tracking in trackings:
            snapshots = (
                db.query(CompetitorSnapshot)
                .filter(
                    CompetitorSnapshot.organization_id == org_id,
                    CompetitorSnapshot.tracking_id == tracking.id,
                    CompetitorSnapshot.captured_at >= start,
                )
                .order_by(CompetitorSnapshot.captured_at)
                .all()
            )
            changes = 0
            previous_price = None
            for snapshot in snapshots:
                if (
                    snapshot.price_minor is not None
                    and previous_price is not None
                    and snapshot.price_minor != previous_price
                ):
                    changes += 1
                if snapshot.price_minor is not None:
                    previous_price = snapshot.price_minor
            prices = [s.price_minor for s in snapshots if s.price_minor is not None]
            competitor_rows.append(
                {
                    "tracking_id": str(tracking.id),
                    "provider": tracking.provider,
                    "provider_listing_id": tracking.provider_listing_id,
                    "snapshots": len(snapshots),
                    "price_changes": changes,
                    "lowest_price_minor": min(prices) if prices else None,
                    "highest_price_minor": max(prices) if prices else None,
                }
            )
        competitor_section = _section(True, None, {"trackings": competitor_rows})
    else:
        competitor_section = _section(False, "No competitor trackings are configured yet.", {"trackings": []})

    exception_rows = (
        db.query(OrderException.exception_type, OrderException.status, func.count(OrderException.id))
        .filter(OrderException.organization_id == org_id, OrderException.detected_at >= start)
        .group_by(OrderException.exception_type, OrderException.status)
        .all()
    )
    if exception_rows:
        order_section = _section(
            True,
            None,
            {
                "total": sum(count for _, _, count in exception_rows),
                "by_type_status": [
                    {"type": etype, "status": status, "count": count} for etype, status, count in exception_rows
                ],
            },
        )
    else:
        order_section = _section(False, "No order exceptions were detected in this period.", {"total": 0})

    conversations = db.query(Conversation).filter_by(organization_id=org_id).count()
    if conversations:
        support_section = _section(
            True,
            None,
            {
                "conversations": conversations,
                "by_status": dict(
                    db.query(Conversation.status, func.count(Conversation.id))
                    .filter(Conversation.organization_id == org_id)
                    .group_by(Conversation.status)
                    .all()
                ),
                "messages_by_classification": dict(
                    db.query(CustomerMessage.classification, func.count(CustomerMessage.id))
                    .join(Conversation, CustomerMessage.conversation_id == Conversation.id)
                    .filter(Conversation.organization_id == org_id)
                    .group_by(CustomerMessage.classification)
                    .all()
                ),
                "escalated": db.query(Conversation).filter_by(organization_id=org_id, status="escalated").count(),
            },
        )
    else:
        support_section = _section(False, "No customer conversations are stored yet.", {"conversations": 0})

    runs = (
        db.query(AgentRun.agent_id, AgentRun.status, func.count(AgentRun.id))
        .filter(AgentRun.organization_id == org_id, AgentRun.created_at >= start)
        .group_by(AgentRun.agent_id, AgentRun.status)
        .all()
    )
    if runs:
        tokens = (
            db.query(func.coalesce(func.sum(AgentRun.tokens_used), 0))
            .filter(AgentRun.organization_id == org_id, AgentRun.created_at >= start)
            .scalar()
            or 0
        )
        agent_section = _section(
            True,
            None,
            {
                "total_runs": sum(count for _, _, count in runs),
                "tokens_used": int(tokens),
                "token_source": "stub",
                "by_agent_status": [
                    {"agent_id": agent_id, "status": status, "count": count} for agent_id, status, count in runs
                ],
                "decisions": db.query(Decision)
                .filter(Decision.organization_id == org_id, Decision.created_at >= start)
                .count(),
                "approvals_pending": db.query(Approval).filter_by(organization_id=org_id, status="pending").count(),
            },
        )
    else:
        agent_section = _section(False, "No agent runs exist in this period.", {"total_runs": 0})

    impact_rows = (
        db.query(
            Decision.trigger,
            func.count(Decision.id),
            func.coalesce(func.sum(Decision.estimated_financial_impact_minor), 0),
        )
        .filter(
            Decision.organization_id == org_id,
            Decision.financial_impact_calculable.is_(True),
            Decision.created_at >= start,
        )
        .group_by(Decision.trigger)
        .all()
    )
    not_calculable = (
        db.query(func.count(Decision.id))
        .filter(
            Decision.organization_id == org_id,
            Decision.financial_impact_calculable.is_(False),
            Decision.created_at >= start,
        )
        .scalar()
        or 0
    )
    if impact_rows or not_calculable:
        financial_section = _section(
            True,
            None,
            {
                "total_impact_minor": int(sum(row[2] for row in impact_rows)),
                "decisions_with_impact": sum(row[1] for row in impact_rows),
                "decisions_without_calculable_impact": not_calculable,
                "by_trigger": [
                    {"trigger": trigger, "decisions": count, "impact_minor": int(impact)}
                    for trigger, count, impact in impact_rows
                ],
            },
        )
    else:
        financial_section = _section(
            False,
            "No decisions with a calculable financial impact exist in this period.",
            {
                "total_impact_minor": 0,
                "decisions_with_impact": 0,
                "decisions_without_calculable_impact": not_calculable,
                "by_trigger": [],
            },
        )

    return {
        "organization_id": str(org.id),
        "period_days": days,
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "store_performance": store_section,
        "product_performance": product_section,
        "profit_analytics": profit_section,
        "inventory_analytics": inventory_section,
        "supplier_analytics": supplier_section,
        "competitor_analytics": competitor_section,
        "order_exception_analytics": order_section,
        "customer_support_analytics": support_section,
        "agent_productivity": agent_section,
        "financial_impact": financial_section,
    }
