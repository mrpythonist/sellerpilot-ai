"""OAuth connection framework (v0.4).

The authorization URL is built here and the seller completes the flow
on the marketplace site. SellerPilot AI never asks for marketplace
passwords. State is a signed payload, not a database row: it binds the
provider, organization, and store, carries a nonce, and expires after
15 minutes. A state that fails signature, expiry, or provider checks
is rejected.
"""

import base64
import hashlib
import hmac
import json
import secrets
import time

from ..config import settings

STATE_TTL_SECONDS = 15 * 60

PROVIDERS = ("shopify", "ebay", "amazon", "supplier_csv")


def _sign(payload: bytes) -> str:
    return hmac.new(settings.secret_key.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def create_oauth_state(*, provider: str, organization_id: str, store_id: str) -> str:
    payload = {
        "provider": provider,
        "organization_id": organization_id,
        "store_id": store_id,
        "nonce": secrets.token_urlsafe(16),
        "exp": int(time.time()) + STATE_TTL_SECONDS,
    }
    raw = json.dumps(payload, sort_keys=True).encode("utf-8")
    token = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"{token}.{_sign(raw)}"


def verify_oauth_state(state: str, *, provider: str) -> dict | None:
    """Return the state payload when it is valid for this provider, else None."""
    try:
        token, signature = state.rsplit(".", 1)
        raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
        if not hmac.compare_digest(signature, _sign(raw)):
            return None
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        return None
    if payload.get("provider") != provider:
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    if not payload.get("organization_id") or not payload.get("store_id"):
        return None
    return payload


def provider_configured(provider: str) -> bool:
    """Whether the OAuth app credentials for a provider are configured."""
    if provider == "shopify":
        return bool(settings.shopify_api_key and settings.shopify_api_secret)
    if provider == "ebay":
        return bool(settings.ebay_client_id and settings.ebay_client_secret)
    if provider == "amazon":
        return bool(settings.amazon_sp_api_client_id and settings.amazon_sp_api_client_secret)
    return False
