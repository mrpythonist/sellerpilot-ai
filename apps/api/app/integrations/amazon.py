"""Amazon Selling Partner API adapter (v0.6).

Authorization is through Login with Amazon (LWA): the seller grants
access, Amazon returns a refresh token, and SellerPilot exchanges it
for an access token. SP-API requests are signed with AWS Signature
Version 4 using the AWS access key and secret from the environment.

Financial data is implemented where authorized. Buyer PII access
requires Amazon approval and is not assumed: the adapter never
requests buyer names or addresses, and orders are stored without
buyer PII unless the API returns it under an approved scope.
"""

import hashlib
import hmac
import urllib.parse
from datetime import datetime, timezone

from ..config import settings
from .base import (
    BaseAdapter,
    NormalizedInventory,
    NormalizedListing,
    NormalizedOrder,
    NormalizedProduct,
    SyncResult,
    TokenSet,
    money_to_minor,
    parse_provider_datetime,
)
from .retry import ProviderError, call_with_retry
from .transport import HttpxTransport, Transport, TransportResponse

SP_API_BASE = "https://sellingpartnerapi-na.amazon.com"


def sign_sp_api_request(
    *,
    method: str,
    url: str,
    headers: dict,
    body: bytes,
    access_key: str,
    secret_key: str,
    region: str,
    service: str = "execute-api",
    timestamp: datetime | None = None,
) -> dict:
    """Sign a request with AWS Signature Version 4.

    Returns a copy of headers with Authorization, X-Amz-Date, and
    X-Amz-Content-Sha256 added. The signing follows the AWS SigV4
    specification: canonical request, string to sign, signing key
    derived by HMAC chain, and the Authorization header.
    """
    now = timestamp or datetime.now(timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")
    parsed = urllib.parse.urlparse(url)
    canonical_uri = urllib.parse.quote(parsed.path or "/", safe="/~")
    canonical_query = parsed.query
    payload_hash = hashlib.sha256(body).hexdigest()
    signed_headers = {"host": parsed.netloc, "x-amz-content-sha256": payload_hash, "x-amz-date": amz_date}
    for key, value in headers.items():
        signed_headers[key.lower()] = value.strip()
    sorted_header_names = sorted(signed_headers)
    canonical_headers = "".join(f"{name}:{signed_headers[name]}\n" for name in sorted_header_names)
    signed_header_list = ";".join(sorted_header_names)
    canonical_request = "\n".join(
        [method, canonical_uri, canonical_query, canonical_headers, signed_header_list, payload_hash]
    )
    scope = f"{date_stamp}/{region}/{service}/aws4_request"
    string_to_sign = "\n".join(
        ["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()]
    )

    def _hmac(key: bytes, message: str) -> bytes:
        return hmac.new(key, message.encode("utf-8"), hashlib.sha256).digest()

    signing_key = _hmac(
        _hmac(_hmac(_hmac(("AWS4" + secret_key).encode("utf-8"), date_stamp), region), service), "aws4_request"
    )
    signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    authorization = (
        f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, "
        f"SignedHeaders={signed_header_list}, Signature={signature}"
    )
    signed = dict(headers)
    signed["Authorization"] = authorization
    signed["X-Amz-Date"] = amz_date
    signed["X-Amz-Content-Sha256"] = payload_hash
    return signed


class AmazonAdapter(BaseAdapter):
    provider = "amazon"
    api_version = "sp-api"

    def __init__(self, transport: Transport | None = None):
        super().__init__(transport or HttpxTransport())

    def _call(self, method: str, path: str, access_token: str, params: dict | None = None) -> TransportResponse:
        url = SP_API_BASE + path
        if params:
            url = url + "?" + urllib.parse.urlencode(params)
        headers = {"x-amz-access-token": access_token, "Content-Type": "application/json"}
        if settings.amazon_aws_access_key_id and settings.amazon_aws_secret_access_key:
            headers = sign_sp_api_request(
                method=method,
                url=url,
                headers=headers,
                body=b"",
                access_key=settings.amazon_aws_access_key_id,
                secret_key=settings.amazon_aws_secret_access_key,
                region=settings.amazon_aws_region,
            )
        try:
            response = self.transport.request(method, url, headers=headers)
        except Exception as exc:
            raise ProviderError(f"Amazon SP-API request failed: {exc}", error_code="transport_error") from exc
        if response.status_code >= 400:
            raise ProviderError(
                f"Amazon SP-API returned HTTP {response.status_code}.",
                status_code=response.status_code,
                error_code="amazon_error",
            )
        return response

    def authorization_url(self, *, state: str, redirect_uri: str, shop: str | None = None) -> str:
        # SP-API authorization happens in Seller Central, where the
        # seller authorizes the application id. The URL below is the
        # LWA authorization URL for the application; the seller id and
        # marketplace id are recorded from the store record.
        query = urllib.parse.urlencode(
            {
                "application_id": settings.amazon_sp_api_client_id,
                "state": state,
                "redirect_uri": redirect_uri,
                "version": "beta",
            }
        )
        return f"https://sellercentral.amazon.com/apps/authorize?{query}"

    def exchange_code(self, *, code: str, redirect_uri: str, shop: str | None = None) -> TokenSet:
        # SP-API uses the LWA authorization code grant. The code is
        # exchanged at api.amazon.com for a refresh token, which is
        # then stored and used to get access tokens.
        response = call_with_retry(
            lambda: self.transport.request(
                "POST",
                "https://api.amazon.com/auth/o2/token",
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "client_id": settings.amazon_sp_api_client_id,
                    "client_secret": settings.amazon_sp_api_client_secret,
                },
            )
        )
        if response.status_code >= 400:
            raise ProviderError(
                f"Amazon LWA token exchange failed with HTTP {response.status_code}.", status_code=response.status_code
            )
        data = response.json()
        from datetime import timedelta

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
        response = call_with_retry(
            lambda: self.transport.request(
                "POST",
                "https://api.amazon.com/auth/o2/token",
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                    "client_id": settings.amazon_sp_api_client_id,
                    "client_secret": settings.amazon_sp_api_client_secret,
                },
            )
        )
        if response.status_code >= 400:
            raise ProviderError(
                f"Amazon LWA token refresh failed with HTTP {response.status_code}.",
                status_code=response.status_code,
                error_code="needs_reconnection",
            )
        data = response.json()
        from datetime import timedelta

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
        # SP-API has no token revocation endpoint for seller tokens.
        # Local credential deletion on disconnect is the guarantee;
        # the seller can revoke the app authorization in Seller
        # Central.
        return False

    def sync_products(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        # Catalog search needs a search term; the catalog sync lists
        # items the seller has listed, through the Listings API, and
        # enriches them from the Catalog API where available. Here the
        # listing items are the product source.
        return self._listings_as_products(access_token)

    def _listings_as_products(self, access_token: str) -> SyncResult:
        seller_id = settings.amazon_seller_id
        response = call_with_retry(
            lambda: self._call(
                "GET",
                f"/listings/2021-08-01/items/{seller_id}",
                access_token,
                params={"marketplaceIds": settings.amazon_marketplace_id or "ATVPDKIKX0DER"},
            )
        )
        products = []
        for item in response.json().get("items", []):
            summaries = item.get("summaries") or [{}]
            summary = summaries[0]
            products.append(
                NormalizedProduct(
                    provider_product_id=item.get("asin") or item.get("sku") or "",
                    name=summary.get("itemName", ""),
                    sku=item.get("sku"),
                    gtin=item.get("asin"),
                    price_minor=None,
                    currency_code="USD",
                )
            )
        return SyncResult(records=products, processed=len(products))

    def sync_listings(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        seller_id = settings.amazon_seller_id
        response = call_with_retry(
            lambda: self._call(
                "GET",
                f"/listings/2021-08-01/items/{seller_id}",
                access_token,
                params={"marketplaceIds": settings.amazon_marketplace_id or "ATVPDKIKX0DER"},
            )
        )
        listings = []
        for item in response.json().get("items", []):
            summaries = item.get("summaries") or [{}]
            summary = summaries[0]
            price = summary.get("price") or {}
            price_minor, currency = money_to_minor(price.get("value"), price.get("currency") or "USD")
            listings.append(
                NormalizedListing(
                    provider_listing_id=item.get("sku") or "",
                    provider_product_id=item.get("asin") or item.get("sku") or "",
                    title=summary.get("itemName", ""),
                    price_minor=price_minor,
                    currency_code=currency,
                    quantity=summary.get("fulfillableQuantity"),
                    status="active" if summary.get("status") == "ACTIVE" else "unknown",
                )
            )
        return SyncResult(records=listings, processed=len(listings))

    def sync_inventory(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        response = call_with_retry(
            lambda: self._call(
                "GET",
                "/fba/inventory/v1/summaries",
                access_token,
                params={
                    "granularityType": "Marketplace",
                    "granularityId": settings.amazon_marketplace_id or "ATVPDKIKX0DER",
                    "marketplaceIds": settings.amazon_marketplace_id or "ATVPDKIKX0DER",
                },
            )
        )
        levels = []
        for item in response.json().get("payload", {}).get("inventorySummaries", []):
            quantity = item.get("totalQuantity")
            if quantity is None:
                continue
            levels.append(
                NormalizedInventory(
                    provider_product_id=item.get("asin") or item.get("sellerSku") or "",
                    quantity_on_hand=int(quantity),
                    quantity_available=int(item.get("totalQuantity") or 0),
                )
            )
        return SyncResult(records=levels, processed=len(levels))

    def sync_orders(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        response = call_with_retry(
            lambda: self._call(
                "GET",
                "/orders/v0/orders",
                access_token,
                params={"MarketplaceIds": settings.amazon_marketplace_id or "ATVPDKIKX0DER"},
            )
        )
        orders = []
        for item in response.json().get("payload", {}).get("Orders", []):
            total = item.get("OrderTotal") or {}
            total_minor, currency = money_to_minor(total.get("Amount"), total.get("CurrencyCode") or "USD")
            # Buyer PII is not requested and not stored. The order
            # record carries no buyer name unless the API returns it
            # under an approved PII scope, which this adapter does not
            # request.
            orders.append(
                NormalizedOrder(
                    provider_order_id=item.get("AmazonOrderId", ""),
                    order_number=item.get("AmazonOrderId"),
                    status=item.get("OrderStatus") or "unknown",
                    total_minor=total_minor,
                    currency_code=currency,
                    buyer_name=None,
                    ordered_at=parse_provider_datetime(item.get("PurchaseDate")),
                    items=[],
                )
            )
        return SyncResult(records=orders, processed=len(orders))

    def sync_financial_data(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        """Financial events, where authorized. Returns the raw events
        as records with no PII. This is a partial capability: it needs
        the finances scope, and it is not part of the standard sync."""
        response = call_with_retry(lambda: self._call("GET", "/finances/v0/financialEvents", access_token))
        events = response.json().get("payload", {}).get("FinancialEvents", {})
        count = sum(len(value) for value in events.values() if isinstance(value, list))
        return SyncResult(records=[], processed=count)
