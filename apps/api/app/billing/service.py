"""Subscription, billing, and usage metering service (v1.2).

Rules settled here, see docs/decisions/0010-stripe-test-mode-billing.md:

- Plans are configurable limits only. No prices and no Stripe price
  ids exist, so an invoice totals zero minor units until Aqib sets a
  price. No charge is ever recorded without a price.
- An organization with no subscription row is treated as the starter
  plan. Upgrades take effect at once; downgrades are scheduled for
  the end of the current period.
- Usage metering counts real stored usage: stores, products, agent
  runs, AI tokens (stub counts, marked as such), workflow runs, and
  orders created this month. Storage is reported unavailable because
  no per-organization storage accounting exists yet.
- Enforcement refuses the action when a limit is reached: creating a
  store, creating a product, starting an agent run, or starting a
  workflow. Order sync only flags an overage, it never drops synced
  order data.
- Every billing action is persistent and auditable: subscription
  rows, invoices, payment attempts, usage records, and audit log rows.
"""

from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..audit import write_audit
from ..database import as_aware, utcnow
from ..models import (
    AgentRun,
    Invoice,
    Order,
    Organization,
    PaymentAttempt,
    Plan,
    Product,
    Store,
    Subscription,
    UsageRecord,
    User,
    WorkflowRun,
)
from .stripe_client import BillingError, get_stripe_client

PLAN_ORDER = ("starter", "growth", "professional", "enterprise")

# Limit keys seeded on plans by migration 0001. A missing key means
# the plan does not limit that metric.
LIMIT_KEYS = {
    "stores": "stores",
    "products_monitored": "products_monitored",
    "agent_executions": "agent_executions_per_month",
    "ai_tokens": "ai_tokens_per_month",
    "workflow_executions": "workflow_executions_per_month",
    "orders_processed": "orders_processed_per_month",
    "storage_mb": "storage_mb",
}


class PlanLimitExceeded(ValueError):
    """Raised when stored usage has reached the plan limit."""

    def __init__(self, metric: str, used: int, limit: int, plan_name: str):
        self.metric = metric
        self.used = used
        self.limit = limit
        self.plan_name = plan_name
        super().__init__(
            f"Plan limit reached for {metric}: {used} of {limit} used on the {plan_name} plan. "
            "Upgrade the plan to continue."
        )


def current_period() -> tuple[datetime, datetime]:
    now = datetime.now(timezone.utc)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    return start, end


def current_period_label() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def get_plan(db: Session, plan_name: str) -> Plan | None:
    return db.query(Plan).filter_by(name=plan_name).first()


def get_subscription(db: Session, org: Organization) -> Subscription | None:
    return db.query(Subscription).filter_by(organization_id=org.id).first()


def apply_pending_plan(db: Session, subscription: Subscription) -> bool:
    """Move a scheduled downgrade into effect when its time has come."""
    if subscription.pending_plan_id is None or subscription.pending_plan_effective_at is None:
        return False
    if datetime.now(timezone.utc) < as_aware(subscription.pending_plan_effective_at):
        return False
    subscription.plan_id = subscription.pending_plan_id
    subscription.pending_plan_id = None
    subscription.pending_plan_effective_at = None
    db.flush()
    return True


def get_plan_for_org(db: Session, org: Organization) -> tuple[Plan, Subscription | None]:
    """The effective plan for an organization and its subscription row.

    No subscription row means the starter plan. A scheduled downgrade
    whose time has come is the effective plan here, but it is only
    persisted by apply_pending_plan (Celery task
    apply_pending_downgrades), never by a read.
    """
    subscription = get_subscription(db, org)
    if subscription is not None:
        plan_id = subscription.plan_id
        if (
            subscription.pending_plan_id is not None
            and subscription.pending_plan_effective_at is not None
            and datetime.now(timezone.utc) >= as_aware(subscription.pending_plan_effective_at)
        ):
            plan_id = subscription.pending_plan_id
        plan = db.get(Plan, plan_id)
        if plan is not None:
            return plan, subscription
    plan = get_plan(db, "starter")
    assert plan is not None, "starter plan must be seeded"
    return plan, subscription


