"""Subscription and billing endpoints (v1.2).

Plan prices are not set: plans are limits only, invoices total zero
minor units, and no charge is ever recorded. Billing runs in Stripe
test mode only, and with no key configured the stub provider records
the same references locally, clearly marked. A declined test payment
method returns 402 and leaves the subscription incomplete; the failed
attempt is stored and the seller is notified.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..billing.service import (
    cancel_subscription,
    change_plan,
    generate_invoice,
    get_plan_for_org,
    get_subscription,
    handle_provider_event,
    live_usage,
    pay_invoice,
    reactivate_subscription,
    subscribe,
)
from ..billing.stripe_client import BillingError, get_stripe_client
from ..config import settings
from ..database import get_db
from ..deps import get_current_user, get_organization, require_min_role
from ..models import Invoice, Organization, OrganizationMembership, PaymentAttempt, Plan, Subscription, User
from ..notifications import notify, notify_payment_failed
from ..schemas import (
    InvoicePayIn,
    SubscriptionCancelIn,
    SubscriptionChangeIn,
    SubscriptionCreateIn,
)

router = APIRouter(prefix="/api/v1/billing", tags=["billing"])


def _plan_out(plan: Plan) -> dict:
    return {
        "id": str(plan.id),
        "name": plan.name,
        "description": plan.description,
        "limits": plan.limits_json or {},
        # Prices are not set yet. These stay null until Aqib supplies
        # a price and a Stripe price id for the plan.
        "price_minor": None,
        "currency_code": None,
        "stripe_price_id": None,
    }


def _subscription_out(db: Session, org: Organization) -> dict:
    plan, subscription = get_plan_for_org(db, org)
    if subscription is None:
        return {
            "subscription": None,
            "plan": _plan_out(plan),
            "note": "No subscription exists yet. The organization is treated as the starter plan.",
        }
    pending_plan = db.get(Plan, subscription.pending_plan_id) if subscription.pending_plan_id else None
    return {
        "subscription": {
            "id": str(subscription.id),
            "plan": plan.name,
            "status": subscription.status,
            "provider_mode": subscription.provider_mode,
            "stripe_customer_id": subscription.stripe_customer_id,
            "stripe_subscription_id": subscription.stripe_subscription_id,
            "currency_code": subscription.currency_code,
            "current_period_start": subscription.current_period_start,
            "current_period_end": subscription.current_period_end,
            "cancel_at_period_end": subscription.cancel_at_period_end,
            "canceled_at": subscription.canceled_at,
            "pending_plan": pending_plan.name if pending_plan else None,
            "pending_plan_effective_at": subscription.pending_plan_effective_at,
            "created_at": subscription.created_at,
        },
        "plan": _plan_out(plan),
        "note": None,
    }


def _invoice_out(invoice: Invoice) -> dict:
    return {
        "id": str(invoice.id),
        "number": invoice.number,
        "subscription_id": str(invoice.subscription_id) if invoice.subscription_id else None,
        "status": invoice.status,
        "amount_due_minor": invoice.amount_due_minor,
        "amount_paid_minor": invoice.amount_paid_minor,
        "currency_code": invoice.currency_code,
        "period_start": invoice.period_start,
        "period_end": invoice.period_end,
        "stripe_invoice_id": invoice.stripe_invoice_id,
        "provider_mode": invoice.provider_mode,
        "lines": (invoice.lines_json or {}).get("lines", []),
        "due_at": invoice.due_at,
        "paid_at": invoice.paid_at,
        "created_at": invoice.created_at,
    }


def _payment_attempt_out(attempt: PaymentAttempt) -> dict:
    return {
        "id": str(attempt.id),
        "invoice_id": str(attempt.invoice_id) if attempt.invoice_id else None,
        "subscription_id": str(attempt.subscription_id) if attempt.subscription_id else None,
        "status": attempt.status,
        "provider": attempt.provider,
        "provider_ref": attempt.provider_ref,
        "failure_code": attempt.failure_code,
        "failure_message": attempt.failure_message,
        "amount_minor": attempt.amount_minor,
        "currency_code": attempt.currency_code,
        "payment_method": attempt.payment_method,
        "attempted_at": attempt.attempted_at,
    }


@router.get("/plans")
def list_plans(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    plans = db.query(Plan).order_by(Plan.name).all()
    return {"data": [_plan_out(plan) for plan in plans]}


@router.get("/subscription")
def get_current_subscription(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    return {"data": _subscription_out(db, org)}


@router.post("/subscriptions", status_code=201)
def create_subscription(
    payload: SubscriptionCreateIn,
    request: Request,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        subscription = subscribe(db, org, user, payload.plan_name, payload.payment_method)
    except BillingError as exc:
        notify_payment_failed(db, org, detail=str(exc))
        db.commit()
        raise HTTPException(status_code=402, detail=str(exc))
    notify(
        db,
        org,
        notification_type="subscription_changed",
        severity="info",
        title=f"Subscribed to the {payload.plan_name} plan",
        body="Your SellerPilot AI subscription is now active. No charge was made: plan prices are not set yet.",
        related_type="subscription",
        related_id=str(subscription.id),
    )
    db.commit()
    return {"data": _subscription_out(db, org)}


@router.post("/subscriptions/change-plan")
def change_subscription_plan(
    payload: SubscriptionChangeIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        subscription = change_plan(db, org, user, payload.plan_name)
    except BillingError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    body = (
        f"Your downgrade to the {payload.plan_name} plan is scheduled for the end of the current period."
        if subscription.pending_plan_id
        else f"Your plan is now {payload.plan_name}."
    )
    notify(
        db,
        org,
        notification_type="subscription_changed",
        severity="info",
        title="Subscription plan changed",
        body=body,
        related_type="subscription",
        related_id=str(subscription.id),
    )
    db.commit()
    return {"data": _subscription_out(db, org)}


@router.post("/subscriptions/cancel")
def cancel_current_subscription(
    payload: SubscriptionCancelIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        subscription = cancel_subscription(db, org, user, at_period_end=payload.at_period_end)
    except BillingError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    notify(
        db,
        org,
        notification_type="subscription_changed",
        severity="warning",
        title="Subscription cancelled",
        body=(
            "Your subscription will end at the end of the current period."
            if payload.at_period_end
            else "Your subscription has been cancelled immediately."
        ),
        related_type="subscription",
        related_id=str(subscription.id),
    )
    db.commit()
    return {"data": _subscription_out(db, org)}


@router.post("/subscriptions/reactivate")
def reactivate_current_subscription(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        subscription = reactivate_subscription(db, org, user)
    except BillingError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    notify(
        db,
        org,
        notification_type="subscription_changed",
        severity="info",
        title="Subscription reactivated",
        body="Your subscription cancellation was undone. The subscription stays active.",
        related_type="subscription",
        related_id=str(subscription.id),
    )
    db.commit()
    return {"data": _subscription_out(db, org)}


@router.get("/usage")
def get_usage(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    return {"data": live_usage(db, org)}


@router.get("/invoices")
def list_invoices(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    invoices = db.query(Invoice).filter_by(organization_id=org.id).order_by(Invoice.created_at.desc()).limit(100).all()
    return {"data": [_invoice_out(invoice) for invoice in invoices]}


@router.post("/invoices/generate", status_code=201)
def generate_current_invoice(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    subscription = get_subscription(db, org)
    invoice = generate_invoice(db, org, user, subscription)
    return {"data": _invoice_out(invoice)}


@router.get("/invoices/{invoice_id}")
def get_invoice(
    invoice_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    invoice = db.query(Invoice).filter_by(id=invoice_id, organization_id=org.id).first()
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    return {"data": _invoice_out(invoice)}


@router.post("/invoices/{invoice_id}/pay")
def pay_current_invoice(
    invoice_id: uuid.UUID,
    payload: InvoicePayIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    invoice = db.query(Invoice).filter_by(id=invoice_id, organization_id=org.id).first()
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    try:
        invoice, _attempt = pay_invoice(db, org, user, invoice, payload.payment_method)
    except BillingError as exc:
        notify_payment_failed(db, org, detail=str(exc), related_id=str(invoice.id))
        db.commit()
        raise HTTPException(status_code=402, detail=str(exc))
    return {"data": _invoice_out(invoice)}


@router.get("/payment-attempts")
def list_payment_attempts(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    attempts = (
        db.query(PaymentAttempt)
        .filter_by(organization_id=org.id)
        .order_by(PaymentAttempt.attempted_at.desc())
        .limit(100)
        .all()
    )
    return {"data": [_payment_attempt_out(attempt) for attempt in attempts]}


@router.post("/webhooks/stripe")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    """Stripe webhook receiver, test mode only.

    No authentication header is checked here because Stripe signs the
    payload: the signature is verified against the webhook secret for
    the real provider. The stub provider only runs outside production
    and requires a JSON event with a type.
    """
    client = get_stripe_client()
    if client.provider_mode == "stub" and settings.is_production:
        raise HTTPException(status_code=400, detail="Stub webhooks are not accepted in production.")
    payload = await request.body()
    try:
        event = client.verify_webhook(payload=payload, signature=request.headers.get("stripe-signature"))
    except BillingError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    result = handle_provider_event(db, event)
    if result.get("handled") and event.get("type") == "invoice.payment_failed":
        subscription = None
        obj = (event.get("data") or {}).get("object") or {}
        provider_sub_id = obj.get("subscription") or obj.get("id")
        if provider_sub_id:
            subscription = db.query(Subscription).filter_by(stripe_subscription_id=provider_sub_id).first()
        if subscription is not None:
            org = db.get(Organization, subscription.organization_id)
            if org is not None:
                notify_payment_failed(db, org, detail="Stripe reported a failed invoice payment.")
                db.commit()
    return {"data": result}
