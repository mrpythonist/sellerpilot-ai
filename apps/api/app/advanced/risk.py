"""Supplier risk prediction, advanced competitor intelligence, and
cross-marketplace analytics (v1.4).

Supplier risk is a deterministic rule score, not a prediction model:
it combines the Phase 3 reliability score with the recorded price
increases, stock-outs, and shipping changes in the last 90 days,
plus the discontinued-candidate flag. Every contributing fact is
listed in the result, so the risk level can be checked by hand.

Competitor intelligence compares stored snapshots with the seller's
own stored listing price: price position, change velocity, and the
time since the last change. Cross-marketplace analytics aggregate
stored orders and listings per store and per product. Nothing here
fetches live data.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..intelligence.suppliers_intel import compute_reliability, discontinued_candidates
from ..models import (
    CompetitorSnapshot,
    CompetitorTracking,
    Listing,
    Order,
    OrderItem,
    Product,
    Store,
    Supplier,
    SupplierAlert,
    SupplierPrice,
)
from .forecasting import ensure_aware

RISK_WINDOW_DAYS = 90
RISK_HIGH_SCORE = 60
RISK_MEDIUM_SCORE = 75


def predict_supplier_risk(db: Session, org_id, supplier_id, *, now: datetime | None = None) -> dict:
    """Predict supplier risk from recorded history only.

    Risk points: reliability below 60 adds 40, below 75 adds 20;
    each price increase in the window adds 5 (capped at 15); each
    stock-out adds 10 (capped at 20); each shipping change adds 5
    (capped at 10); a discontinued candidate adds 25. A supplier
    with fewer than 5 history records has no reliability score, so
    the risk is reported as unknown with that reason, never guessed.
    """
    now = now or datetime.now(timezone.utc)
    start = now - timedelta(days=RISK_WINDOW_DAYS)
    supplier = db.query(Supplier).filter_by(id=supplier_id, organization_id=org_id).first()
    if supplier is None:
        return {
            "available": False,
            "reason": "Supplier not found in this organization.",
            "risk_level": None,
            "risk_score": None,
        }
    reliability = compute_reliability(db, org_id, supplier_id, now=now)
    if reliability["score"] is None:
        return {
            "available": False,
            "reason": reliability["detail"],
            "risk_level": None,
            "risk_score": None,
            "reliability": reliability,
        }
    prices = (
        db.query(SupplierPrice)
        .filter(
            SupplierPrice.organization_id == org_id,
            SupplierPrice.supplier_id == supplier_id,
            SupplierPrice.recorded_at >= start,
        )
        .order_by(SupplierPrice.recorded_at)
        .all()
    )
    increases = 0
    last_price: dict[str, int] = {}
    for row in prices:
        previous = last_price.get(row.supplier_product_id)
        if previous is not None and row.price_minor > previous:
            increases += 1
        last_price[row.supplier_product_id] = row.price_minor
    stock_outs = (
        db.query(SupplierAlert)
        .filter(
            SupplierAlert.organization_id == org_id,
            SupplierAlert.supplier_id == supplier_id,
            SupplierAlert.alert_type == "stock_out",
            SupplierAlert.created_at >= start,
        )
        .count()
    )
    shipping_changes = (
        db.query(SupplierAlert)
        .filter(
            SupplierAlert.organization_id == org_id,
            SupplierAlert.supplier_id == supplier_id,
            SupplierAlert.alert_type == "shipping_change",
            SupplierAlert.created_at >= start,
        )
        .count()
    )
    is_discontinued_candidate = bool(discontinued_candidates(db, org_id, supplier_id, now=now))
    points = 0
    reasons: list[str] = []
    score = reliability["score"]
    if score < RISK_HIGH_SCORE:
        points += 40
        reasons.append(f"Reliability score {score} is below {RISK_HIGH_SCORE}.")
    elif score < RISK_MEDIUM_SCORE:
        points += 20
        reasons.append(f"Reliability score {score} is below {RISK_MEDIUM_SCORE}.")
    points += min(15, 5 * increases)
    if increases:
        reasons.append(f"{increases} price increases in the last {RISK_WINDOW_DAYS} days.")
    points += min(20, 10 * stock_outs)
    if stock_outs:
        reasons.append(f"{stock_outs} stock-out alerts in the last {RISK_WINDOW_DAYS} days.")
    points += min(10, 5 * shipping_changes)
    if shipping_changes:
        reasons.append(f"{shipping_changes} shipping estimate changes in the last {RISK_WINDOW_DAYS} days.")
    if is_discontinued_candidate:
        points += 25
        reasons.append("A mapped supplier product is a discontinued candidate.")
    risk_score = min(100, points)
    if risk_score >= 60:
        risk_level = "high"
    elif risk_score >= 30:
        risk_level = "medium"
    else:
        risk_level = "low"
        if not reasons:
            reasons.append("No risk signals in the recorded history.")
    return {
        "available": True,
        "reason": None,
        "risk_level": risk_level,
        "risk_score": risk_score,
        "reliability_score": score,
        "inputs": {
            "price_increases": increases,
            "stock_outs": stock_outs,
            "shipping_changes": shipping_changes,
            "discontinued_candidate": is_discontinued_candidate,
            "window_days": RISK_WINDOW_DAYS,
        },
        "reasons": reasons,
    }


def competitor_position(db: Session, org_id, tracking_id, *, now: datetime | None = None) -> dict:
    """Price position and change velocity for one tracked competitor.

    Uses the two latest stored snapshots and the seller's own stored
    listing for the same product. A tracking with no snapshots, or a
    product with no stored listing price, reports the missing part as
    unavailable instead of guessing it.
    """
    now = now or datetime.now(timezone.utc)
    tracking = db.query(CompetitorTracking).filter_by(id=tracking_id, organization_id=org_id).first()
    if tracking is None:
        return {"available": False, "reason": "Competitor tracking not found.", "position": None}
    snapshots = (
        db.query(CompetitorSnapshot)
        .filter_by(organization_id=org_id, tracking_id=tracking.id)
        .order_by(CompetitorSnapshot.captured_at.desc())
        .limit(30)
        .all()
    )
    if not snapshots:
        return {
            "available": False,
            "reason": "No snapshots are stored for this tracking yet.",
            "position": None,
        }
    latest = snapshots[0]
    previous = snapshots[1] if len(snapshots) > 1 else None
    price_change_pct = None
    if previous is not None and previous.price_minor and latest.price_minor:
        price_change_pct = round((latest.price_minor - previous.price_minor) / previous.price_minor * 100.0, 1)
    # Snapshots are newest first, so consecutive pairs are
    # (snapshots[i], snapshots[i + 1]) as (newer, older).
    pairs = [(snapshots[i], snapshots[i + 1]) for i in range(len(snapshots) - 1)]
    changes = sum(
        1
        for newer, older in pairs
        if older.price_minor is not None and newer.price_minor is not None and older.price_minor != newer.price_minor
    )
    window_start = now - timedelta(days=30)
    changes_30d = sum(
        1
        for newer, older in pairs
        if ensure_aware(newer.captured_at) >= window_start
        and older.price_minor is not None
        and newer.price_minor is not None
        and older.price_minor != newer.price_minor
    )
    our_listing = None
    position = None
    if tracking.product_id is not None:
        our_listing = (
            db.query(Listing)
            .filter_by(organization_id=org_id, product_id=tracking.product_id)
            .filter(Listing.price_minor.isnot(None))
            .order_by(Listing.updated_at.desc())
            .first()
        )
        if our_listing is not None and latest.price_minor is not None:
            if latest.price_minor < our_listing.price_minor:
                position = "competitor_below"
            elif latest.price_minor > our_listing.price_minor:
                position = "competitor_above"
            else:
                position = "equal"
    return {
        "available": True,
        "reason": None,
        "tracking_id": str(tracking.id),
        "provider": tracking.provider,
        "latest_price_minor": latest.price_minor,
        "previous_price_minor": previous.price_minor if previous else None,
        "price_change_percent": price_change_pct,
        "price_changes_total": changes,
        "price_changes_last_30_days": changes_30d,
        "latest_quantity": latest.quantity,
        "latest_status": latest.status,
        "latest_captured_at": ensure_aware(latest.captured_at).isoformat() if latest.captured_at else None,
        "our_price_minor": our_listing.price_minor if our_listing else None,
        "position": position,
        "position_reason": (
            "No stored listing price for this product, so no position can be computed."
            if position is None and tracking.product_id is not None
            else None
        ),
    }


def cross_marketplace(db: Session, org_id, *, days: int = 30, product_id=None, now: datetime | None = None) -> dict:
    """Revenue, units, and price spread per store and per product.

    All figures come from stored orders, order items, and listings.
    A product with listings on several stores shows its price spread;
    a store with no orders in the window shows zero revenue with its
    order count, never an invented figure.
    """
    now = now or datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    stores = db.query(Store).filter_by(organization_id=org_id, deleted_at=None).all()
    if not stores:
        return {
            "available": False,
            "reason": "No stores exist for this organization yet.",
            "stores": [],
            "products": [],
        }
    store_rows = []
    for store in stores:
        totals = (
            db.query(func.count(Order.id), func.coalesce(func.sum(Order.total_minor), 0))
            .filter(Order.organization_id == org_id, Order.store_id == store.id, Order.created_at >= start)
            .first()
        )
        store_rows.append(
            {
                "store_id": str(store.id),
                "name": store.name,
                "provider": store.provider,
                "orders": totals[0],
                "revenue_minor": int(totals[1] or 0),
                "listings": db.query(Listing).filter_by(organization_id=org_id, store_id=store.id).count(),
            }
        )
    product_query = (
        db.query(
            OrderItem.product_id,
            func.coalesce(func.sum(OrderItem.quantity), 0),
            func.coalesce(func.sum(OrderItem.quantity * func.coalesce(OrderItem.price_minor, 0)), 0),
        )
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.organization_id == org_id, Order.created_at >= start, OrderItem.product_id.isnot(None))
    )
    if product_id is not None:
        product_query = product_query.filter(OrderItem.product_id == product_id)
    product_rows = []
    for pid, units, revenue in product_query.group_by(OrderItem.product_id).all():
        listings = (
            db.query(Listing)
            .filter_by(organization_id=org_id, product_id=pid)
            .filter(Listing.price_minor.isnot(None))
            .all()
        )
        prices = [row.price_minor for row in listings]
        product = db.query(Product).filter_by(id=pid).first()
        product_rows.append(
            {
                "product_id": str(pid),
                "name": product.name if product else None,
                "units_sold": int(units),
                "revenue_minor": int(revenue or 0),
                "stores_listed": len({row.store_id for row in listings}),
                "lowest_price_minor": min(prices) if prices else None,
                "highest_price_minor": max(prices) if prices else None,
                "price_spread_minor": (max(prices) - min(prices)) if prices else None,
            }
        )
    return {
        "available": True,
        "reason": None,
        "window_days": days,
        "stores": store_rows,
        "products": sorted(product_rows, key=lambda row: row["revenue_minor"], reverse=True),
    }