def _live_counts(db: Session, org: Organization) -> dict[str, int | None]:
    start, _ = current_period()
    token_total = (
        db.query(func.coalesce(func.sum(AgentRun.tokens_used), 0))
        .filter(AgentRun.organization_id == org.id, AgentRun.created_at >= start)
        .scalar()
    )
    return {
        "stores": db.query(Store).filter_by(organization_id=org.id, deleted_at=None).count(),
        "products_monitored": db.query(Product).filter_by(organization_id=org.id, deleted_at=None).count(),
        "agent_executions": db.query(AgentRun)
        .filter(AgentRun.organization_id == org.id, AgentRun.created_at >= start)
        .count(),
        "ai_tokens": int(token_total or 0),
        "workflow_executions": db.query(WorkflowRun)
        .filter(WorkflowRun.organization_id == org.id, WorkflowRun.started_at >= start)
        .count(),
        "orders_processed": db.query(Order).filter(Order.organization_id == org.id, Order.created_at >= start).count(),
        "storage_mb": None,
    }


def live_usage(db: Session, org: Organization) -> dict:
    """Current month usage against the effective plan limits.

    Counts come from the stored business tables, not from estimates.
    A limit of -1 means unlimited. Storage is unavailable: no
    per-organization storage accounting exists yet, so it is reported
    as unavailable rather than guessed.
    """
    plan, subscription = get_plan_for_org(db, org)
    limits = plan.limits_json or {}
    counts = _live_counts(db, org)
    period_start, period_end = current_period()
    entries = {}
    for metric, limit_key in LIMIT_KEYS.items():
        limit = limits.get(limit_key)
        used = counts[metric]
        if metric == "storage_mb":
            entries[metric] = {
                "used": None,
                "limit": limit,
                "unlimited": limit == -1,
                "over": False,
                "available": False,
                "reason": "Per-organization storage accounting is not implemented yet.",
            }
            continue
        unlimited = limit is None or limit == -1
        entries[metric] = {
            "used": used,
            "limit": None if unlimited else limit,
            "unlimited": unlimited,
            "over": (not unlimited) and used is not None and used >= limit,
            "available": True,
            "reason": None,
        }
    return {
        "organization_id": str(org.id),
        "plan": plan.name,
        "subscription_status": subscription.status if subscription else "none",
        "subscription_provider_mode": subscription.provider_mode if subscription else None,
        "period": current_period_label(),
        "period_start": period_start.isoformat(),
        "period_end": period_end.isoformat(),
        "token_source": "stub",
        "token_note": (
            "AI token counts come from the stub model provider. No live model call has been made, "
            "so these are stub token counts, not real billed tokens."
        ),
        "metrics": entries,
    }


def record_usage(db: Session, org: Organization, metric: str, quantity: int = 1) -> UsageRecord:
    """Add to the metered usage log for the current month."""
    period = current_period_label()
    row = db.query(UsageRecord).filter_by(organization_id=org.id, metric=metric, period=period).first()
    if row is None:
        row = UsageRecord(organization_id=org.id, metric=metric, period=period, quantity=quantity)
        db.add(row)
    else:
        row.quantity += quantity
        row.recorded_at = utcnow()
    db.flush()
    return row


def enforce_limit(db: Session, org: Organization, metric: str) -> dict:
    """Refuse the action when the plan limit for a metric is reached.

    Raises PlanLimitExceeded. Returns the usage entry otherwise.
    """
    usage = live_usage(db, org)
    entry = usage["metrics"][metric]
    if entry["available"] and entry["over"]:
        raise PlanLimitExceeded(metric, entry["used"], entry["limit"], usage["plan"])
    return entry


def _audit(
    db: Session,
    *,
    org: Organization,
    user: User | None,
    action: str,
    resource_id: str,
    result: str,
    details: dict | None = None,
):
    write_audit(
        db,
        action=action,
        resource_type="subscription",
        resource_id=resource_id,
        result=result,
        organization_id=org.id,
        user_id=user.id if user else None,
        details=details or {},
    )


def _next_invoice_number(db: Session, org: Organization) -> str:
    year = datetime.now(timezone.utc).year
    count = db.query(Invoice).filter_by(organization_id=org.id).count()
    return f"INV-{year}-{count + 1:04d}"


