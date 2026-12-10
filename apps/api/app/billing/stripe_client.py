"""Stripe client for v1.2, test mode only.

There are two providers behind one interface:

- ``StripeSdkClient`` talks to the real Stripe API through the
  stripe-python SDK, test mode only. It is used only when a test
  secret key (sk_test_...) is configured. A live key (sk_live_...) is
  refused outright, and creating a subscription without a configured
  Stripe price id raises, because plan prices are not set yet.
- ``StubStripeClient`` is used when no key is configured. It records
  the same provider references locally, clearly marked as stub ids
  (stub_cus_..., stub_sub_..., stub_in_..., stub_pi_...), and it
  simulates the documented Stripe test card behaviour: the test
  payment method pm_card_chargeDeclined fails with card_declined,
  other pm_card_* test methods succeed. No money ever moves.

No live Stripe call has been made from this codebase: no test key
exists, so live test-mode verification is BLOCKED until Aqib supplies
one. See docs/decisions/0010-stripe-test-mode-billing.md.
"""

import uuid
from datetime import datetime, timedelta, timezone

from ..config import settings
from ..logging_config import get_logger

logger = get_logger(__name__)

DECLINED_TEST_METHODS = {
    "pm_card_chargeDeclined": ("card_declined", "The card was declined."),
    "pm_card_chargeDeclinedInsufficientFunds": (
        "card_declined",
        "The card has insufficient funds.",
    ),
    "pm_card_chargeDeclinedExpiredCard": ("card_declined", "The card has expired."),
}


class BillingError(Exception):
    pass


def _stub_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


