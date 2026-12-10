"""Database models for v0.2 and v0.3.

Money is stored in integer minor units with a currency code, settled in
v0.2. Every business table carries organization_id and every business
query must include it. Tables planned for later versions (products,
listings, orders, agents, billing and the rest) are defined in
DATABASE.md and are added by later migrations, not here.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from .database import GUID, Base, new_uuid, utcnow

JsonType = JSON().with_variant(JSONB(), "postgresql")


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    memberships: Mapped[list["OrganizationMembership"]] = relationship(
        back_populates="user", foreign_keys="OrganizationMembership.user_id"
    )


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(200), unique=True, nullable=False, index=True)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("users.id"), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    memberships: Mapped[list["OrganizationMembership"]] = relationship(back_populates="organization")
    stores: Mapped[list["Store"]] = relationship(back_populates="organization")


ROLE_VALUES = ("owner", "admin", "manager", "operator", "viewer")


class OrganizationMembership(Base):
    __tablename__ = "organization_memberships"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_membership_org_user"),
        CheckConstraint("role IN ('owner', 'admin', 'manager', 'operator', 'viewer')", name="ck_membership_role"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("users.id"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    invited_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("users.id"), nullable=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    user: Mapped[User] = relationship(back_populates="memberships", foreign_keys=[user_id])
    organization: Mapped[Organization] = relationship(back_populates="memberships")


class EmailVerificationToken(Base):
    __tablename__ = "email_verification_tokens"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("users.id"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("users.id"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("users.id"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


STORE_PROVIDERS = ("shopify", "ebay", "amazon", "supplier_csv")
STORE_STATUSES = ("connected", "syncing", "error", "needs_reconnection", "disconnected")


class Store(Base):
    """Store ownership model for v0.3.

    This is a store record owned by one organization. OAuth connection,
    token storage and synchronisation are v0.4 and v0.5 work; a store
    created here has status disconnected until it is connected through
    the integration flow in a later version.
    """

    __tablename__ = "stores"
    __table_args__ = (
        UniqueConstraint("organization_id", "provider", "provider_store_id", name="uq_store_org_provider_id"),
        CheckConstraint("provider IN ('shopify', 'ebay', 'amazon', 'supplier_csv')", name="ck_store_provider"),
        CheckConstraint(
            "status IN ('connected', 'syncing', 'error', 'needs_reconnection', 'disconnected')",
            name="ck_store_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    provider_store_id: Mapped[str] = mapped_column(String(200), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="disconnected", nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    organization: Mapped[Organization] = relationship(back_populates="stores")


class Plan(Base):
    """Subscription plans, defined by configurable limits only.

    No prices are set in Phase 1. Prices and Stripe price ids are v1.2
    work. Limits are stored as JSON and can be changed without a code
    release; no plan limit is hardcoded in application code.
    """

    __tablename__ = "plans"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    limits_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class StoreCredential(Base):
    """Encrypted OAuth tokens for one store (v0.4).

    Tokens are stored encrypted with AES-256-GCM and are never returned
    in API responses and never logged. One row per store.
    """

    __tablename__ = "store_credentials"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    store_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("stores.id"), nullable=False, unique=True, index=True)
    access_token_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    refresh_token_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scopes: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class IntegrationCapability(Base):
    """One row of the capability registry (v0.4).

    A capability is marked supported only when verified by a test that
    needs no external account, or by a live test account. Stub tests
    alone do not earn supported; live marketplace operations stay
    unverified until a real test account confirms them.
    """

    __tablename__ = "integration_capabilities"
    __table_args__ = (
        UniqueConstraint("provider", "operation", name="uq_capability_provider_operation"),
        CheckConstraint(
            "support_status IN ('supported', 'partial', 'not_supported', 'unverified')",
            name="ck_capability_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    provider: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    provider_version: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    operation: Mapped[str] = mapped_column(String(100), nullable=False)
    support_status: Mapped[str] = mapped_column(String(20), nullable=False, default="unverified")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class SyncRun(Base):
    """One synchronisation run for one store (v0.4)."""

    __tablename__ = "sync_runs"
    __table_args__ = (
        CheckConstraint(
            "sync_type IN ('products', 'listings', 'inventory', 'orders', 'full')", name="ck_sync_run_type"
        ),
        CheckConstraint("status IN ('queued', 'running', 'completed', 'partial', 'failed')", name="ck_sync_run_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    store_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("stores.id"), nullable=False, index=True)
    sync_type: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    records_processed: Mapped[int] = mapped_column(nullable=False, default=0)
    records_created: Mapped[int] = mapped_column(nullable=False, default=0)
    records_updated: Mapped[int] = mapped_column(nullable=False, default=0)
    records_failed: Mapped[int] = mapped_column(nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(200), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class IntegrationLog(Base):
    """One provider call, for health and debugging (v0.4).

    No tokens and no full customer data are stored here.
    """

    __tablename__ = "integration_logs"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    store_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("stores.id"), nullable=True, index=True)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    operation: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    response_code: Mapped[int | None] = mapped_column(nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class WebhookReceived(Base):
    """Raw webhook storage before normalisation (v0.4).

    Duplicate deliveries are deduplicated by event id per provider.
    """

    __tablename__ = "webhooks_received"
    __table_args__ = (UniqueConstraint("provider", "event_id", name="uq_webhook_provider_event"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("organizations.id"), nullable=True, index=True
    )
    store_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("stores.id"), nullable=True, index=True)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    event_id: Mapped[str] = mapped_column(String(300), nullable=False)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    payload_raw: Mapped[str] = mapped_column(Text, nullable=False)
    signature_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class IdempotencyKey(Base):
    """Stored idempotency key for one request (v0.4).

    A retry with the same key and the same request returns the stored
    result instead of repeating the action. A retry with the same key
    and a different request is a conflict. Keys expire after 24 hours.
    """

    __tablename__ = "idempotency_keys"
    __table_args__ = (UniqueConstraint("organization_id", "key", name="uq_idempotency_org_key"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    key: Mapped[str] = mapped_column(String(200), nullable=False)
    endpoint: Mapped[str] = mapped_column(String(200), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    status_code: Mapped[int] = mapped_column(nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Product(Base):
    """Unified product model across marketplaces and suppliers (v0.5)."""

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("organization_id", "sku", name="uq_product_org_sku"),
        Index("ix_products_org_gtin", "organization_id", "gtin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    sku: Mapped[str | None] = mapped_column(String(200), nullable=True)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    brand: Mapped[str | None] = mapped_column(String(200), nullable=True)
    gtin: Mapped[str | None] = mapped_column(String(50), nullable=True)
    upc: Mapped[str | None] = mapped_column(String(50), nullable=True)
    ean: Mapped[str | None] = mapped_column(String(50), nullable=True)
    category: Mapped[str | None] = mapped_column(String(200), nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ProductMarketplaceMapping(Base):
    __tablename__ = "product_marketplace_mappings"
    __table_args__ = (UniqueConstraint("store_id", "provider_product_id", name="uq_mapping_store_provider_product"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    store_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("stores.id"), nullable=False, index=True)
    provider_product_id: Mapped[str] = mapped_column(String(300), nullable=False)
    provider_listing_id: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Listing(Base):
    __tablename__ = "listings"
    __table_args__ = (
        UniqueConstraint("store_id", "provider_listing_id", name="uq_listing_store_provider"),
        CheckConstraint("status IN ('active', 'inactive', 'sold_out', 'ended', 'unknown')", name="ck_listing_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    store_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("stores.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("products.id"), nullable=True, index=True)
    provider_listing_id: Mapped[str] = mapped_column(String(300), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    price_minor: Mapped[int | None] = mapped_column(nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    quantity: Mapped[int | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="unknown")
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class InventoryLevel(Base):
    __tablename__ = "inventory_levels"
    __table_args__ = (
        UniqueConstraint("store_id", "product_id", "variant_id", name="uq_inventory_store_product_variant"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    store_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("stores.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    variant_id: Mapped[uuid.UUID | None] = mapped_column(GUID, nullable=True)
    quantity_on_hand: Mapped[int] = mapped_column(nullable=False, default=0)
    quantity_reserved: Mapped[int] = mapped_column(nullable=False, default=0)
    quantity_available: Mapped[int] = mapped_column(nullable=False, default=0)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"
    __table_args__ = (
        CheckConstraint(
            "reason IN ('sync', 'sale', 'return', 'adjustment', 'purchase', 'correction')",
            name="ck_inventory_movement_reason",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    store_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("stores.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    variant_id: Mapped[uuid.UUID | None] = mapped_column(GUID, nullable=True)
    quantity_change: Mapped[int] = mapped_column(nullable=False)
    reason: Mapped[str] = mapped_column(String(30), nullable=False)
    reference_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (UniqueConstraint("store_id", "provider_order_id", name="uq_order_store_provider"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    store_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("stores.id"), nullable=False, index=True)
    provider_order_id: Mapped[str] = mapped_column(String(300), nullable=False)
    order_number: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="unknown")
    total_minor: Mapped[int | None] = mapped_column(nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    buyer_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    ordered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fulfilled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    tracking_number: Mapped[str | None] = mapped_column(String(200), nullable=True)
    carrier: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    order_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("orders.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("products.id"), nullable=True)
    listing_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("listings.id"), nullable=True)
    sku: Mapped[str | None] = mapped_column(String(200), nullable=True)
    quantity: Mapped[int] = mapped_column(nullable=False, default=1)
    price_minor: Mapped[int | None] = mapped_column(nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (CheckConstraint("status IN ('active', 'inactive', 'unverified')", name="ck_supplier_status"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    website: Mapped[str | None] = mapped_column(String(500), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="unverified")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SupplierProduct(Base):
    __tablename__ = "supplier_products"
    __table_args__ = (UniqueConstraint("supplier_id", "supplier_product_id", name="uq_supplier_product"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    supplier_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("suppliers.id"), nullable=False, index=True)
    supplier_product_id: Mapped[str] = mapped_column(String(300), nullable=False)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    sku: Mapped[str | None] = mapped_column(String(200), nullable=True)
    gtin: Mapped[str | None] = mapped_column(String(50), nullable=True)
    price_minor: Mapped[int | None] = mapped_column(nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    stock_quantity: Mapped[int | None] = mapped_column(nullable=True)
    shipping_estimate_days: Mapped[int | None] = mapped_column(nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class SupplierPrice(Base):
    """Price history. Every price change is a new row; old rows are not overwritten."""

    __tablename__ = "supplier_prices"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    supplier_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("suppliers.id"), nullable=False, index=True)
    supplier_product_id: Mapped[str] = mapped_column(String(300), nullable=False)
    price_minor: Mapped[int] = mapped_column(nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SupplierAvailability(Base):
    __tablename__ = "supplier_availability"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    supplier_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("suppliers.id"), nullable=False, index=True)
    supplier_product_id: Mapped[str] = mapped_column(String(300), nullable=False)
    in_stock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    quantity: Mapped[int | None] = mapped_column(nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProductSupplierMapping(Base):
    __tablename__ = "product_supplier_mappings"
    __table_args__ = (
        CheckConstraint(
            "match_type IN ('gtin', 'sku', 'title', 'image', 'text', 'manual')", name="ck_mapping_match_type"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    supplier_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("suppliers.id"), nullable=False, index=True)
    supplier_product_id: Mapped[str] = mapped_column(String(300), nullable=False)
    match_type: Mapped[str] = mapped_column(String(20), nullable=False)
    match_confidence: Mapped[float] = mapped_column(nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class CsvImport(Base):
    __tablename__ = "csv_imports"
    __table_args__ = (
        CheckConstraint(
            "import_type IN ('supplier_catalog', 'supplier_prices', 'supplier_availability', "
            "'products', 'inventory', 'reviews')",
            name="ck_csv_import_type",
        ),
        CheckConstraint("status IN ('completed', 'partial', 'failed')", name="ck_csv_import_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("users.id"), nullable=True)
    import_type: Mapped[str] = mapped_column(String(50), nullable=False)
    file_name: Mapped[str] = mapped_column(String(300), nullable=False)
    rows_total: Mapped[int] = mapped_column(nullable=False, default=0)
    rows_succeeded: Mapped[int] = mapped_column(nullable=False, default=0)
    rows_failed: Mapped[int] = mapped_column(nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="completed")
    error_summary_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProductVariant(Base):
    """One variant of a product (v0.7): size, colour, and the rest."""

    __tablename__ = "product_variants"
    __table_args__ = (
        UniqueConstraint("product_id", "sku", name="uq_variant_product_sku"),
        CheckConstraint("status IN ('active', 'inactive')", name="ck_variant_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    sku: Mapped[str | None] = mapped_column(String(200), nullable=True)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    gtin: Mapped[str | None] = mapped_column(String(50), nullable=True)
    upc: Mapped[str | None] = mapped_column(String(50), nullable=True)
    ean: Mapped[str | None] = mapped_column(String(50), nullable=True)
    attributes_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    price_minor: Mapped[int | None] = mapped_column(nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    image_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class ProductImage(Base):
    """One stored product image (v0.7).

    Only URLs from permitted sources are stored. The average hash is
    computed from uploaded image bytes with Pillow; an image that
    cannot be decoded has no hash and is recorded as unhashable.
    """

    __tablename__ = "product_images"
    __table_args__ = (Index("ix_product_images_product", "product_id", "position"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    variant_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("product_variants.id"), nullable=True)
    url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    file_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    average_hash: Mapped[str | None] = mapped_column(String(16), nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="url")
    position: Mapped[int] = mapped_column(nullable=False, default=0)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProductHistory(Base):
    """Append-only product change history (v0.7).

    One row per changed field, with the old and new values, the
    source (sync, csv, api), and a reference. Old rows are never
    updated.
    """

    __tablename__ = "product_history"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    field_name: Mapped[str] = mapped_column(String(100), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="api")
    reference_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class ProductReview(Base):
    """A product review imported by the seller (v0.7).

    Reviews come from CSV imports only in this version. No review
    data is fetched from a marketplace, and no rating is invented.
    """

    __tablename__ = "product_reviews"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="ck_review_rating"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(100), nullable=False, default="csv")
    rating: Mapped[int] = mapped_column(nullable=False)
    title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewer: Mapped[str | None] = mapped_column(String(200), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ResearchRun(Base):
    """One product research run (v0.7)."""

    __tablename__ = "research_runs"
    __table_args__ = (
        CheckConstraint("status IN ('queued', 'running', 'completed', 'failed')", name="ck_research_run_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    trigger: Mapped[str] = mapped_column(String(30), nullable=False, default="manual")
    scope_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    results_count: Mapped[int] = mapped_column(nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProductResearchResult(Base):
    """One stored research result (v0.7).

    Dimension scores are 0 to 100 or null when the input was
    unavailable. Missing inputs are listed in missing_data_json,
    not hidden. The total score is the weighted mean over available
    dimensions only.
    """

    __tablename__ = "product_research_results"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    research_run_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("research_runs.id"), nullable=True, index=True
    )
    demand_score: Mapped[float | None] = mapped_column(nullable=True)
    sales_velocity: Mapped[float | None] = mapped_column(nullable=True)
    trend_momentum: Mapped[float | None] = mapped_column(nullable=True)
    competition_score: Mapped[float | None] = mapped_column(nullable=True)
    supplier_match_score: Mapped[float | None] = mapped_column(nullable=True)
    profitability_score: Mapped[float | None] = mapped_column(nullable=True)
    risk_score: Mapped[float | None] = mapped_column(nullable=True)
    confidence_score: Mapped[float] = mapped_column(nullable=False, default=0.0)
    total_score: Mapped[float | None] = mapped_column(nullable=True)
    data_sources_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    missing_data_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    dimension_scores_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    evidence_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class ProductRanking(Base):
    """One ranked product from a research run (v0.7)."""

    __tablename__ = "product_rankings"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    research_run_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("research_runs.id"), nullable=True, index=True
    )
    research_result_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("product_research_results.id"), nullable=True
    )
    rank: Mapped[int] = mapped_column(nullable=False)
    total_score: Mapped[float | None] = mapped_column(nullable=True)
    dimension_scores_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    confidence_score: Mapped[float] = mapped_column(nullable=False, default=0.0)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProductWatchlist(Base):
    __tablename__ = "product_watchlists"
    __table_args__ = (UniqueConstraint("organization_id", "product_id", name="uq_watchlist_org_product"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class FeeRule(Base):
    """A configurable marketplace or payment fee rule (v0.8).

    No fee rate is seeded: the seller configures rates, or supplies
    explicit fees per calculation. A rule is a percentage (basis
    points) plus a flat minor-unit amount.
    """

    __tablename__ = "fee_rules"
    __table_args__ = (
        CheckConstraint("fee_type IN ('marketplace', 'payment')", name="ck_fee_rule_type"),
        CheckConstraint("percent_bps BETWEEN 0 AND 10000", name="ck_fee_rule_bps"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    fee_type: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    percent_bps: Mapped[int] = mapped_column(nullable=False, default=0)
    flat_minor: Mapped[int] = mapped_column(nullable=False, default=0)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    category: Mapped[str | None] = mapped_column(String(200), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class TaxConfig(Base):
    """Organization tax configuration (v0.8). One row per organization."""

    __tablename__ = "tax_configs"
    __table_args__ = (
        UniqueConstraint("organization_id", name="uq_tax_config_org"),
        CheckConstraint("rate_bps BETWEEN 0 AND 10000", name="ck_tax_rate_bps"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    rate_bps: Mapped[int] = mapped_column(nullable=False, default=0)
    applies_to: Mapped[str] = mapped_column(String(30), nullable=False, default="selling_price")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class CurrencyRate(Base):
    """A stored exchange rate, entered by the seller (v0.8).

    No live FX feed exists in this version. A conversion with no
    stored rate is unavailable, never guessed.
    """

    __tablename__ = "currency_rates"
    __table_args__ = (UniqueConstraint("organization_id", "from_currency", "to_currency", name="uq_currency_rate"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    from_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    to_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    rate: Mapped[str] = mapped_column(String(50), nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False, default="manual")
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProfitCalculation(Base):
    """Append-only deterministic profit audit trail (v0.8).

    Inputs, assumptions, and formula version are stored with every
    result, so any figure can be recalculated and checked.
    calculated_by is system, user, or agent, never a language model.
    """

    __tablename__ = "profit_calculations"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    store_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("stores.id"), nullable=True)
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("suppliers.id"), nullable=True)
    selling_price_minor: Mapped[int] = mapped_column(nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    inputs_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    assumptions_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    formula_version: Mapped[str] = mapped_column(String(20), nullable=False, default="1")
    gross_profit_minor: Mapped[int] = mapped_column(nullable=False)
    net_contribution_minor: Mapped[int] = mapped_column(nullable=False)
    total_cost_minor: Mapped[int] = mapped_column(nullable=False)
    margin_bps: Mapped[int | None] = mapped_column(nullable=True)
    roi_bps: Mapped[int | None] = mapped_column(nullable=True)
    break_even_price_minor: Mapped[int | None] = mapped_column(nullable=True)
    minimum_selling_price_minor: Mapped[int | None] = mapped_column(nullable=True)
    calculated_by: Mapped[str] = mapped_column(String(20), nullable=False, default="user")
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class ProfitScenario(Base):
    """A pricing simulation stored with the same formulas (v0.8)."""

    __tablename__ = "profit_scenarios"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    profit_calculation_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("profit_calculations.id"), nullable=True
    )
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    inputs_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    result_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class InventoryAlert(Base):
    """An inventory alert: stockout, overstock, or discrepancy (v0.9)."""

    __tablename__ = "inventory_alerts"
    __table_args__ = (
        CheckConstraint("alert_type IN ('stockout', 'overstock', 'discrepancy')", name="ck_inventory_alert_type"),
        CheckConstraint("status IN ('open', 'acknowledged', 'resolved')", name="ck_inventory_alert_status"),
        CheckConstraint("severity IN ('info', 'warning', 'critical')", name="ck_inventory_alert_severity"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    store_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("stores.id"), nullable=True)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    variant_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("product_variants.id"), nullable=True)
    alert_type: Mapped[str] = mapped_column(String(30), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="warning")
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    quantity_on_hand: Mapped[int | None] = mapped_column(nullable=True)
    days_of_inventory: Mapped[float | None] = mapped_column(nullable=True)
    threshold_value: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ReorderRecommendation(Base):
    """A reorder recommendation from recorded velocity (v0.9).

    A recommendation exists only when velocity is known. The
    formula and its inputs are stored with the row.
    """

    __tablename__ = "reorder_recommendations"
    __table_args__ = (CheckConstraint("status IN ('open', 'ordered', 'dismissed')", name="ck_reorder_status"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    store_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("stores.id"), nullable=True)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("suppliers.id"), nullable=True)
    recommended_quantity: Mapped[int] = mapped_column(nullable=False)
    velocity_per_day: Mapped[float | None] = mapped_column(nullable=True)
    days_of_inventory: Mapped[float | None] = mapped_column(nullable=True)
    lead_time_days: Mapped[int] = mapped_column(nullable=False, default=7)
    safety_days: Mapped[int] = mapped_column(nullable=False, default=7)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SupplierAlert(Base):
    """A supplier alert: price, availability, shipping, or discontinued candidate (v0.9)."""

    __tablename__ = "supplier_alerts"
    __table_args__ = (
        CheckConstraint(
            "alert_type IN ('price_increase', 'price_decrease', 'stock_out', "
            "'stock_restored', 'shipping_change', 'discontinued_candidate')",
            name="ck_supplier_alert_type",
        ),
        CheckConstraint("status IN ('open', 'acknowledged', 'resolved')", name="ck_supplier_alert_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    supplier_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("suppliers.id"), nullable=False, index=True)
    supplier_product_id: Mapped[str] = mapped_column(String(300), nullable=False)
    alert_type: Mapped[str] = mapped_column(String(30), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SupplierReliabilityScore(Base):
    """A stored supplier reliability score with its components (v0.9).

    A supplier with too little recorded history gets no score, not
    a guessed score.
    """

    __tablename__ = "supplier_reliability_scores"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    supplier_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("suppliers.id"), nullable=False, index=True)
    score: Mapped[float | None] = mapped_column(nullable=True)
    components_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    reason: Mapped[str | None] = mapped_column(String(100), nullable=True)
    records_count: Mapped[int] = mapped_column(nullable=False, default=0)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("organizations.id"), nullable=True, index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("users.id"), nullable=True)
    agent_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    result: Mapped[str] = mapped_column(String(20), nullable=False)
    details_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    __table_args__ = (Index("ix_audit_logs_org_created", "organization_id", "created_at"),)