def subscribe(
    db: Session,
    org: Organization,
    user: User,
    plan_name: str,
    payment_method: str | None = None,
) -> Subscription:
    """Create a subscription for a plan through the billing provider.

    With no prices set there is nothing to charge, so the subscription
    is recorded active with a zero-value first invoice. A declined
    test payment method records a failed payment attempt and leaves
    the subscription incomplete, then raises BillingError.
    """
    plan = get_plan(db, plan_name)
    if plan is None:
        raise BillingError(f"Unknown plan: {plan_name}.")
    existing = get_subscription(db, org)
    if existing is not None and existing.status in ("active", "trialing", "past_due"):
        raise BillingError(f"Organization already has a {existing.status} subscription.")
    client = get_stripe_client()
    customer = client.create_customer(email=user.email, name=org.name, organization_id=str(org.id))
    try:
        provider_sub = client.create_subscription(
            customer_id=customer["id"], plan_name=plan_name, payment_method=payment_method
        )
    except BillingError as exc:
        if existing is not None:
            subscription = existing
            subscription.plan_id = plan.id
            subscription.status = "incomplete"
            subscription.stripe_customer_id = customer["id"]
            subscription.stripe_subscription_id = None
            subscription.provider_mode = client.provider_mode
        else:
            subscription = Subscription(
                organization_id=org.id,
                plan_id=plan.id,
                status="incomplete",
                stripe_customer_id=customer["id"],
                stripe_subscription_id=None,
                provider_mode=client.provider_mode,
                currency_code=org.currency_code,
            )
            db.add(subscription)
        db.flush()
        db.add(
            PaymentAttempt(
                organization_id=org.id,
                subscription_id=subscription.id,
                status="failed",
                provider=client.provider,
                provider_mode=client.provider_mode,
                provider_ref=None,
                failure_code="card_declined",
                failure_message=str(exc),
                amount_minor=0,
                currency_code=org.currency_code,
                payment_method=payment_method,
            )
        )
        _audit(
            db,
            org=org,
            user=user,
            action="subscription_payment_failed",
            resource_id=str(subscription.id),
            result="failed",
            details={"plan": plan_name, "error": str(exc)},
        )
        db.commit()
        raise
    start = provider_sub["current_period_start"]
    end = provider_sub["current_period_end"]
    if isinstance(start, str):
        start = datetime.fromisoformat(start)
    if isinstance(end, str):
        end = datetime.fromisoformat(end)
    if existing is not None:
        subscription = existing
        subscription.plan_id = plan.id
        subscription.status = provider_sub["status"]
        subscription.stripe_customer_id = customer["id"]
        subscription.stripe_subscription_id = provider_sub["id"]
        subscription.provider_mode = client.provider_mode
        subscription.current_period_start = start
        subscription.current_period_end = end
        subscription.cancel_at_period_end = False
        subscription.canceled_at = None
        subscription.pending_plan_id = None
        subscription.pending_plan_effective_at = None
    else:
        subscription = Subscription(
            organization_id=org.id,
            plan_id=plan.id,
            status=provider_sub["status"],
            stripe_customer_id=customer["id"],
            stripe_subscription_id=provider_sub["id"],
            provider_mode=client.provider_mode,
            currency_code=org.currency_code,
            current_period_start=start,
            current_period_end=end,
        )
        db.add(subscription)
    db.flush()
    _audit(
        db,
        org=org,
        user=user,
        action="subscription_created",
        resource_id=str(subscription.id),
        result="success",
        details={"plan": plan_name, "provider_mode": client.provider_mode},
    )
    db.commit()
    return subscription


def change_plan(db: Session, org: Organization, user: User, plan_name: str) -> Subscription:
    """Change plan. Upgrades apply at once, downgrades at period end.

    An organization with no subscription yet subscribes to the plan.
    """
    plan = get_plan(db, plan_name)
    if plan is None:
        raise BillingError(f"Unknown plan: {plan_name}.")
    subscription = get_subscription(db, org)
    if subscription is None:
        return subscribe(db, org, user, plan_name)
    current_plan = db.get(Plan, subscription.plan_id)
    current_name = current_plan.name if current_plan else "starter"
    if current_name == plan_name and subscription.pending_plan_id is None:
        return subscription
    if PLAN_ORDER.index(plan_name) > PLAN_ORDER.index(current_name):
        subscription.plan_id = plan.id
        subscription.pending_plan_id = None
        subscription.pending_plan_effective_at = None
        _audit(
            db,
            org=org,
            user=user,
            action="subscription_upgraded",
            resource_id=str(subscription.id),
            result="success",
            details={"from_plan": current_name, "to_plan": plan_name},
        )
    else:
        period_end = subscription.current_period_end or current_period()[1]
        subscription.pending_plan_id = plan.id
        subscription.pending_plan_effective_at = period_end
        _audit(
            db,
            org=org,
            user=user,
            action="subscription_downgrade_scheduled",
            resource_id=str(subscription.id),
            result="success",
            details={"from_plan": current_name, "to_plan": plan_name, "effective_at": period_end.isoformat()},
        )
    db.commit()
    return subscription