class StubStripeClient:
    """Clearly marked stub provider. No network, no money moves."""

    provider_mode = "stub"
    provider = "stripe_stub"

    def create_customer(self, *, email: str, name: str, organization_id: str) -> dict:
        customer_id = _stub_id("stub_cus")
        logger.info("stub stripe customer created", extra={"customer_id": customer_id})
        return {"id": customer_id, "email": email, "name": name, "mode": "stub"}

    def create_subscription(self, *, customer_id: str, plan_name: str, payment_method: str | None = None) -> dict:
        if payment_method in DECLINED_TEST_METHODS:
            code, message = DECLINED_TEST_METHODS[payment_method]
            raise BillingError(f"Payment failed: {code}: {message}")
        start = _now()
        end = start + timedelta(days=30)
        return {
            "id": _stub_id("stub_sub"),
            "customer_id": customer_id,
            "plan_name": plan_name,
            "status": "active",
            "current_period_start": start,
            "current_period_end": end,
            "mode": "stub",
        }

    def cancel_subscription(self, *, subscription_id: str, at_period_end: bool) -> dict:
        return {"id": subscription_id, "status": "canceled", "cancel_at_period_end": at_period_end}

    def reactivate_subscription(self, *, subscription_id: str) -> dict:
        return {"id": subscription_id, "status": "active", "cancel_at_period_end": False}

    def create_invoice(
        self,
        *,
        customer_id: str,
        subscription_id: str | None,
        lines: list,
        amount_due_minor: int,
        currency_code: str,
    ) -> dict:
        return {
            "id": _stub_id("stub_in"),
            "customer_id": customer_id,
            "subscription_id": subscription_id,
            "status": "paid" if amount_due_minor == 0 else "open",
            "amount_due_minor": amount_due_minor,
            "currency_code": currency_code,
            "lines": lines,
            "mode": "stub",
        }

    def attempt_payment(
        self,
        *,
        customer_id: str,
        amount_minor: int,
        currency_code: str,
        payment_method: str | None,
    ) -> dict:
        if payment_method in DECLINED_TEST_METHODS:
            code, message = DECLINED_TEST_METHODS[payment_method]
            return {
                "status": "failed",
                "provider_ref": _stub_id("stub_pi"),
                "failure_code": code,
                "failure_message": message,
                "mode": "stub",
            }
        return {
            "status": "succeeded",
            "provider_ref": _stub_id("stub_pi"),
            "failure_code": None,
            "failure_message": None,
            "mode": "stub",
        }

    def verify_webhook(self, *, payload: bytes, signature: str | None) -> dict:
        """Stub webhooks carry no signature: the payload must be a JSON
        object with an event type, and the endpoint only runs in
        non-production with the stub provider. Never used in production.
        """
        import json

        try:
            event = json.loads(payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise BillingError("Stub webhook payload is not valid JSON.") from exc
        if not isinstance(event, dict) or "type" not in event:
            raise BillingError("Stub webhook payload has no event type.")
        return event


class StripeSdkClient:
    """Real Stripe SDK client, test mode only."""

    provider_mode = "stripe_test"
    provider = "stripe"

    def __init__(self, api_key: str):
        import stripe

        self._client = stripe.StripeClient(api_key)

    def create_customer(self, *, email: str, name: str, organization_id: str) -> dict:
        customer = self._client.v1.customers.create(
            email=email, name=name, metadata={"organization_id": organization_id}
        )
        return {"id": customer.id, "email": email, "name": name, "mode": "stripe_test"}

    def create_subscription(self, *, customer_id: str, plan_name: str, payment_method: str | None = None) -> dict:
        # No Stripe price id is configured for any plan yet: prices are
        # not set, so a real subscription cannot be created. This raises
        # instead of inventing a price.
        raise BillingError(
            f"No Stripe price id is configured for plan '{plan_name}'. "
            "Plan prices are not set yet; add the price id before creating a real subscription."
        )

    def cancel_subscription(self, *, subscription_id: str, at_period_end: bool) -> dict:
        if at_period_end:
            subscription = self._client.v1.subscriptions.update(subscription_id, cancel_at_period_end=True)
        else:
            subscription = self._client.v1.subscriptions.cancel(subscription_id)
        return {
            "id": subscription.id,
            "status": subscription.status,
            "cancel_at_period_end": bool(getattr(subscription, "cancel_at_period_end", False)),
        }

    def reactivate_subscription(self, *, subscription_id: str) -> dict:
        subscription = self._client.v1.subscriptions.update(subscription_id, cancel_at_period_end=False)
        return {
            "id": subscription.id,
            "status": subscription.status,
            "cancel_at_period_end": False,
        }

    def create_invoice(
        self,
        *,
        customer_id: str,
        subscription_id: str | None,
        lines: list,
        amount_due_minor: int,
        currency_code: str,
    ) -> dict:
        invoice = self._client.v1.invoices.create(
            customer=customer_id,
            subscription=subscription_id,
            auto_advance=False,
            metadata={"lines": str(lines)},
        )
        return {
            "id": invoice.id,
            "customer_id": customer_id,
            "subscription_id": subscription_id,
            "status": invoice.status,
            "amount_due_minor": amount_due_minor,
            "currency_code": currency_code,
            "lines": lines,
            "mode": "stripe_test",
        }

    def attempt_payment(
        self,
        *,
        customer_id: str,
        amount_minor: int,
        currency_code: str,
        payment_method: str | None,
    ) -> dict:
        import stripe

        try:
            intent = self._client.v1.payment_intents.create(
                amount=amount_minor,
                currency=currency_code.lower(),
                customer=customer_id,
                payment_method=payment_method,
                confirm=True,
                off_session=True,
            )
        except stripe.CardError as exc:
            return {
                "status": "failed",
                "provider_ref": None,
                "failure_code": exc.code,
                "failure_message": str(exc.user_message or exc),
                "mode": "stripe_test",
            }
        return {
            "status": "succeeded" if intent.status == "succeeded" else "failed",
            "provider_ref": intent.id,
            "failure_code": None if intent.status == "succeeded" else intent.status,
            "failure_message": None,
            "mode": "stripe_test",
        }

    def verify_webhook(self, *, payload: bytes, signature: str | None) -> dict:
        import stripe

        if not settings.stripe_webhook_secret:
            raise BillingError("No Stripe webhook secret is configured.")
        if not signature:
            raise BillingError("Stripe webhook signature is missing.")
        event = stripe.Webhook.construct_event(payload, signature, settings.stripe_webhook_secret)
        return {"type": event["type"], "data": event["data"]}


def get_stripe_client():
    """Return the billing client for the configured credentials.

    Live keys are refused. A test key returns the real SDK client.
    No key returns the clearly marked stub client.
    """
    if settings.stripe_mode != "test":
        raise BillingError("Stripe mode must be 'test'. Live billing is not enabled.")
    key = (settings.stripe_secret_key or "").strip()
    if not key or key in ("change-me",):
        return StubStripeClient()
    if key.startswith("sk_live"):
        raise BillingError("Live Stripe keys are not accepted. Test mode only.")
    if not key.startswith("sk_test"):
        raise BillingError("Stripe secret key is not a test key. Test mode only.")
    return StripeSdkClient(key)
