"""Supplier adapter framework (v0.6).

Suppliers reach SellerPilot AI through permitted routes only:

- CSV uploads, which are the supported route in v0.6 and are handled
  by the CSV import framework in app.integrations.csv_import.
- A supplier API, only where that supplier provides a supported
  official API. No supplier API is configured in v0.6, so the generic
  API adapter below is the framework, not a live integration: it
  raises NotSupportedError until a supplier is configured with a base
  URL and credentials, and the registry records supplier_api as
  not_supported.

Supplier matching is deterministic: GTIN first, then SKU, then a
normalized title match. A match without an exact GTIN or SKU is
recorded with a lower confidence and its reason, never as a certainty.
"""

import re

from .base import BaseAdapter, NotSupportedError, SyncResult, TokenSet
from .transport import Transport


def normalize_title(title: str | None) -> str:
    """Lowercase, strip punctuation and collapse spaces, for matching."""
    if not title:
        return ""
    text = title.lower()
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def match_supplier_product(
    *,
    product_gtin: str | None,
    product_sku: str | None,
    product_name: str | None,
    supplier_gtin: str | None,
    supplier_sku: str | None,
    supplier_name: str | None,
) -> tuple[str, float] | None:
    """Return (match_type, confidence) for a supplier product, or None.

    GTIN match is 1.0, SKU match is 0.9, exact normalized title match
    is 0.7. Anything weaker is not a match.
    """
    if product_gtin and supplier_gtin and product_gtin.strip() == supplier_gtin.strip():
        return ("gtin", 1.0)
    if product_sku and supplier_sku and product_sku.strip().lower() == supplier_sku.strip().lower():
        return ("sku", 0.9)
    if product_name and supplier_name and normalize_title(product_name) == normalize_title(supplier_name):
        return ("title", 0.7)
    return None


class SupplierApiAdapter(BaseAdapter):
    """Framework for a supplier with a supported official API.

    Configure a supplier with a base URL and an API key (stored
    encrypted, like other credentials) before use. With no base URL
    configured, every operation raises NotSupportedError.
    """

    provider = "supplier_api"
    api_version = ""

    def __init__(self, transport: Transport | None = None, base_url: str | None = None, api_key: str | None = None):
        super().__init__(transport)
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key

    def _require_configured(self) -> None:
        if not self.base_url or not self.api_key or self.transport is None:
            raise NotSupportedError("supplier_api", self.provider)

    def authorization_url(self, *, state: str, redirect_uri: str, shop: str | None = None) -> str:
        raise NotSupportedError("oauth", self.provider)

    def exchange_code(self, *, code: str, redirect_uri: str, shop: str | None = None) -> TokenSet:
        raise NotSupportedError("oauth", self.provider)

    def refresh_token(self, *, refresh_token: str) -> TokenSet:
        raise NotSupportedError("token_refresh", self.provider)

    def revoke_token(self, *, access_token: str, shop: str | None = None) -> bool:
        return False

    def sync_products(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        self._require_configured()
        raise NotSupportedError("sync_products", self.provider)

    def sync_listings(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        raise NotSupportedError("sync_listings", self.provider)

    def sync_inventory(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        self._require_configured()
        raise NotSupportedError("sync_inventory", self.provider)

    def sync_orders(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        raise NotSupportedError("sync_orders", self.provider)