def cancel_subscription(db: Session, org: Organization, user: User, at_period_end: bool = True) -> Subscription:
    subscription = get_subscription(db, org)
    if subscription is None:
        raise BillingError("Organization has no subscription to cancel.")
    if subscription.status == "canceled":
        raise BillingError("Subscription is already canceled.")
    client = get_stripe_client()
    if subscription.stripe_subscription_id:
        client.cancel_subscription(subscription_id=subscription.stripe_subscription_id, at_period_end=at_period_end)
    if at_period_end:
        subscription.cancel_at_period_end = True
    else:
        subscription.status = "canceled"
        subscription.canceled_at = utcnow()
        subscription.cancel_at_period_end = False
    _audit(
        db,
        org=org,
        user=user,
        action="subscription_cancelled",
        resource_id=str(subscription.id),
        result="success",
        details={"at_period_end": at_period_end},
    )
    db.commit()
    return subscription


def reactivate_subscription(db: Session, org: Organization, user: User) -> Subscription:
    subscription = get_subscription(db, org)
    if subscription is None:
        raise BillingError("Organization has no subscription to reactivate.")
    if not subscription.cancel_at_period_end and subscription.status != "canceled":
        raise BillingError("Subscription is not scheduled for cancellation.")
    client = get_stripe_client()
    if subscription.stripe_subscription_id and subscription.cancel_at_period_end:
        client.reactivate_subscription(subscription_id=subscription.stripe_subscription_id)
    subscription.cancel_at_period_end = False
    if subscription.status == "canceled":
        subscription.status = "active"
        subscription.canceled_at = None
    _audit(
        db,
        org=org,
        user=user,
        action="subscription_reactivated",
        resource_id=str(subscription.id),
        result="success",
        details={},
    )
    db.commit()
    return subscription


def generate_invoice(
    db: Session, org: Organization, user: User | None, subscription: Subscription | None = None
) -> Invoice:
    """Generate an invoice for the current period from metered usage.

    Lines show the plan and the metered usage for the period. With no
    plan prices set the amount due is zero and the invoice is recorded
    paid for zero due. No charge is invented.
    """
    subscription = subscription or get_subscription(db, org)
    usage = live_usage(db, org)
    plan_name = usage["plan"]
    lines = [
        {
            "description": f"{plan_name} plan subscription",
            "amount_minor": 0,
            "note": "No price is set for this plan yet, so the subscription charge is zero.",
        }
    ]
    for metric, entry in usage["metrics"].items():
        if entry["available"]:
            lines.append(
                {
                    "description": f"Usage: {metric}",
                    "amount_minor": 0,
                    "used": entry["used"],
                    "limit": entry["limit"],
                }
            )
    period_start, period_end = current_period()
    invoice = Invoice(
        organization_id=org.id,
        subscription_id=subscription.id if subscription else None,
        number=_next_invoice_number(db, org),
        status="paid",
        amount_due_minor=0,
        amount_paid_minor=0,
        currency_code=org.currency_code,
        period_start=period_start,
        period_end=period_end,
        stripe_invoice_id=None,
        provider_mode=subscription.provider_mode if subscription else "stub",
        lines_json={"lines": lines, "provider_mode": subscription.provider_mode if subscription else "stub"},
        due_at=period_end,
        paid_at=utcnow(),
    )
    db.add(invoice)
    if user is not None:
        _audit(
            db,
            org=org,
            user=user,
            action="invoice_generated",
            resource_id=str(invoice.id),
            result="success",
            details={"number": invoice.number, "amount_due_minor": 0},
        )
    db.commit()
    return invoice


