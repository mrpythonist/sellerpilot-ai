"""Shopify adapter (v0.5).

Uses the Shopify Admin API (REST) and OAuth. The shop domain is the
store's provider_store_id, for example example.myshopify.com. API
version is recorded in the adapter and in the capability registry; it
must be re-checked against Shopify's documentation at live
verification time, because Shopify versions change.

Webhook signatures are HMAC-SHA256 over the raw body, using the API
secret, compared in constant time.
"""

import base64
import hashlib
import hmac
import urllib.parse

from ..config import settings
from .base import (
    BaseAdapter,
    NormalizedInventory,
    NormalizedListing,
    NormalizedOrder,
    NormalizedOrderItem,
    NormalizedProduct,
    SyncResult,
    TokenSet,
    money_to_minor,
    parse_provider_datetime,
)
from .retry import ProviderError, call_with_retry
from .transport import HttpxTransport, Transport, TransportResponse

API_VERSION = "2024-10"

# Webhook topics subscribed on connect, so the store pushes changes
# instead of waiting for the next scheduled sync.
WEBHOOK_TOPICS = [
    "products/create",
    "products/update",
    "orders/create",
    "orders/updated",
    "inventory_levels/update",
]


class ShopifyAdapter(BaseAdapter):
    provider = "shopify"
    api_version = API_VERSION

    def __init__(self, transport: Transport | None = None):
        super().__init__(transport or HttpxTransport())

    def _base_url(self, shop: str | None) -> str:
        if not shop:
            raise ProviderError("Shopify shop domain is required.", error_code="missing_shop")
        return f"https://{shop}/admin/api/{API_VERSION}"

    def _call(self, method: str, url: str, access_token: str, **kwargs) -> TransportResponse:
        headers = {"X-Shopify-Access-Token": access_token, "Content-Type": "application/json"}
        try:
            response = self.transport.request(method, url, headers=headers, **kwargs)
        except Exception as exc:
            raise ProviderError(f"Shopify request failed: {exc}", error_code="transport_error") from exc
        if response.status_code >= 400:
            raise ProviderError(
                f"Shopify returned HTTP {response.status_code}.",
                status_code=response.status_code,
                error_code="shopify_error",
            )
        return response

    def authorization_url(self, *, state: str, redirect_uri: str, shop: str | None = None) -> str:
        if not shop:
            raise ProviderError("Shopify shop domain is required to start OAuth.", error_code="missing_shop")
        query = urllib.parse.urlencode(
            {
                "client_id": settings.shopify_api_key,
                "scope": settings.shopify_scopes,
                "redirect_uri": redirect_uri,
                "state": state,
            }
        )
        return f"https://{shop}/admin/oauth/authorize?{query}"

    def exchange_code(self, *, code: str, redirect_uri: str, shop: str | None = None) -> TokenSet:
        url = f"{self._base_url(shop)}/oauth/access_token"
        response = call_with_retry(
            lambda: self._call(
                "POST",
                url,
                "",
                json_body={
                    "client_id": settings.shopify_api_key,
                    "client_secret": settings.shopify_api_secret,
                    "code": code,
                },
            )
        )
        data = response.json()
        return TokenSet(
            access_token=data["access_token"],
            refresh_token=None,
            expires_at=None,
            scopes=data.get("scope", ""),
        )

    def refresh_token(self, *, refresh_token: str) -> TokenSet:
        # Shopify online access tokens expire; offline tokens, the kind
        # used for background sync, do not expire and have no refresh
        # token. A refresh is therefore a re-authorization, not a token
        # exchange, and the store is marked as needing reconnection.
        raise ProviderError(
            "Shopify offline access tokens do not refresh. Reconnect the store to get a new token.",
            error_code="needs_reconnection",
        )

    def subscribe_webhooks(self, *, access_token: str, webhook_url: str, shop: str | None = None) -> list[str]:
        """Create a webhook subscription per topic in WEBHOOK_TOPICS.

        A failed topic raises ProviderError, so the caller can log the
        failure without failing the connection itself.
        """
        subscribed: list[str] = []
        for topic in WEBHOOK_TOPICS:
            url = f"{self._base_url(shop)}/webhooks.json"
            response = call_with_retry(
                lambda: self._call(
                    "POST",
                    url,
                    access_token,
                    json_body={
                        "webhook": {
                            "topic": topic,
                            "address": webhook_url,
                            "format": "json",
                        }
                    },
                )
            )
            data = response.json()
            if "webhook" in data:
                subscribed.append(topic)
        return subscribed

    def revoke_token(self, *, access_token: str, shop: str | None = None) -> bool:
        # Shopify has no REST endpoint that revokes an offline access
        # token on demand; a token stops working when the app is
        # uninstalled from the store. SellerPilot AI therefore deletes
        # its stored copy on disconnect, which is the guarantee, and
        # reports the provider revoke as not done by this call.
        return False

    def sync_products(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        response = call_with_retry(
            lambda: self._call("GET", f"{self._base_url(shop)}/products.json?limit=250", access_token)
        )
        products = []
        for item in response.json().get("products", []):
            variant = (item.get("variants") or [{}])[0]
            price_minor, currency = money_to_minor(variant.get("price"), "USD")
            products.append(
                NormalizedProduct(
                    provider_product_id=str(item["id"]),
                    name=item.get("title", ""),
                    sku=variant.get("sku"),
                    description=item.get("body_html"),
                    gtin=variant.get("barcode") or None,
                    price_minor=price_minor,
                    currency_code=currency,
                    image_url=(item.get("image") or {}).get("src"),
                )
            )
        return SyncResult(records=products, processed=len(products))

    def sync_listings(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        # On Shopify a product is the listing. Listings are derived
        # from the same product records, with status from the product.
        response = call_with_retry(
            lambda: self._call("GET", f"{self._base_url(shop)}/products.json?limit=250", access_token)
        )
        listings = []
        for item in response.json().get("products", []):
            variant = (item.get("variants") or [{}])[0]
            price_minor, currency = money_to_minor(variant.get("price"), "USD")
            status = "active" if item.get("status") == "active" else "inactive"
            listings.append(
                NormalizedListing(
                    provider_listing_id=str(item["id"]),
                    provider_product_id=str(item["id"]),
                    title=item.get("title", ""),
                    price_minor=price_minor,
                    currency_code=currency,
                    quantity=variant.get("inventory_quantity"),
                    status=status,
                )
            )
        return SyncResult(records=listings, processed=len(listings))

    def sync_inventory(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        response = call_with_retry(
            lambda: self._call("GET", f"{self._base_url(shop)}/products.json?limit=250", access_token)
        )
        levels = []
        for item in response.json().get("products", []):
            for variant in item.get("variants", []):
                quantity = variant.get("inventory_quantity")
                if quantity is None:
                    continue
                levels.append(
                    NormalizedInventory(
                        provider_product_id=str(item["id"]),
                        quantity_on_hand=int(quantity),
                        quantity_available=int(quantity),
                    )
                )
        return SyncResult(records=levels, processed=len(levels))

    def sync_orders(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        response = call_with_retry(
            lambda: self._call("GET", f"{self._base_url(shop)}/orders.json?limit=250&status=any", access_token)
        )
        orders = []
        for item in response.json().get("orders", []):
            total_minor, currency = money_to_minor(item.get("total_price"), item.get("currency") or "USD")
            items = []
            for line in item.get("line_items", []):
                price_minor, item_currency = money_to_minor(line.get("price"), item.get("currency") or "USD")
                items.append(
                    NormalizedOrderItem(
                        provider_product_id=str(line.get("product_id")) if line.get("product_id") else None,
                        sku=line.get("sku"),
                        quantity=int(line.get("quantity") or 1),
                        price_minor=price_minor,
                        currency_code=item_currency,
                    )
                )
            orders.append(
                NormalizedOrder(
                    provider_order_id=str(item["id"]),
                    order_number=str(item.get("order_number")) if item.get("order_number") is not None else None,
                    status=item.get("financial_status") or "unknown",
                    total_minor=total_minor,
                    currency_code=currency,
                    ordered_at=parse_provider_datetime(item.get("created_at")),
                    items=items,
                )
            )
        return SyncResult(records=orders, processed=len(orders))


def verify_shopify_webhook_signature(raw_body: bytes, signature: str | None) -> bool:
    """Verify a Shopify webhook HMAC-SHA256 signature."""
    if not signature or not settings.shopify_api_secret:
        return False
    digest = hmac.new(settings.shopify_api_secret.encode("utf-8"), raw_body, hashlib.sha256).digest()
    expected = base64.b64encode(digest).decode("ascii")
    return hmac.compare_digest(expected, signature)
