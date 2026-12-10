"""Autonomous inventory operations (v1.1.1).

Reuses the Phase 3 inventory and supplier intelligence modules and
the deterministic profit module. The agent recommends and prepares;
the seller approves; only then is a purchase order marked ordered.
No adapter contacts a supplier, so an ordered purchase order is a
record inside SellerPilot that the seller sends outside the system.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..agents.permissions import check_permission
from ..audit import write_audit
from ..intelligence.inventory import evaluate_level
from ..intelligence.profit import ProfitInputs, calculate_profit
from ..intelligence.suppliers_intel import compute_reliability
from ..models import (
    InventoryLevel,
    InventoryMovement,
    Listing,
    Organization,
    Product,
    ProductSupplierMapping,
    PurchaseOrder,
    PurchaseOrderItem,
    Supplier,
    SupplierPrice,
    SupplierProduct,
    User,
)


def compare_suppliers_for_product(db: Session, org: Organization, product_id, exclude_supplier_id=None) -> list[dict]:
    """Compare stored suppliers for a product by latest price, then reliability.

    Only mapped suppliers with a stored supplier product price are
    compared. A supplier with no stored price is not listed, never
    guessed. The cheapest price wins; reliability breaks ties.
    """
    mappings = db.query(ProductSupplierMapping).filter_by(organization_id=org.id, product_id=product_id).all()
    rows = []
    for mapping in mappings:
        if exclude_supplier_id is not None and mapping.supplier_id == exclude_supplier_id:
            continue
        supplier_product = (
            db.query(SupplierProduct)
            .filter_by(
                organization_id=org.id,
                supplier_id=mapping.supplier_id,
                supplier_product_id=mapping.supplier_product_id,
            )
            .first()
        )
        price = supplier_product.price_minor if supplier_product is not None else None
        if price is None:
            latest_price = (
                db.query(SupplierPrice)
                .filter_by(
                    organization_id=org.id,
                    supplier_id=mapping.supplier_id,
                    supplier_product_id=mapping.supplier_product_id,
                )
                .order_by(SupplierPrice.recorded_at.desc())
                .first()
            )
            price = latest_price.price_minor if latest_price is not None else None
        if price is None:
            continue
        supplier = db.get(Supplier, mapping.supplier_id)
        reliability = compute_reliability(db, org.id, mapping.supplier_id)
        rows.append(
            {
                "supplier_id": str(mapping.supplier_id),
                "supplier_name": supplier.name if supplier else "",
                "supplier_product_id": mapping.supplier_product_id,
                "match_type": mapping.match_type,
                "match_confidence": mapping.match_confidence,
                "price_minor": price,
                "reliability_score": reliability.get("score"),
                "reliability_reason": reliability.get("reason"),
            }
        )
    rows.sort(key=lambda row: (row["price_minor"], -(row["reliability_score"] or 0)))
    return rows


def build_purchase_recommendation(db: Session, org: Organization, product_id, store_id) -> dict:
    """Build a purchase recommendation from stored levels, orders, and prices.

    Returns the level analysis, the reorder forecast from the Phase 3
    formula, the supplier comparison, and the expected margin on the
    recommended quantity from the deterministic profit module. When
    velocity is unavailable the forecast is not calculable and the
    recommendation says so.
    """
    product = db.get(Product, product_id)
    level = db.query(InventoryLevel).filter_by(organization_id=org.id, product_id=product_id, store_id=store_id).first()
    if product is None or level is None:
        return {
            "product_id": str(product_id),
            "product_name": product.name if product else None,
            "available": None,
            "recommended_quantity": 0,
            "reason": "No stored inventory level exists for this product and store.",
        }
    analysis = evaluate_level(db, level)
    comparisons = compare_suppliers_for_product(db, org, product_id)
    recommendation = {
        "product_id": str(product_id),
        "product_name": product.name,
        "store_id": str(store_id),
        "available": level.quantity_available,
        "on_hand": level.quantity_on_hand,
        "velocity_per_day": analysis.get("velocity_per_day"),
        "days_of_inventory": analysis.get("days_of_inventory"),
        "recommended_quantity": analysis.get("recommended_quantity") or 0,
        "reorder_reason": analysis.get("reorder_reason"),
        "supplier_comparison": comparisons,
    }
    listing = db.query(Listing).filter_by(organization_id=org.id, product_id=product_id, store_id=store_id).first()
    if comparisons and analysis.get("recommended_quantity"):
        best = comparisons[0]
        recommendation["supplier_id"] = best["supplier_id"]
        recommendation["supplier_name"] = best["supplier_name"]
        recommendation["supplier_product_id"] = best["supplier_product_id"]
        recommendation["unit_cost_minor"] = best["price_minor"]
        recommendation["total_minor"] = best["price_minor"] * analysis["recommended_quantity"]
        if listing is not None:
            profit = calculate_profit(
                ProfitInputs(
                    selling_price_minor=listing.price_minor,
                    product_cost_minor=best["price_minor"],
                )
            )
            recommendation["selling_price_minor"] = listing.price_minor
            recommendation["net_per_unit_minor"] = profit.net_contribution_minor
            recommendation["margin_bps"] = profit.margin_bps
            recommendation["expected_margin_minor"] = profit.net_contribution_minor * analysis["recommended_quantity"]
    return recommendation


def create_purchase_order(
    db: Session, org: Organization, recommendation: dict, *, user: User | None = None
) -> PurchaseOrder | None:
    """Create a draft purchase order from a recommendation.

    Returns None when the recommendation has no quantity or no
    supplier. The draft is not an order yet: it waits for approval.
    """
    quantity = recommendation.get("recommended_quantity") or 0
    supplier_id = recommendation.get("supplier_id")
    if not quantity or not supplier_id:
        return None
    total = recommendation.get("total_minor") or (recommendation.get("unit_cost_minor") or 0) * quantity
    listing = (
        db.query(Listing)
        .filter_by(
            organization_id=org.id,
            product_id=uuid.UUID(recommendation["product_id"]),
            store_id=uuid.UUID(recommendation["store_id"]),
        )
        .first()
        if recommendation.get("store_id")
        else None
    )
    currency = listing.currency_code if listing is not None else "USD"
    po = PurchaseOrder(
        organization_id=org.id,
        supplier_id=uuid.UUID(str(supplier_id)),
        store_id=uuid.UUID(recommendation["store_id"]) if recommendation.get("store_id") else None,
        status="draft",
        total_minor=total,
        currency_code=currency,
        created_by=user.id if user is not None else None,
        notes=recommendation.get("reorder_reason") or "",
    )
    db.add(po)
    db.flush()
    db.add(
        PurchaseOrderItem(
            purchase_order_id=po.id,
            product_id=uuid.UUID(recommendation["product_id"]),
            quantity=quantity,
            unit_cost_minor=recommendation.get("unit_cost_minor") or 0,
            total_minor=total,
        )
    )
    db.flush()
    return po


def check_stock_thresholds(db: Session, org: Organization, product_id=None, store_id=None) -> list[dict]:
    """Find stored levels below threshold: stockout, or days of stock at or below lead time.

    Uses the Phase 3 evaluation, so the trigger matches the alert
    rules the seller already sees. Returns one row per low level.
    """
    query = db.query(InventoryLevel).filter_by(organization_id=org.id)
    if product_id is not None:
        query = query.filter_by(product_id=product_id)
    if store_id is not None:
        query = query.filter_by(store_id=store_id)
    low = []
    for level in query.all():
        analysis = evaluate_level(db, level)
        below = level.quantity_available <= 0 or (
            analysis.get("days_of_inventory") is not None
            and analysis.get("days_of_inventory") <= analysis.get("lead_time_days", 7)
        )
        if below and (analysis.get("recommended_quantity") or 0) > 0:
            product = db.get(Product, level.product_id)
            low.append(
                {
                    "product_id": str(level.product_id),
                    "product_name": product.name if product else None,
                    "store_id": str(level.store_id),
                    "available": level.quantity_available,
                    "days_of_inventory": analysis.get("days_of_inventory"),
                    "velocity_per_day": analysis.get("velocity_per_day"),
                    "recommended_quantity": analysis.get("recommended_quantity"),
                    "reorder_reason": analysis.get("reorder_reason"),
                }
            )
    return low


def receive_purchase_order(db: Session, org: Organization, po: PurchaseOrder, *, user: User | None = None) -> dict:
    """Mark an ordered purchase order received and record the stock.

    Each item adds an inventory movement with reason purchase and
    increases the stored level. Receiving is only possible from the
    ordered state.
    """
    if po.status != "ordered":
        return {"received": False, "reason": f"Purchase order is {po.status}, not ordered."}
    items = db.query(PurchaseOrderItem).filter_by(purchase_order_id=po.id).all()
    received = []
    for item in items:
        level = (
            db.query(InventoryLevel)
            .filter_by(organization_id=org.id, product_id=item.product_id, store_id=po.store_id)
            .first()
        )
        if level is None:
            level = InventoryLevel(
                organization_id=org.id,
                store_id=po.store_id,
                product_id=item.product_id,
                quantity_on_hand=0,
                quantity_reserved=0,
                quantity_available=0,
            )
            db.add(level)
            db.flush()
        level.quantity_on_hand += item.quantity
        level.quantity_available += item.quantity
        level.last_synced_at = datetime.now(timezone.utc)
        db.add(
            InventoryMovement(
                organization_id=org.id,
                store_id=po.store_id,
                product_id=item.product_id,
                quantity_change=item.quantity,
                reason="purchase",
                reference_id=str(po.id),
            )
        )
        received.append({"product_id": str(item.product_id), "quantity": item.quantity})
    po.status = "received"
    db.flush()
    write_audit(
        db,
        action="automation.purchase_received",
        resource_type="purchase_order",
        resource_id=str(po.id),
        result="executed",
        organization_id=org.id,
        user_id=user.id if user is not None else None,
        details={"items": received},
    )
    return {"received": True, "items": received}


def cancel_purchase_order(db: Session, org: Organization, po: PurchaseOrder, *, user: User | None = None) -> dict:
    """Cancel a draft or pending purchase order. Ordered and received orders cannot be cancelled."""
    if po.status in ("ordered", "received"):
        return {"cancelled": False, "reason": f"Purchase order is {po.status} and cannot be cancelled."}
    po.status = "cancelled"
    db.flush()
    write_audit(
        db,
        action="automation.purchase_cancelled",
        resource_type="purchase_order",
        resource_id=str(po.id),
        result="executed",
        organization_id=org.id,
        user_id=user.id if user is not None else None,
    )
    return {"cancelled": True}


# ---------------------------------------------------------------------------
# Workflow service steps (called by the workflow runner)
# ---------------------------------------------------------------------------


def _step_check_stock_threshold(db, org, run, inputs, context) -> dict:
    product_id = inputs.get("product_id")
    store_id = inputs.get("store_id")
    low = check_stock_thresholds(
        db,
        org,
        product_id=uuid.UUID(str(product_id)) if product_id else None,
        store_id=uuid.UUID(str(store_id)) if store_id else None,
    )
    return {"low_levels": low, "count": len(low)}


def _step_forecast_and_compare(db, org, run, inputs, context) -> dict:
    low_levels = context["steps"].get("check_stock_threshold", {}).get("low_levels", [])
    if not low_levels:
        return {"recommended_quantity": 0, "reason": "No level is below threshold."}
    first = low_levels[0]
    recommendation = build_purchase_recommendation(
        db, org, uuid.UUID(first["product_id"]), uuid.UUID(first["store_id"])
    )
    return recommendation


def _step_prepare_purchase_order(db, org, run, inputs, context) -> dict:
    recommendation = context["steps"].get("forecast_and_compare", {})
    po = create_purchase_order(db, org, recommendation)
    if po is None:
        return {"purchase_order_id": None, "reason": "No purchase order could be prepared from the recommendation."}
    return {
        "purchase_order_id": str(po.id),
        "supplier_id": str(po.supplier_id),
        "total_minor": po.total_minor,
        "currency_code": po.currency_code,
    }


SERVICE_STEPS = {
    "check_stock_threshold": _step_check_stock_threshold,
    "forecast_and_compare": _step_forecast_and_compare,
    "prepare_purchase_order": _step_prepare_purchase_order,
}


def execute_purchase_order(
    db: Session,
    org: Organization,
    po: PurchaseOrder,
    *,
    approval=None,
    decision=None,
    user: User | None = None,
) -> dict:
    """Execute an approved purchase order: permission check, then mark ordered.

    The permission check runs again here with approval_granted=True,
    so a spending limit or an emergency stop still blocks the order
    even after the human approved it. An ordered purchase order is a
    record inside SellerPilot; the supplier is not contacted by any
    adapter, and the seller sends the order outside the system.
    """
    from datetime import datetime
    from datetime import timezone as _tz

    from ..models import ExecutionHistory

    check = check_permission(
        db,
        organization_id=org.id,
        agent_name="inventory_intelligence",
        action_type="purchase",
        amount_minor=po.total_minor,
        approval_granted=True,
    )
    if not check["allowed"]:
        result = {"executed": False, "reason": check["reason"]}
        if decision is not None:
            decision.execution_status = "failed"
            decision.verification_result = f"Execution was denied: {check['reason']}"
        db.add(
            ExecutionHistory(
                organization_id=org.id,
                decision_id=decision.id if decision is not None else None,
                approval_id=approval.id if approval is not None else None,
                action_type="purchase",
                status="denied",
                result_json=result,
                verified=False,
            )
        )
        db.flush()
        return result
    po.status = "ordered"
    db.flush()
    verified = db.get(PurchaseOrder, po.id).status == "ordered"
    result = {
        "executed": True,
        "verified": verified,
        "purchase_order_id": str(po.id),
        "status": "ordered",
    }
    if decision is not None:
        decision.execution_status = "executed" if verified else "unverified"
        decision.verification_result = (
            "The purchase order is marked ordered in SellerPilot. The supplier is not contacted by any adapter; "
            "the seller sends the order outside the system."
            if verified
            else "The purchase order status could not be verified after approval."
        )
    db.add(
        ExecutionHistory(
            organization_id=org.id,
            decision_id=decision.id if decision is not None else None,
            approval_id=approval.id if approval is not None else None,
            action_type="purchase",
            status="executed",
            result_json=result,
            verified=verified,
            verified_at=datetime.now(_tz.utc) if verified else None,
        )
    )
    db.flush()
    write_audit(
        db,
        action="automation.purchase_ordered",
        resource_type="purchase_order",
        resource_id=str(po.id),
        result="executed",
        organization_id=org.id,
        user_id=user.id if user is not None else None,
        details=result,
    )
    return result