def pay_invoice(
    db: Session,
    org: Organization,
    user: User,
    invoice: Invoice,
    payment_method: str | None = None,
) -> tuple[Invoice, PaymentAttempt]:
    """Attempt payment for an invoice through the billing provider.

    A zero invoice is already paid. A failed attempt records the
    failure, moves the subscription to past_due, and raises
    BillingError; the caller reports the failure, it is not hidden.
    """
    if invoice.status == "paid":
        raise BillingError("Invoice is already paid.")
    if invoice.amount_due_minor == 0:
        invoice.status = "paid"
        invoice.amount_paid_minor = 0
        invoice.paid_at = utcnow()
        db.commit()
        return invoice, None  # type: ignore[return-value]
    client = get_stripe_client()
    subscription = get_subscription(db, org)
    result = client.attempt_payment(
        customer_id=subscription.stripe_customer_id if subscription else "",
        amount_minor=invoice.amount_due_minor,
        currency_code=invoice.currency_code,
        payment_method=payment_method,
    )
    attempt = PaymentAttempt(
        organization_id=org.id,
        invoice_id=invoice.id,
        subscription_id=subscription.id if subscription else None,
        status=result["status"],
        provider=client.provider,
        provider_mode=client.provider_mode,
        provider_ref=result.get("provider_ref"),
        failure_code=result.get("failure_code"),
        failure_message=result.get("failure_message"),
        amount_minor=invoice.amount_due_minor,
        currency_code=invoice.currency_code,
        payment_method=payment_method,
    )
    db.add(attempt)
    if result["status"] == "succeeded":
        invoice.status = "paid"
        invoice.amount_paid_minor = invoice.amount_due_minor
        invoice.paid_at = utcnow()
    else:
        if subscription is not None:
            subscription.status = "past_due"
        _audit(
            db,
            org=org,
            user=user,
            action="invoice_payment_failed",
            resource_id=str(invoice.id),
            result="failed",
            details={"failure_code": result.get("failure_code")},
        )
    db.commit()
    if result["status"] != "succeeded":
        raise BillingError(f"Payment failed: {result.get('failure_message') or result.get('failure_code')}")
    return invoice, attempt


def handle_provider_event(db: Session, event: dict) -> dict:
    """Apply a Stripe webhook event to the stored subscription state.

    Handles invoice.payment_failed, customer.subscription.deleted,
    and customer.subscription.updated. Unknown event types are
    recorded in the result and ignored, not treated as errors.
    """
    event_type = event.get("type")
    obj = (event.get("data") or {}).get("object") or {}
    provider_sub_id = obj.get("subscription") or obj.get("id")
    subscription = None
    if provider_sub_id:
        subscription = db.query(Subscription).filter_by(stripe_subscription_id=provider_sub_id).first()
    if event_type == "invoice.payment_failed":
        if subscription is None:
            return {"handled": False, "event": event_type, "reason": "Unknown subscription."}
        subscription.status = "past_due"
        invoice = None
        stripe_invoice_id = obj.get("id")
        if stripe_invoice_id:
            invoice = db.query(Invoice).filter_by(stripe_invoice_id=stripe_invoice_id).first()
        db.add(
            PaymentAttempt(
                organization_id=subscription.organization_id,
                invoice_id=invoice.id if invoice else None,
                subscription_id=subscription.id,
                status="failed",
                provider="stripe",
                provider_mode="stripe_test",
                provider_ref=obj.get("payment_intent") or obj.get("charge"),
                failure_code=(obj.get("last_payment_error") or {}).get("code"),
                failure_message=(obj.get("last_payment_error") or {}).get("message"),
                amount_minor=obj.get("amount_due") or 0,
                currency_code=(obj.get("currency") or "usd").upper(),
            )
        )
        db.commit()
        return {"handled": True, "event": event_type}
    if event_type == "customer.subscription.deleted":
        if subscription is not None:
            subscription.status = "canceled"
            subscription.canceled_at = utcnow()
            db.commit()
        return {"handled": True, "event": event_type}
    if event_type == "customer.subscription.updated":
        if subscription is not None:
            new_status = obj.get("status")
            if new_status in ("active", "trialing", "past_due", "canceled", "incomplete", "unpaid"):
                subscription.status = new_status
            db.commit()
        return {"handled": True, "event": event_type}
    return {"handled": False, "event": event_type, "reason": "Event type is not handled."}


def check_orders_overage(db: Session, org: Organization) -> dict | None:
    """Flag an orders overage without refusing synced data.

    Returns the usage entry when orders are over the plan limit, else
    None. The caller notifies the seller; sync data is never dropped.
    """
    usage = live_usage(db, org)
    entry = usage["metrics"]["orders_processed"]
    if entry["available"] and entry["over"]:
        return entry
    return None
