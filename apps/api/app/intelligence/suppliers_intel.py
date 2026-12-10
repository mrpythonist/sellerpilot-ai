"""Supplier reliability and supplier alerts (v0.9).

Reliability is computed from recorded history only, over the last
90 days: availability records, price history, and shipping estimate
changes. Fewer than 5 history records means no score. Alert
detection compares a new price, availability, or shipping estimate
with the previous stored value. Settled in
docs/decisions/0007-inventory-supplier-intelligence.md.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ..models import SupplierAlert, SupplierAvailability, SupplierPrice, SupplierProduct

RELIABILITY_WINDOW_DAYS = 90
RELIABILITY_MIN_RECORDS = 5
DISCONTINUED_DAYS = 90


def compute_reliability(db: Session, org_id, supplier_id, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    start = now - timedelta(days=RELIABILITY_WINDOW_DAYS)
    availability = (
        db.query(SupplierAvailability)
        .filter(
            SupplierAvailability.organization_id == org_id,
            SupplierAvailability.supplier_id == supplier_id,
            SupplierAvailability.recorded_at >= start,
        )
        .all()
    )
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
    total_records = len(availability) + len(prices)
    if total_records < RELIABILITY_MIN_RECORDS:
        return {
            "score": None,
            "reason": "insufficient_data",
            "detail": (
                f"Only {total_records} history records in the last 90 days; "
                f"at least {RELIABILITY_MIN_RECORDS} are needed."
            ),
            "components": {},
            "records_count": total_records,
        }

    in_stock = sum(1 for row in availability if row.in_stock)
    availability_rate = (in_stock / len(availability) * 100.0) if availability else 0.0

    increases = 0
    last_price: dict[str, int] = {}
    for row in prices:
        previous = last_price.get(row.supplier_product_id)
        if previous is not None and row.price_minor > previous:
            increases += 1
        last_price[row.supplier_product_id] = row.price_minor
    price_stability = max(0.0, 100.0 - 5.0 * increases)

    # Shipping estimate changes are recorded as alerts when a
    # catalog import changes an estimate, so the count of those
    # alerts in the window is the recorded change history.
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
    shipping_stability = max(0.0, 100.0 - 10.0 * shipping_changes)

    score = round(availability_rate * 0.5 + price_stability * 0.3 + shipping_stability * 0.2, 2)
    return {
        "score": score,
        "reason": None,
        "detail": "Computed from recorded price and availability history in the last 90 days.",
        "components": {
            "availability_rate": round(availability_rate, 2),
            "price_stability": round(price_stability, 2),
            "shipping_stability": round(shipping_stability, 2),
            "price_increases": increases,
            "shipping_changes": shipping_changes,
            "availability_records": len(availability),
            "price_records": len(prices),
        },
        "records_count": total_records,
    }


def detect_price_change(previous_price_minor: int | None, new_price_minor: int) -> dict | None:
    if previous_price_minor is None or previous_price_minor == new_price_minor:
        return None
    return {
        "alert_type": "price_increase" if new_price_minor > previous_price_minor else "price_decrease",
        "old_value": previous_price_minor,
        "new_value": new_price_minor,
    }


def detect_availability_change(previous_in_stock: bool | None, new_in_stock: bool) -> dict | None:
    if previous_in_stock is None or previous_in_stock == new_in_stock:
        return None
    return {
        "alert_type": "stock_out" if not new_in_stock else "stock_restored",
        "old_value": previous_in_stock,
        "new_value": new_in_stock,
    }


def detect_shipping_change(previous_days: int | None, new_days: int | None) -> dict | None:
    if previous_days is None or new_days is None or previous_days == new_days:
        return None
    return {
        "alert_type": "shipping_change",
        "old_value": previous_days,
        "new_value": new_days,
    }


def discontinued_candidates(db: Session, org_id, supplier_id, now: datetime | None = None) -> list[SupplierProduct]:
    """Supplier products that look discontinued, labelled candidates.

    A candidate was not checked in 90 days and its latest recorded
    availability is out of stock. This is a flag for the seller to
    confirm, not a confirmed discontinuation.
    """
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=DISCONTINUED_DAYS)
    candidates = []
    products = db.query(SupplierProduct).filter_by(organization_id=org_id, supplier_id=supplier_id).all()
    for product in products:
        last_checked = product.last_checked_at
        if last_checked is not None and last_checked.replace(tzinfo=timezone.utc) >= cutoff:
            continue
        latest = (
            db.query(SupplierAvailability)
            .filter_by(supplier_id=supplier_id, supplier_product_id=product.supplier_product_id)
            .order_by(SupplierAvailability.recorded_at.desc())
            .first()
        )
        if latest is not None and not latest.in_stock:
            candidates.append(product)
        elif latest is None and (product.stock_quantity or 0) == 0:
            candidates.append(product)
    return candidates
