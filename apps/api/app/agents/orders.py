"""Order exception detection (v1.0.5).

Exceptions are detected with deterministic rules over stored
orders, inventory levels, and supplier records. No exception is
invented: a rule only fires when its stored inputs exist. Every
rule names its evidence, so a seller can check it.
"""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..database import as_aware
from ..models import InventoryLevel, Order, OrderItem

FULFILLMENT_DELAY_DAYS = 3
LATE_DELIVERY_DAYS = 7

PAYMENT_ISSUE_STATUSES = {"payment_failed", "payment_pending", "failed_payment", "unpaid"}
FAILED_STATUSES = {"failed", "failed_fulfillment", "fulfillment_failed"}


def detect_order_exceptions(db: Session, org_id, order: Order, now: datetime | None = None) -> list[dict]:
    """Detect exceptions for one stored order."""
    now = now or datetime.now(timezone.utc)
    status = (order.status or "").lower()
    exceptions: list[dict] = []
    ordered_at = as_aware(order.ordered_at)
    if status in PAYMENT_ISSUE_STATUSES:
        exceptions.append(
            {
                "exception_type": "payment_issue",
                "severity": "critical",
                "detail": f"Order status is '{order.status}', which indicates a payment problem.",
                "evidence": {"status": order.status},
            }
        )
    if status in FAILED_STATUSES:
        exceptions.append(
            {
                "exception_type": "failed_fulfillment",
                "severity": "critical",
                "detail": f"Order status is '{order.status}', which indicates failed fulfillment.",
                "evidence": {"status": order.status},
            }
        )
    if status == "cancellation_requested":
        exceptions.append(
            {
                "exception_type": "cancellation_request",
                "severity": "warning",
                "detail": "The buyer requested cancellation.",
                "evidence": {"status": order.status},
            }
        )
    if ordered_at is not None and order.fulfilled_at is None:
        age_days = (now - ordered_at).days
        if age_days >= LATE_DELIVERY_DAYS:
            exceptions.append(
                {
                    "exception_type": "late_delivery_risk",
                    "severity": "critical",
                    "detail": f"Order is {age_days} days old and still unfulfilled.",
                    "evidence": {"ordered_at": ordered_at.isoformat(), "age_days": age_days},
                }
            )
        elif age_days >= FULFILLMENT_DELAY_DAYS:
            exceptions.append(
                {
                    "exception_type": "fulfillment_delay",
                    "severity": "warning",
                    "detail": f"Order is {age_days} days old and still unfulfilled.",
                    "evidence": {"ordered_at": ordered_at.isoformat(), "age_days": age_days},
                }
            )
    if order.fulfilled_at is not None and not order.tracking_number:
        exceptions.append(
            {
                "exception_type": "tracking_issue",
                "severity": "warning",
                "detail": "Order is fulfilled but has no tracking number stored.",
                "evidence": {"fulfilled_at": as_aware(order.fulfilled_at).isoformat()},
            }
        )
    if ordered_at is not None and order.fulfilled_at is None:
        items = db.query(OrderItem).filter_by(order_id=order.id).all()
        for item in items:
            if item.product_id is None:
                continue
            levels = db.query(InventoryLevel).filter_by(organization_id=org_id, product_id=item.product_id).all()
            if levels and all(level.quantity_available <= 0 for level in levels):
                exceptions.append(
                    {
                        "exception_type": "supplier_stock_issue",
                        "severity": "warning",
                        "detail": f"Product {item.product_id} has no available stock in any stored level.",
                        "evidence": {"product_id": str(item.product_id)},
                    }
                )
                break
    return exceptions


def resolution_recommendations(exception_type: str) -> list[str]:
    """Deterministic resolution options for an exception type."""
    return {
        "payment_issue": [
            "Contact the buyer to confirm the payment method.",
            "Check the marketplace payment status before reshipping.",
        ],
        "fulfillment_delay": [
            "Check the supplier stock and shipping estimate.",
            "Message the buyer with the current fulfillment status.",
        ],
        "tracking_issue": [
            "Add the tracking number from the carrier.",
            "Confirm the shipment with the fulfillment provider.",
        ],
        "late_delivery_risk": [
            "Contact the buyer with a revised delivery estimate.",
            "Check the carrier tracking and the supplier stock.",
        ],
        "supplier_stock_issue": [
            "Check alternative suppliers for the product.",
            "Contact the buyer about a delay or a substitute.",
        ],
        "cancellation_request": [
            "Confirm the cancellation with the buyer before acting.",
            "Do not cancel or refund without seller approval.",
        ],
        "failed_fulfillment": [
            "Check the fulfillment provider error and retry only after approval.",
            "Contact the buyer with the current status.",
        ],
    }.get(exception_type, ["Review the order and contact the buyer."])
