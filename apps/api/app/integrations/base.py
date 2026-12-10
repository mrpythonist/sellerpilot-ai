"""The marketplace adapter interface (v0.4).

Every marketplace and supplier integration implements this interface.
An adapter that does not support an operation returns a clear not
supported result. It does not fake the operation. Money is always
integer minor units with a currency code. Dates are UTC ISO 8601.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from .retry import ProviderError
from .transport import Transport


class NotSupportedError(ProviderError):
    """The provider does not support this operation."""

    def __init__(self, operation: str, provider: str):
        super().__init__(f"{provider} does not support {operation}.", status_code=None, error_code="not_supported")
        self.operation = operation
        self.provider = provider


def money_to_minor(amount: str | float | int | Decimal | None, currency_code: str = "USD") -> tuple[int | None, str]:
    """Convert a provider price in major units to integer minor units.

    Returns (minor units, currency code). A missing amount returns
    (None, currency). A value that cannot be parsed returns (None,
    currency) instead of raising, and the caller records the failure.
    """
    if amount is None or amount == "":
        return None, currency_code
    try:
        value = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return None, currency_code
    return int(value * 100), currency_code


def parse_provider_datetime(value: str | None) -> datetime | None:
    """Parse an ISO 8601 provider timestamp, or return None."""
    if not value:
        return None
    try:
        text = str(value).replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            from datetime import timezone

            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except ValueError:
        return None


@dataclass
class NormalizedProduct:
    provider_product_id: str
    name: str
    sku: str | None = None
    description: str | None = None
    brand: str | None = None
    gtin: str | None = None
    price_minor: int | None = None
    currency_code: str = "USD"
    category: str | None = None
    image_url: str | None = None


@dataclass
class NormalizedListing:
    provider_listing_id: str
    provider_product_id: str | None
    title: str
    price_minor: int | None = None
    currency_code: str = "USD"
    quantity: int | None = None
    status: str = "unknown"


@dataclass
class NormalizedInventory:
    provider_product_id: str
    quantity_on_hand: int = 0
    quantity_available: int | None = None


@dataclass
class NormalizedOrderItem:
    provider_product_id: str | None
    sku: str | None
    quantity: int = 1
    price_minor: int | None = None
    currency_code: str = "USD"


@dataclass
class NormalizedOrder:
    provider_order_id: str
    order_number: str | None = None
    status: str = "unknown"
    total_minor: int | None = None
    currency_code: str = "USD"
    buyer_name: str | None = None
    ordered_at: datetime | None = None
    items: list[NormalizedOrderItem] = field(default_factory=list)


@dataclass
class SyncResult:
    records: list
    processed: int = 0
    created: int = 0
    updated: int = 0
    failed: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class TokenSet:
    access_token: str
    refresh_token: str | None = None
    expires_at: datetime | None = None
    scopes: str = ""


class BaseAdapter(ABC):
    """Common interface for every provider adapter."""

    provider: str = ""
    api_version: str = ""

    def __init__(self, transport: Transport | None = None):
        self.transport = transport

    @abstractmethod
    def authorization_url(self, *, state: str, redirect_uri: str, shop: str | None = None) -> str:
        """Return the provider authorization URL for the OAuth flow."""

    @abstractmethod
    def exchange_code(self, *, code: str, redirect_uri: str, shop: str | None = None) -> TokenSet:
        """Exchange an authorization code for tokens."""

    @abstractmethod
    def refresh_token(self, *, refresh_token: str) -> TokenSet:
        """Refresh an expired access token."""

    @abstractmethod
    def revoke_token(self, *, access_token: str, shop: str | None = None) -> bool:
        """Revoke a token at the provider, where the provider supports it."""

    @abstractmethod
    def sync_products(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        """Synchronise products. Raises NotSupportedError where unsupported."""

    @abstractmethod
    def sync_listings(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        """Synchronise listings."""

    @abstractmethod
    def sync_inventory(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        """Synchronise inventory levels."""

    @abstractmethod
    def sync_orders(self, *, access_token: str, shop: str | None = None) -> SyncResult:
        """Synchronise orders."""

    def get_product(self, *, access_token: str, provider_product_id: str, shop: str | None = None):
        raise NotSupportedError("get_product", self.provider)

    def subscribe_webhooks(self, *, access_token: str, webhook_url: str, shop: str | None = None) -> list[str]:
        """Create webhook subscriptions at the provider.

        Returns the list of subscribed topics. Raises NotSupportedError
        where the provider has no subscription API used by this version.
        """
        raise NotSupportedError("subscribe_webhooks", self.provider)

    def publish_listing_draft(self, *, access_token: str, draft_payload: dict, shop: str | None = None) -> dict:
        """Publish a listing draft. No adapter supports this yet.

        Publishing is a controlled action: it only happens after human
        approval, through the agent engine. Adapters raise
        NotSupportedError until a live test account verifies the
        operation for that provider.
        """
        raise NotSupportedError("publish_listing", self.provider)

    def send_message(self, *, access_token: str, message_payload: dict, shop: str | None = None) -> dict:
        """Send a customer message. No adapter supports this yet.

        Sending is a controlled action: it only happens after human
        approval, through the agent engine. Adapters raise
        NotSupportedError until a live test account verifies the
        operation for that provider.
        """
        raise NotSupportedError("send_message", self.provider)

    def health(self) -> dict:
        return {"provider": self.provider, "api_version": self.api_version, "live_verified": False}

    def capabilities(self) -> list[str]:
        return [
            "oauth",
            "sync_products",
            "sync_listings",
            "sync_inventory",
            "sync_orders",
            "token_refresh",
            "disconnect",
        ]
