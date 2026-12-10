"""Inventory analysis (v0.9).

Velocity comes from synced orders in the last 30 days. With no
orders in the window, velocity is unavailable and days of inventory
is null. Thresholds and the reorder formula are settled in
docs/decisions/0007-inventory-supplier-intelligence.md.
"""

import math
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ..models import InventoryLevel, InventoryMovement, Order, OrderItem

VELOCITY_WINDOW_DAYS = 30
OVERSTOCK_DAYS = 90
STALE_LEVEL_DAYS = 7
DEFAULT_LEAD_TIME_DAYS = 7
SAFETY_DAYS = 7


def velocity_per_day(db: Session, product_id, now: datetime | None = None) -> float | None:
    now = now or datetime.now(timezone.utc)
    start = now - timedelta(days=VELOCITY_WINDOW_DAYS)
    rows = (
        db.query(OrderItem.quantity)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(
            OrderItem.product_id == product_id,
            Order.ordered_at.isnot(None),
            Order.ordered_at >= start,
            Order.ordered_at < now,
        )
        .all()
    )
    total = sum(row[0] for row in rows)
    if total == 0:
        return None
    return total / VELOCITY_WINDOW_DAYS


def days_of_inventory(available: int, velocity: float | None) -> float | None:
    if velocity is None or velocity <= 0:
        return None
    return round(available / velocity, 1)


def evaluate_level(
    db: Session, level: InventoryLevel, lead_time_days: int | None = None, now: datetime | None = None
) -> dict:
    """Evaluate one inventory level and return its analysis."""
    now = now or datetime.now(timezone.utc)
    velocity = velocity_per_day(db, level.product_id, now)
    available = level.quantity_available
    days = days_of_inventory(available, velocity)
    lead = lead_time_days if lead_time_days is not None else DEFAULT_LEAD_TIME_DAYS
    alerts: list[dict] = []
    if available <= 0:
        alerts.append({"type": "stockout", "severity": "critical", "detail": "Available quantity is zero."})
    elif days is not None and days <= lead:
        alerts.append(
            {
                "type": "stockout",
                "severity": "warning",
                "detail": f"Days of inventory ({days}) is at or below the lead time of {lead} days.",
            }
        )
    if days is not None and days > OVERSTOCK_DAYS:
        alerts.append(
            {
                "type": "overstock",
                "severity": "warning",
                "detail": f"Days of inventory ({days}) is above the overstock threshold of {OVERSTOCK_DAYS} days.",
            }
        )
    if level.quantity_available != level.quantity_on_hand - level.quantity_reserved:
        alerts.append(
            {
                "type": "discrepancy",
                "severity": "warning",
                "detail": "Available quantity does not equal on hand minus reserved.",
            }
        )
    if level.last_synced_at is not None:
        age_days = (now - level.last_synced_at.replace(tzinfo=timezone.utc)).days
        if age_days > STALE_LEVEL_DAYS:
            alerts.append(
                {
                    "type": "discrepancy",
                    "severity": "info",
                    "detail": f"Inventory level has not synced in {age_days} days.",
                }
            )
    recommended = None
    reorder_reason = None
    if velocity is None:
        reorder_reason = "Velocity is unavailable: no orders in the last 30 days."
    else:
        target = math.ceil(velocity * (lead + SAFETY_DAYS))
        recommended = max(0, target - available)
        if recommended == 0:
            reorder_reason = "Available stock covers the lead time plus safety stock."
        else:
            reorder_reason = (
                f"Target stock for {lead + SAFETY_DAYS} days at {round(velocity, 3)} units per day "
                f"is {target} units; {available} are available."
            )
    return {
        "velocity_per_day": round(velocity, 3) if velocity is not None else None,
        "days_of_inventory": days,
        "lead_time_days": lead,
        "alerts": alerts,
        "recommended_quantity": recommended,
        "reorder_reason": reorder_reason,
    }


def stock_movements(db: Session, product_id, store_id=None, limit: int = 100) -> list[InventoryMovement]:
    query = db.query(InventoryMovement).filter_by(product_id=product_id).order_by(InventoryMovement.created_at.desc())
    if store_id is not None:
        query = query.filter_by(store_id=store_id)
    return query.limit(limit).all()
