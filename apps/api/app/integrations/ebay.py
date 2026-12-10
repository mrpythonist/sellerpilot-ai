"""eBay adapter (v0.5).

Uses the eBay Sell Inventory API, Browse API, and Fulfillment API,
with OAuth 2.0. Sandbox is used when EBAY_ENVIRONMENT is sandbox.
Order and inventory sync are implemented where supported: they need
the scopes the seller granted, and eBay does not expose every order
field to every application, so those operations are partial in the
capability registry.

Exact seven day sold data is not claimed anywhere: the APIs used do
not provide an exact seven day sold count as a field.
"""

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


class EbayAdapter(BaseAdapter):
    provider = "ebay"
    api_version = "sell-inventory-v1"

    def __init__(self, transport: Transport | None = None):
        super().__init__(transport or HttpxTransport())

    def _api_base(self) -> str:
        if settings.ebay_environment == "sandbox":
            return "https://api.sandbox.ebay.com"
        return "https://api.ebay.com"

    def _auth_base(self) -> str:
        if settings.ebay_environment == "sandbox":
            return "https://auth.sandbox.ebay.com"
        return "https://auth.ebay.com"

    def _call(self, method: str, url: str, access_token: str, **kwargs) -> TransportResponse:
        headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
        try:
            response = self.transport.request(method, url, headers=headers, **kwargs)
        except Exception as exc:
            raise ProviderError(f"eBay request failed: {exc}", error_code="transport_error") from exc
        if response.status_code >= 400:
            raise ProviderError(
                f"eBay returned HTTP {response.status_code}.",
                status_code=response.status_code,
                error_code="ebay_error",
            )
        return response

    def authorization_url(self, *, state: str, redirect_uri: str, shop: str | None = None) -> str:
        scopes = (
            "https://api.ebay.com/oauth/api_scope/sell.inventory "
            "https://api.ebay.com/oauth/api_scope/sell.fulfillment "
            "https://api.ebay.com/oauth/api_scope/sell.marketing.readonly"
        )
        query = urllib.parse.urlencode(
            {
                "client_id": settings.ebay_client_id,
                "response_type": "code",
                "redirect_uri": redirect_uri,
                "scope": scopes,
                "state": state,
            }
        )
        return f"{self._auth_base()}/oauth2/authorize?{query}"

    def exchange_code(self, *, code: str, redirect_uri: str, shop: str | None = None) -> TokenSet:
        import base64

        credentials = base64.b64encode(
            f"{settings.ebay_client_id}:{settings.ebay_client_secret}".encode("utf-8")
        ).decode("ascii")
        response = call_with_retry(
            lambda: self.transport.request(
                "POST",
                f"{self._api_base()}/identity/v1/oauth2/token",
                headers={
                    "Authorization": f"Basic {credentials}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                data={"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri},
            )
        )
        if response.status_code >= 400:
            raise ProviderError(
                f"eBay token exchange failed with HTTP {response.status_code}.", status_code=response.status_code
            )
        data = response.json()
        from datetime import datetime, timedelta, timezone

        expires_at = None
        if data.get("expires_in"):
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(data["expires_in"]))
        return TokenSet(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token"),
            expires_at=expires_at,
            scopes="",
        )

    def refresh_token(self, *, refresh_token: str) -> TokenSet:
        import base64
        from datetime import datetime, timedelta, timezone

        credentials = base64.b64encode(
            f"{settings.ebay_client_id}:{settings.ebay_client_secret}".encode("utf-8")
        ).decode("ascii")
        response = call_with_retry(
            lambda: self.transport.request(
                "POST",
                f"{self._api_base()}/identity/v1/oauth2/token",
                headers={
                    "Authorization": f"Basic {credentials}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                data={"grant_type": "refresh_token", "refresh_token": refresh_token},
            )
        )
        if response.status_code >= 400:
            raise ProviderError(
                f"eBay token refresh failed with HTTP {response.status_code}.",
                status_code=response.status_code,
                error_code="needs_reconnection",
            )
        data = response.json()
        expires_at = None
        if data.get("expires_in"):
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(data["expires_in"]))
        return TokenSet(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token") or refresh_token,
            expires_at=expires_at,
            scopes="",
        )

    def revoke_token(self, *, access_token: str, shop: str | None = None) -> bool:
        # eBay has no token revocation endpoint for user tokens in the
        # APIs used here. Local credential deletion on disconnect is
        # the guarantee; the seller can revoke access in eBay account
        # settings.
        return False

    def sync_products(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        # eBay has no single product catalog endpoint for a seller.
        # Products are derived from the seller's active listings.
        return self._listings_as_products(access_token)

    def _listings_as_products(self, access_token: str) -> SyncResult:
        response = call_with_retry(
            lambda: self._call("GET", f"{self._api_base()}/sell/inventory/v1/inventory_item?limit=100", access_token)
        )
        products = []
        for item in response.json().get("inventoryItems", []):
            product = item.get("product") or {}
            products.append(
                NormalizedProduct(
                    provider_product_id=item.get("sku") or "",
                    name=product.get("title", ""),
                    sku=item.get("sku"),
                    description=product.get("description"),
                    gtin=(product.get("gtin") or None),
                    price_minor=None,
                    currency_code="USD",
                )
            )
        return SyncResult(records=products, processed=len(products))

    def sync_listings(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        response = call_with_retry(
            lambda: self._call("GET", f"{self._api_base()}/sell/inventory/v1/inventory_item?limit=100", access_token)
        )
        listings = []
        for item in response.json().get("inventoryItems", []):
            product = item.get("product") or {}
            availability = (item.get("availability") or {}).get("shipToLocationAvailability", {})
            listings.append(
                NormalizedListing(
                    provider_listing_id=item.get("sku") or "",
                    provider_product_id=item.get("sku") or "",
                    title=product.get("title", ""),
                    price_minor=None,
                    currency_code="USD",
                    quantity=availability.get("quantity"),
                    status="active",
                )
            )
        return SyncResult(records=listings, processed=len(listings))

    def get_product(self, *, access_token: str, provider_product_id: str, shop: str | None = None):
        # Browse API item search by keyword, used for product
        # information retrieval. provider_product_id is the search
        # keyword here, because eBay has no direct product lookup by
        # seller SKU in the Browse API.
        query = urllib.parse.urlencode({"q": provider_product_id, "limit": "1"})
        response = call_with_retry(
            lambda: self._call("GET", f"{self._api_base()}/buy/browse/v1/item_summary/search?{query}", access_token)
        )
        summaries = response.json().get("itemSummaries", [])
        if not summaries:
            return None
        item = summaries[0]
        price = item.get("price") or {}
        price_minor, currency = money_to_minor(price.get("value"), price.get("currency") or "USD")
        return NormalizedProduct(
            provider_product_id=item.get("itemId", ""),
            name=item.get("title", ""),
            price_minor=price_minor,
            currency_code=currency,
            image_url=(item.get("image") or {}).get("imageUrl"),
        )

    def sync_inventory(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        response = call_with_retry(
            lambda: self._call("GET", f"{self._api_base()}/sell/inventory/v1/inventory_item?limit=100", access_token)
        )
        levels = []
        for item in response.json().get("inventoryItems", []):
            availability = (item.get("availability") or {}).get("shipToLocationAvailability", {})
            quantity = availability.get("quantity")
            if quantity is None:
                continue
            levels.append(
                NormalizedInventory(
                    provider_product_id=item.get("sku") or "",
                    quantity_on_hand=int(quantity),
                    quantity_available=int(quantity),
                )
            )
        return SyncResult(records=levels, processed=len(levels))

    def sync_orders(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        response = call_with_retry(
            lambda: self._call("GET", f"{self._api_base()}/sell/fulfillment/v1/order?limit=100", access_token)
        )
        orders = []
        for item in response.json().get("orders", []):
            pricing = item.get("pricingSummary") or {}
            total = pricing.get("total") or {}
            total_minor, currency = money_to_minor(total.get("value"), total.get("currency") or "USD")
            items = []
            for line in item.get("lineItems", []):
                line_price = line.get("lineItemCost") or {}
                price_minor, item_currency = money_to_minor(
                    line_price.get("value"), line_price.get("currency") or "USD"
                )
                items.append(
                    NormalizedOrderItem(
                        provider_product_id=line.get("legacyItemId"),
                        sku=line.get("sku"),
                        quantity=int(line.get("quantity") or 1),
                        price_minor=price_minor,
                        currency_code=item_currency,
                    )
                )
            buyer = item.get("buyer") or {}
            orders.append(
                NormalizedOrder(
                    provider_order_id=item.get("orderId", ""),
                    order_number=item.get("orderId"),
                    status=item.get("orderFulfillmentStatus") or "unknown",
                    total_minor=total_minor,
                    currency_code=currency,
                    buyer_name=buyer.get("username"),
                    ordered_at=parse_provider_datetime(item.get("creationDate")),
                    items=items,
                )
            )
        return SyncResult(records=orders, processed=len(orders))
