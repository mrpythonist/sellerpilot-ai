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
            "import_type IN ('supplier_catalog', 'supplier_prices', 'supplier_availability', 'products', 'inventory')",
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
