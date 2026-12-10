"""Marketplace webhook endpoints (v0.4, v0.5).

No Bearer token is required here: the signature is the
authentication. An unverified webhook is rejected with 401 and its
payload is not stored. A verified webhook is stored raw, deduplicated
by event id, and processed in a background task. The endpoint returns
200 after storing, not after full processing.

Amazon SP-API has no HTTP webhook endpoint, so POST
/api/v1/webhooks/amazon returns 404. eBay endpoint validation is a
GET with a challenge_code, answered with the challenge response.
"""

import hashlib

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..integrations.webhooks import (
    find_store_for_webhook,
    parse_webhook_payload,
    store_webhook,
    verify_webhook_signature,
    webhook_triggers_sync,
)
from ..tasks import process_webhook

router = APIRouter(prefix="/api/v1/webhooks", tags=["webhooks"])


@router.get("/ebay")
def ebay_endpoint_validation(challenge_code: str | None = Query(default=None)):
    """eBay marketplace notification endpoint validation.

    eBay sends a GET with challenge_code and expects a JSON response
    with challengeResponse, the SHA-256 of challenge_code plus the
    verification token.
    """
    if not challenge_code:
        raise HTTPException(status_code=400, detail="challenge_code is required.")
    if not settings.ebay_webhook_verification_token:
        raise HTTPException(status_code=409, detail="eBay webhook verification token is not configured.")
    digest = hashlib.sha256((challenge_code + settings.ebay_webhook_verification_token).encode("utf-8")).hexdigest()
    return {"challengeResponse": digest}


@router.post("/{provider}")
async def receive_webhook(provider: str, request: Request, db: Session = Depends(get_db)):
    if provider not in ("shopify", "ebay", "amazon"):
        raise HTTPException(status_code=404, detail="Provider is not valid.")
    if provider == "amazon":
        raise HTTPException(
            status_code=404,
            detail="Amazon SP-API does not deliver notifications over HTTP webhooks. Use EventBridge or SQS.",
        )
    raw_body = await request.body()
    if provider == "shopify":
        signature = request.headers.get("X-Shopify-Hmac-Sha256")
        event_type = request.headers.get("X-Shopify-Topic", "unknown")
        event_id = request.headers.get("X-Shopify-Webhook-Id") or ""
        shop_header = request.headers.get("X-Shopify-Shop-Domain")
    else:
        signature = request.headers.get("X-Ebay-Signature")
        payload_preview = parse_webhook_payload(raw_body)
        event_type = str(payload_preview.get("metadata", {}).get("topic") or "unknown")
        event_id = str(
            payload_preview.get("notification", {}).get("notificationId") or payload_preview.get("notificationId") or ""
        )
        shop_header = None
    if not verify_webhook_signature(provider, raw_body, signature):
        raise HTTPException(status_code=401, detail="Webhook signature verification failed.")
    if not event_id:
        raise HTTPException(status_code=400, detail="Webhook event id is missing.")
    payload = parse_webhook_payload(raw_body)
    store = find_store_for_webhook(db, provider, payload, shop_header)
    record, is_duplicate = store_webhook(
        db,
        provider=provider,
        event_id=event_id,
        event_type=event_type,
        raw_body=raw_body,
        signature_verified=True,
        organization_id=store.organization_id if store else None,
        store_id=store.id if store else None,
    )
    if is_duplicate:
        return {"data": {"received": True, "duplicate": True}}
    try:
        process_webhook.delay(str(record.id))
    except Exception:
        # The webhook is stored. Processing can be retried from the
        # stored record; the enqueue failure is logged, not hidden.
        from ..logging_config import get_logger

        get_logger(__name__).error("webhook processing enqueue failed", extra={"webhook_id": str(record.id)})
    return {"data": {"received": True, "duplicate": False, "triggers_sync": webhook_triggers_sync(event_type)}}
