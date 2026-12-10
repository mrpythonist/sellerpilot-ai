"""Webhook infrastructure (v0.4, v0.5).

Every webhook is verified by signature before processing, stored raw,
then normalised. Duplicate deliveries are deduplicated by event id.
An unverified webhook is rejected with 401 and logged, and its
payload is not stored. The endpoint returns 200 after storing the
webhook, not after full processing; processing runs in a background
task.

Provider notes:
- Shopify: HMAC-SHA256 over the raw body with the API secret, in the
  X-Shopify-Hmac-Sha256 header. Event id from X-Shopify-Webhook-Id.
- eBay: notifications carry a notificationId. Signature verification
  uses the verification token when one is configured; without it a
  notification is stored as unverified and not processed.
- Amazon SP-API: no HTTP webhook exists. Notifications arrive through
  EventBridge or SQS, which is not built in Phase 2, so the Amazon
  webhook endpoint returns 404.
"""

import hashlib
import hmac
import json

from sqlalchemy.orm import Session

from ..config import settings
from ..models import Store, WebhookReceived
from .shopify import verify_shopify_webhook_signature


def verify_ebay_webhook_signature(raw_body: bytes, signature: str | None) -> bool:
    """Verify an eBay notification using the verification token.

    eBay signs notifications with the verification token the seller
    configures for the endpoint. Without a configured token there is
    nothing to verify against, so verification fails.
    """
    token = settings.ebay_webhook_verification_token
    if not token or not signature:
        return False
    digest = hmac.new(token.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(digest, signature)


def verify_webhook_signature(provider: str, raw_body: bytes, signature: str | None) -> bool:
    if provider == "shopify":
        return verify_shopify_webhook_signature(raw_body, signature)
    if provider == "ebay":
        return verify_ebay_webhook_signature(raw_body, signature)
    return False


def store_webhook(
    db: Session,
    *,
    provider: str,
    event_id: str,
    event_type: str,
    raw_body: bytes,
    signature_verified: bool,
    organization_id=None,
    store_id=None,
) -> tuple[WebhookReceived | None, bool]:
    """Store a webhook, deduplicated by (provider, event_id).

    Returns (record, is_duplicate). A duplicate returns the existing
    record and True, and is not stored twice.
    """
    existing = db.query(WebhookReceived).filter_by(provider=provider, event_id=event_id).first()
    if existing is not None:
        return existing, True
    record = WebhookReceived(
        organization_id=organization_id,
        store_id=store_id,
        provider=provider,
        event_id=event_id,
        event_type=event_type,
        payload_raw=raw_body.decode("utf-8", errors="replace"),
        signature_verified=signature_verified,
    )
    db.add(record)
    db.commit()
    return record, False


def find_store_for_webhook(db: Session, provider: str, payload: dict, shop_header: str | None):
    """Find the store a webhook belongs to, or None.

    Shopify sends the shop domain in the X-Shopify-Shop-Domain
    header, which matches the store's provider_store_id. eBay
    notifications carry the seller's marketplace account id, which
    matches provider_store_id when the seller connected with it.
    """
    identifier = shop_header
    if not identifier and provider == "ebay":
        identifier = (payload.get("metadata") or {}).get("topic")
    if not identifier:
        return None
    return db.query(Store).filter_by(provider=provider, provider_store_id=identifier, deleted_at=None).first()


def parse_webhook_payload(raw_body: bytes) -> dict:
    try:
        data = json.loads(raw_body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def webhook_triggers_sync(event_type: str) -> bool:
    """Whether a webhook event type should trigger a store sync."""
    return event_type in (
        "products/update",
        "products/create",
        "orders/create",
        "orders/updated",
        "inventory_levels/update",
        "MARKETPLACE_ACCOUNT_DELETION",
    )
