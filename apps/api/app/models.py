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
    custom_role_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("custom_roles.id"), nullable=True)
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


# --- Phase 4: agents, decisions, approvals, permissions (v1.0) ---
#
# agent_id stores the registered agent name (for example
# "product_research"), not the agents.id UUID. The registry is
# defined in code in app/agents/registry.py and seeded by migration
# 0004; the name is the stable identifier across code, config, runs,
# and permissions, so a run never needs a registry row to exist
# first. See docs/decisions/0008-agent-orchestration.md.

AGENT_NAMES = (
    "product_research",
    "competitor_intelligence",
    "listing_optimization",
    "inventory_intelligence",
    "profit_intelligence",
    "supplier_intelligence",
    "customer_support",
    "order_operations",
)

PERMISSION_LEVELS = ("observe", "recommend", "draft", "approve", "execute")


class Agent(Base):
    """One registered agent (v1.0). Registry row, not per tenant."""

    __tablename__ = "agents"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(20), nullable=False, default="1.0.0")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    default_permission: Mapped[str] = mapped_column(String(20), nullable=False, default="observe")
    config_schema_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class AgentConfig(Base):
    """Per-organization configuration for one agent (v1.0)."""

    __tablename__ = "agent_configs"
    __table_args__ = (UniqueConstraint("organization_id", "agent_id", name="uq_agent_config_org_agent"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    agent_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    permission_level: Mapped[str] = mapped_column(String(20), nullable=False, default="observe")
    schedule: Mapped[str | None] = mapped_column(String(100), nullable=True)
    model: Mapped[str] = mapped_column(String(100), nullable=False, default="stub")
    token_budget: Mapped[int] = mapped_column(nullable=False, default=10000)
    timeout_seconds: Mapped[int] = mapped_column(nullable=False, default=300)
    retry_limit: Mapped[int] = mapped_column(nullable=False, default=2)
    settings_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class AgentRun(Base):
    """One agent execution (v1.0). Persistent and traceable."""

    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'waiting_approval', 'completed', 'failed', 'cancelled', 'timed_out')",
            name="ck_agent_run_status",
        ),
        CheckConstraint(
            "trigger IN ('schedule', 'webhook', 'event', 'manual', 'agent_handoff')",
            name="ck_agent_run_trigger",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    agent_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    trigger: Mapped[str] = mapped_column(String(30), nullable=False, default="manual")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    correlation_id: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    input_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    output_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    tokens_used: Mapped[int] = mapped_column(nullable=False, default=0)
    duration_ms: Mapped[int | None] = mapped_column(nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AgentRunStep(Base):
    """One LangGraph node trace for an agent run (v1.0)."""

    __tablename__ = "agent_run_steps"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    agent_run_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("agent_runs.id"), nullable=False, index=True)
    step_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="completed")
    input_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    output_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    duration_ms: Mapped[int | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AgentToolCall(Base):
    """One tool call made during an agent run (v1.0)."""

    __tablename__ = "agent_tool_calls"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    agent_run_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("agent_runs.id"), nullable=False, index=True)
    step_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("agent_run_steps.id"), nullable=True)
    tool_name: Mapped[str] = mapped_column(String(100), nullable=False)
    input_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    output_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    duration_ms: Mapped[int | None] = mapped_column(nullable=True)
    tokens_used: Mapped[int] = mapped_column(nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Decision(Base):
    """A stored decision record (v1.0)."""

    __tablename__ = "decisions"
    __table_args__ = (
        CheckConstraint(
            "execution_status IN ('pending', 'approved', 'rejected', 'executed', 'failed', 'verified', 'unverified')",
            name="ck_decision_execution_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("agent_runs.id"), nullable=True, index=True)
    trigger: Mapped[str] = mapped_column(String(30), nullable=False, default="manual")
    evidence_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    data_sources_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    analysis: Mapped[str] = mapped_column(Text, nullable=False, default="")
    recommendation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    confidence: Mapped[float] = mapped_column(nullable=False, default=0.0)
    confidence_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    estimated_financial_impact_minor: Mapped[int | None] = mapped_column(nullable=True)
    financial_impact_calculable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    risk_assessment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    required_permission: Mapped[str] = mapped_column(String(20), nullable=False, default="observe")
    execution_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    verification_result: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Approval(Base):
    """A human approval request for a controlled action (v1.0)."""

    __tablename__ = "approvals"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired', 'cancelled')", name="ck_approval_status"
        ),
        CheckConstraint(
            "action_type IN ('listing_publish', 'message_send', 'refund', 'cancellation', 'purchase', "
            "'price_change', 'supplier_switch', 'other')",
            name="ck_approval_action_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("agent_runs.id"), nullable=True, index=True)
    decision_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("decisions.id"), nullable=True, index=True)
    action_type: Mapped[str] = mapped_column(String(30), nullable=False)
    action_payload_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    requested_by: Mapped[str] = mapped_column(String(100), nullable=False, default="agent")
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class ExecutionHistory(Base):
    """What was executed, what happened, and whether it was verified (v1.0)."""

    __tablename__ = "execution_history"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("agent_runs.id"), nullable=True, index=True)
    decision_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("decisions.id"), nullable=True)
    approval_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("approvals.id"), nullable=True)
    action_type: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    result_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Permission(Base):
    """Per-agent, per-store, per-action permission (v1.0).

    The most restrictive setting applies. A missing row means the
    agent default permission and the default approval requirement
    for the action type apply.
    """

    __tablename__ = "permissions"
    __table_args__ = (
        CheckConstraint(
            "permission_level IN ('observe', 'recommend', 'draft', 'approve', 'execute')",
            name="ck_permission_level",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    agent_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    store_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("stores.id"), nullable=True, index=True)
    action_type: Mapped[str] = mapped_column(String(30), nullable=False)
    permission_level: Mapped[str] = mapped_column(String(20), nullable=False, default="observe")
    spending_limit_minor: Mapped[int | None] = mapped_column(nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    requires_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class EmergencyStop(Base):
    """Emergency stop state and history (v1.0)."""

    __tablename__ = "emergency_stops"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    activated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("users.id"), nullable=True)
    activated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    deactivated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("users.id"), nullable=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ListingDraft(Base):
    """A listing change prepared by the Listing Optimization Agent (v1.0.3).

    Nothing is published from a draft without approval.
    """

    __tablename__ = "listing_drafts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'pending_approval', 'approved', 'rejected', 'published', 'publish_failed')",
            name="ck_listing_draft_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    listing_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("listings.id"), nullable=False, index=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("users.id"), nullable=True)
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("agent_runs.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    keywords_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    attributes_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    publish_result: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class ListingQualityScore(Base):
    """A stored listing quality score, for before and after comparison (v1.0.3)."""

    __tablename__ = "listing_quality_scores"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    listing_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("listings.id"), nullable=False, index=True)
    score: Mapped[int] = mapped_column(nullable=False, default=0)
    completeness_score: Mapped[int] = mapped_column(nullable=False, default=0)
    issues_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class OrderException(Base):
    """An order exception detected by the Order Operations Agent (v1.0.5)."""

    __tablename__ = "order_exceptions"
    __table_args__ = (
        CheckConstraint(
            "exception_type IN ('payment_issue', 'fulfillment_delay', 'tracking_issue', 'late_delivery_risk', "
            "'supplier_stock_issue', 'cancellation_request', 'failed_fulfillment')",
            name="ck_order_exception_type",
        ),
        CheckConstraint(
            "status IN ('open', 'in_progress', 'resolved', 'closed_unresolved')",
            name="ck_order_exception_status",
        ),
        CheckConstraint("severity IN ('info', 'warning', 'critical')", name="ck_order_exception_severity"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    order_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("orders.id"), nullable=False, index=True)
    exception_type: Mapped[str] = mapped_column(String(30), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="warning")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    details_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Customer(Base):
    """A buyer, as synced from a marketplace (v1.0.4)."""

    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("store_id", "provider_customer_id", name="uq_customer_store_provider"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    store_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("stores.id"), nullable=False, index=True)
    provider_customer_id: Mapped[str] = mapped_column(String(300), nullable=False)
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Conversation(Base):
    """A customer support conversation (v1.0.4)."""

    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('open', 'waiting_seller', 'waiting_customer', 'resolved', 'escalated')",
            name="ck_conversation_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    store_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("stores.id"), nullable=True, index=True)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("customers.id"), nullable=True, index=True)
    order_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("orders.id"), nullable=True, index=True)
    provider_conversation_id: Mapped[str | None] = mapped_column(String(300), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class CustomerMessage(Base):
    """One message in a conversation (v1.0.4). Tenant scope is the conversation."""

    __tablename__ = "customer_messages"
    __table_args__ = (
        CheckConstraint("direction IN ('inbound', 'outbound')", name="ck_customer_message_direction"),
        CheckConstraint(
            "classification IN ('question', 'shipping', 'return', 'refund', 'complaint', 'dispute', 'other', "
            "'unclassified')",
            name="ck_customer_message_classification",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    conversation_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("conversations.id"), nullable=False, index=True)
    direction: Mapped[str] = mapped_column(String(20), nullable=False)
    sender: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    classification: Mapped[str] = mapped_column(String(20), nullable=False, default="unclassified")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CompetitorTracking(Base):
    """A configured competitor listing to watch (v1.0.2).

    The competitor is a listing the seller has configured, identified
    by its provider listing id and the store or provider it belongs
    to. Only permitted public listing data is used.
    """

    __tablename__ = "competitor_trackings"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "product_id",
            "provider",
            "provider_listing_id",
            name="uq_competitor_tracking",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("products.id"), nullable=True, index=True)
    competitor_store_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("stores.id"), nullable=True)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    provider_listing_id: Mapped[str] = mapped_column(String(300), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class CompetitorSnapshot(Base):
    """One observed state of a tracked competitor listing (v1.0.2).

    Snapshots come from stored listings only. A snapshot is never
    invented: a listing with no stored price has a null price here.
    """

    __tablename__ = "competitor_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    tracking_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("competitor_trackings.id"), nullable=False, index=True
    )
    title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    price_minor: Mapped[int | None] = mapped_column(nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    quantity: Mapped[int | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="unknown")
    review_count: Mapped[int | None] = mapped_column(nullable=True)
    average_rating: Mapped[float | None] = mapped_column(nullable=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SupportTemplate(Base):
    """A seller response template for common support cases (v1.0.4)."""

    __tablename__ = "support_templates"
    __table_args__ = (UniqueConstraint("organization_id", "name", name="uq_support_template_org_name"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False, default="question")
    body_template: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


# ---------------------------------------------------------------------------
# Phase 5 (v1.1): automation, workflows, purchase orders
# ---------------------------------------------------------------------------


class AutomationRule(Base):
    """A business rule that starts a workflow when an event matches (v1.1).

    The condition is a small JSON expression evaluated against the event
    context: {"field": "price_change_pct", "op": ">=", "value": 5},
    or {"all": [...]}, {"any": [...]}, or {"not": {...}}.
    The action names a workflow in the registry plus static inputs.
    A rule never executes a state change itself; it only starts a
    workflow, and the workflow only recommends until a human approves.
    """

    __tablename__ = "automation_rules"
    __table_args__ = (
        CheckConstraint(
            "trigger_type in ('supplier_price_change', 'stock_threshold', 'listing_quality', "
            "'competitor_price_change', 'order_exception', 'schedule')",
            name="ck_automation_rule_trigger",
        ),
        CheckConstraint("priority >= 0 and priority <= 100", name="ck_automation_rule_priority"),
        UniqueConstraint("organization_id", "name", name="uq_automation_rule_org_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(40), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    priority: Mapped[int] = mapped_column(nullable=False, default=50)
    condition_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    action_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class AutomationEvent(Base):
    """A stored event that can trigger workflows (v1.1).

    Events come from stored data only: a supplier price import, an
    inventory level change, a scheduled run, or a seeded test event.
    The dedupe key stops the same imported event from starting the same
    workflow twice. Nothing here is live marketplace data.
    """

    __tablename__ = "automation_events"
    __table_args__ = (
        UniqueConstraint("organization_id", "dedupe_key", name="uq_automation_event_org_dedupe"),
        CheckConstraint("status in ('pending', 'processed', 'failed', 'skipped')", name="ck_automation_event_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False, default="manual")
    source_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    payload_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    dedupe_key: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AutomationSettings(Base):
    """Per-organization automation configuration (v1.1).

    enabled is the master switch for starting new workflows. The
    auto-execute limit is in minor units and defaults to zero, which
    means nothing executes without a human approval: every state
    change still goes through the permission check and the Approval
    Centre. Raising the limit never bypasses the permission engine or
    the emergency stop.
    """

    __tablename__ = "automation_settings"
    __table_args__ = (UniqueConstraint("organization_id", name="uq_automation_settings_org"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    auto_execute_limit_minor: Mapped[int] = mapped_column(nullable=False, default=0)
    notify_on_decision: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class WorkflowRun(Base):
    """One run of a multi-agent workflow (v1.1).

    A workflow delegates steps to agents through the Phase 4 engine and
    shares one correlation_id across every delegated agent run, so the
    whole collaboration is traceable. The run records its trigger,
    inputs, the decision it produced, and its final status. A run
    waiting for a human approval is waiting_approval, never running.
    """

    __tablename__ = "workflow_runs"
    __table_args__ = (
        CheckConstraint(
            "status in ('running', 'waiting_approval', 'completed', 'failed', 'rejected', 'cancelled')",
            name="ck_workflow_run_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    workflow_name: Mapped[str] = mapped_column(String(60), nullable=False)
    trigger: Mapped[str] = mapped_column(String(40), nullable=False, default="manual")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="running")
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    event_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("automation_events.id"), nullable=True)
    input_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    output_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    decision_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("decisions.id"), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WorkflowStep(Base):
    """One step inside a workflow run (v1.1).

    Each step names the agent it delegated to (or none for a
    deterministic service step), records the delegated agent run id,
    and keeps its own status and output so a run can be audited step
    by step. Steps are scoped through their workflow run, so they carry
    no organization id of their own.
    """

    __tablename__ = "workflow_steps"
    __table_args__ = (
        CheckConstraint(
            "status in ('pending', 'running', 'completed', 'waiting_approval', 'failed', 'skipped')",
            name="ck_workflow_step_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    workflow_run_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("workflow_runs.id"), nullable=False, index=True)
    step_name: Mapped[str] = mapped_column(String(60), nullable=False)
    agent_name: Mapped[str | None] = mapped_column(String(60), nullable=True)
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("agent_runs.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    input_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    output_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    duration_ms: Mapped[int | None] = mapped_column(nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class PurchaseOrder(Base):
    """A purchase order prepared by the Inventory Intelligence Agent (v1.1.1).

    The agent recommends and prepares the order; the seller approves it
    in the Approval Centre; only then is it marked ordered. An ordered
    purchase order is a record inside SellerPilot: the supplier is not
    contacted by any adapter, and no live purchase is made. The seller
    sends the order to the supplier outside the system, then marks it
    received when the goods arrive, which records an inventory movement.
    """

    __tablename__ = "purchase_orders"
    __table_args__ = (
        CheckConstraint(
            "status in ('draft', 'pending_approval', 'approved', 'ordered', 'received', 'cancelled')",
            name="ck_purchase_order_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    supplier_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("suppliers.id"), nullable=False, index=True)
    store_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("stores.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    total_minor: Mapped[int] = mapped_column(nullable=False, default=0)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    approval_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("approvals.id"), nullable=True)
    decision_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("decisions.id"), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class PurchaseOrderItem(Base):
    """One line on a purchase order (v1.1.1).

    Unit cost is the stored supplier price at the time the order was
    prepared, never an invented figure. Items are scoped through their
    purchase order, so they carry no organization id of their own.
    """

    __tablename__ = "purchase_order_items"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("purchase_orders.id"), nullable=False, index=True
    )
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    variant_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("product_variants.id"), nullable=True)
    quantity: Mapped[int] = mapped_column(nullable=False)
    unit_cost_minor: Mapped[int] = mapped_column(nullable=False)
    total_minor: Mapped[int] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# ---------------------------------------------------------------------------
# Phase 6 (v1.2): subscriptions, billing, usage metering
# ---------------------------------------------------------------------------
#
# Plan prices are NOT set. Plans are configurable limits only, as
# seeded by migration 0001, with no prices and no Stripe price ids
# until Aqib supplies them. A subscription therefore records the plan
# and the provider references, and an invoice totals zero minor units
# until a price exists. No live Stripe key is accepted anywhere in
# this version: the billing client refuses live keys, and with no key
# configured it uses a clearly marked stub provider. See
# docs/decisions/0010-stripe-test-mode-billing.md.

SUBSCRIPTION_STATUSES = ("trialing", "active", "past_due", "canceled", "incomplete", "unpaid")
PROVIDER_MODES = ("stripe_test", "stub")
USAGE_METRICS = (
    "stores",
    "products_monitored",
    "agent_executions",
    "ai_tokens",
    "workflow_executions",
    "orders_processed",
)


class Subscription(Base):
    """One subscription for one organization (v1.2).

    An organization has at most one subscription row. An organization
    with no subscription row is treated as the starter plan for
    enforcement, with the starter limits from the plans table. A
    downgrade is scheduled, not immediate: pending_plan_id and
    pending_plan_effective_at hold the plan that takes effect at the
    end of the current period. An upgrade changes the plan at once.
    """

    __tablename__ = "subscriptions"
    __table_args__ = (
        UniqueConstraint("organization_id", name="uq_subscription_org"),
        CheckConstraint(
            "status IN ('trialing', 'active', 'past_due', 'canceled', 'incomplete', 'unpaid')",
            name="ck_subscription_status",
        ),
        CheckConstraint("provider_mode IN ('stripe_test', 'stub')", name="ck_subscription_provider_mode"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("plans.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    stripe_customer_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    provider_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="stub")
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    current_period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pending_plan_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("plans.id"), nullable=True)
    pending_plan_effective_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Invoice(Base):
    """One invoice for one organization (v1.2).

    Money is integer minor units. With no plan prices set, an invoice
    totals zero and is recorded paid for zero due; the lines still
    show the plan and the metered usage for the period, so the record
    is auditable. A real charge is never recorded without a price.
    """

    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("organization_id", "number", name="uq_invoice_org_number"),
        CheckConstraint("status IN ('draft', 'open', 'paid', 'void', 'uncollectible')", name="ck_invoice_status"),
        CheckConstraint("provider_mode IN ('stripe_test', 'stub')", name="ck_invoice_provider_mode"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("subscriptions.id"), nullable=True, index=True
    )
    number: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    amount_due_minor: Mapped[int] = mapped_column(nullable=False, default=0)
    amount_paid_minor: Mapped[int] = mapped_column(nullable=False, default=0)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stripe_invoice_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    provider_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="stub")
    lines_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    approved_for_payment: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class PaymentAttempt(Base):
    """One payment attempt against an invoice or subscription (v1.2).

    Every attempt is stored, successful or failed, with the provider
    reference and the failure code and message when it failed. Only
    a test payment method token is ever stored here, never card
    details. A failed attempt moves the subscription to past_due.
    """

    __tablename__ = "payment_attempts"
    __table_args__ = (
        CheckConstraint("status IN ('succeeded', 'failed', 'pending')", name="ck_payment_attempt_status"),
        CheckConstraint("provider_mode IN ('stripe_test', 'stub')", name="ck_payment_attempt_provider_mode"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("invoices.id"), nullable=True, index=True)
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("subscriptions.id"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    provider: Mapped[str] = mapped_column(String(30), nullable=False, default="stripe_stub")
    provider_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="stub")
    provider_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)
    failure_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    failure_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    amount_minor: Mapped[int] = mapped_column(nullable=False, default=0)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    payment_method: Mapped[str | None] = mapped_column(String(100), nullable=True)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class UsageRecord(Base):
    """Metered usage for one organization, metric, and month (v1.2).

    Period is YYYY-MM. Rows are the auditable metering log, written
    by record_usage at the point the usage happens. The usage
    dashboard and enforcement read live counts from the stored
    business tables as the source of truth and use these rows as the
    recorded meter; a mismatch between the two is visible, not hidden.
    """

    __tablename__ = "usage_records"
    __table_args__ = (
        UniqueConstraint("organization_id", "metric", "period", name="uq_usage_org_metric_period"),
        CheckConstraint(
            "metric IN ('stores', 'products_monitored', 'agent_executions', 'ai_tokens', "
            "'workflow_executions', 'orders_processed')",
            name="ck_usage_metric",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    metric: Mapped[str] = mapped_column(String(30), nullable=False)
    period: Mapped[str] = mapped_column(String(7), nullable=False)
    quantity: Mapped[int] = mapped_column(nullable=False, default=0)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


# ---------------------------------------------------------------------------
# Phase 6 (v1.2.1): notifications and reports
# ---------------------------------------------------------------------------

NOTIFICATION_TYPES = (
    "decision_ready",
    "approval_needed",
    "payment_failed",
    "subscription_changed",
    "usage_limit_warning",
    "usage_limit_exceeded",
    "inventory_alert",
    "supplier_price_change",
    "competitor_price_change",
    "order_exception",
    "report_ready",
    "agent_completed",
    "automation_completed",
    "system",
)
NOTIFICATION_SEVERITIES = ("info", "warning", "critical")
REPORT_TYPES = ("daily_summary", "weekly_report", "profit", "inventory", "agent_activity", "automation")


class Notification(Base):
    """One in-app notification for an organization (v1.2.1).

    user_id null means the notification is for the whole organization.
    Delivery is tracked separately in notification_deliveries: a
    notification is never marked delivered unless its channel actually
    received it.
    """

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(
            "notification_type IN ('decision_ready', 'approval_needed', 'payment_failed', "
            "'subscription_changed', 'usage_limit_warning', 'usage_limit_exceeded', "
            "'inventory_alert', 'supplier_price_change', 'competitor_price_change', "
            "'order_exception', 'report_ready', 'agent_completed', 'automation_completed', "
            "'alert_rule', 'system')",
            name="ck_notification_type",
        ),
        CheckConstraint("severity IN ('info', 'warning', 'critical')", name="ck_notification_severity"),
        CheckConstraint("status IN ('unread', 'read')", name="ck_notification_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("users.id"), nullable=True, index=True)
    notification_type: Mapped[str] = mapped_column(String(40), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="info")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    related_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    related_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="unread")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationDelivery(Base):
    """One delivery attempt for one notification on one channel (v1.2.1).

    Scoped through its notification, so it carries no organization id
    of its own. Status is delivered only when the channel actually
    accepted the message: an in-app row written, or an email written
    to the dev outbox or accepted by SMTP. A failed attempt keeps its
    error message.
    """

    __tablename__ = "notification_deliveries"
    __table_args__ = (
        CheckConstraint("channel IN ('in_app', 'email')", name="ck_notification_delivery_channel"),
        CheckConstraint("status IN ('pending', 'delivered', 'failed')", name="ck_notification_delivery_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    notification_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("notifications.id"), nullable=False, index=True)
    channel: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    provider_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class NotificationPreference(Base):
    """Per-user notification preferences inside one organization (v1.2.1).

    categories_json maps a notification type to false to silence that
    type on email; critical alerts have their own switch and default
    on. In-app notifications are not silenced by email preferences.
    """

    __tablename__ = "notification_preferences"
    __table_args__ = (UniqueConstraint("organization_id", "user_id", name="uq_notification_pref_org_user"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("users.id"), nullable=False, index=True)
    email_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    in_app_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    daily_summary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    weekly_report: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    critical_alerts: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    categories_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Report(Base):
    """One generated report for an organization (v1.2.1).

    The summary is stored as JSON computed from stored data only.
    A report type with no underlying data still generates, with an
    explicit unavailable note in the summary, never invented figures.
    CSV export is generated on demand from the same stored data.
    """

    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint(
            "report_type IN ('daily_summary', 'weekly_report', 'profit', 'inventory', "
            "'agent_activity', 'automation')",
            name="ck_report_type",
        ),
        CheckConstraint("status IN ('generated', 'failed')", name="ck_report_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    report_type: Mapped[str] = mapped_column(String(30), nullable=False)
    period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="generated")
    summary_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    generated_by: Mapped[str] = mapped_column(String(30), nullable=False, default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


ONBOARDING_STEPS = ("account", "organization", "store", "plan", "first_agent_run")


class OnboardingProgress(Base):
    """Guided onboarding progress for one organization (v1.3.1).

    Steps are account, organization, store, plan, first_agent_run.
    Each step stores its status and when it completed. The store step
    completes when a store record exists; a real marketplace connection
    is still unavailable, so the step records whether the store is a
    stub or test connection. No step is ever marked complete without
    the stored record that proves it.
    """

    __tablename__ = "onboarding_progress"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("organizations.id"), nullable=False, unique=True, index=True
    )
    current_step: Mapped[str] = mapped_column(String(30), nullable=False, default="account")
    steps_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


SUPPORT_REQUEST_CATEGORIES = (
    "billing",
    "account",
    "store_connection",
    "agents",
    "bug",
    "feature",
    "refund",
    "dispute",
    "legal",
    "other",
)

SUPPORT_SENSITIVE_CATEGORIES = ("refund", "dispute", "legal")


class SupportRequest(Base):
    """A support request from a seller to the SellerPilot team (v1.3.1).

    This is the product support workflow, separate from the customer
    support agent (v1.0.4), which answers a seller's own customers.
    Sensitive categories (refund, dispute, legal) are escalated at
    once and are never auto-answered. There is no support team yet,
    so requests wait for an owner or admin of the organization to
    reply; the request itself is the record, not a promise of a
    response time.
    """

    __tablename__ = "support_requests"
    __table_args__ = (
        CheckConstraint(
            "category IN ('billing', 'account', 'store_connection', 'agents', 'bug', "
            "'feature', 'refund', 'dispute', 'legal', 'other')",
            name="ck_support_request_category",
        ),
        CheckConstraint(
            "priority IN ('low', 'normal', 'high', 'urgent')",
            name="ck_support_request_priority",
        ),
        CheckConstraint(
            "status IN ('open', 'in_progress', 'waiting_customer', 'resolved', 'escalated', 'closed')",
            name="ck_support_request_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("users.id"), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False, default="other")
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="normal")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    assigned_to_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("users.id"), nullable=True)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class SupportRequestReply(Base):
    """One reply on a support request (v1.3.1)."""

    __tablename__ = "support_request_replies"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    request_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("support_requests.id"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("users.id"), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_staff: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


ALERT_RULE_METRICS = (
    "failed_agent_runs",
    "failed_syncs",
    "pending_approvals",
    "error_log_events",
    "token_usage",
)


class AlertRule(Base):
    """An alerting rule evaluated against stored data (v1.3.1).

    The metric is a count over stored rows (failed agent runs, failed
    syncs, pending approvals, error log rows, stub token usage) in the
    last 24 hours, except token usage, which is the current month
    total. When the count reaches the threshold, the check task sends
    a notification through the Phase 6 notification engine. No live
    monitoring provider is connected; the rule and the notification
    are the alerting, and the provider field records that.
    """

    __tablename__ = "alert_rules"
    __table_args__ = (
        CheckConstraint(
            "metric IN ('failed_agent_runs', 'failed_syncs', 'pending_approvals', "
            "'error_log_events', 'token_usage')",
            name="ck_alert_rule_metric",
        ),
        CheckConstraint("severity IN ('info', 'warning', 'critical')", name="ck_alert_rule_severity"),
        CheckConstraint("channel IN ('in_app', 'email')", name="ck_alert_rule_channel"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    metric: Mapped[str] = mapped_column(String(30), nullable=False)
    threshold: Mapped[int] = mapped_column(nullable=False, default=1)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="warning")
    channel: Mapped[str] = mapped_column(String(20), nullable=False, default="in_app")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_triggered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class BetaReadinessReport(Base):
    """One beta-readiness report computed from stored data (v1.3).

    The summary is a snapshot of agent run outcomes, decision
    confidence, approval outcomes, stub token totals, and operational
    failures found in stored logs. A rate is null when there is no
    data behind it, never 0 or 100 by default. The report measures
    what the stub runs did; it does not validate the product for real
    sellers, and real validation stays open until real sellers exist.
    """

    __tablename__ = "beta_readiness_reports"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    summary_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    generated_by: Mapped[str] = mapped_column(String(30), nullable=False, default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


# ---------------------------------------------------------------------------
# Phase 8 (v1.4, v1.4.1): advanced intelligence and dropshipping
# ---------------------------------------------------------------------------


class Forecast(Base):
    """One stored forecast computed with transparent statistics (v1.4).

    The method is always one of moving_average, linear_trend, or
    seasonal_naive, and inputs_json records the exact inputs the
    method used, so any forecast can be recomputed by hand. There is
    no machine learning here and no model is claimed: a forecast with
    too little stored history is stored with status unavailable and
    a reason, never with an invented number.
    """

    __tablename__ = "forecasts"
    __table_args__ = (
        CheckConstraint("kind IN ('demand', 'inventory', 'trend')", name="ck_forecast_kind"),
        CheckConstraint("status IN ('available', 'unavailable')", name="ck_forecast_status"),
        CheckConstraint("method IN ('moving_average', 'linear_trend', 'seasonal_naive')", name="ck_forecast_method"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("products.id"), nullable=True, index=True)
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("suppliers.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    method: Mapped[str] = mapped_column(String(40), nullable=False)
    horizon_days: Mapped[int] = mapped_column(nullable=False, default=7)
    inputs_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    forecast_value: Mapped[float | None] = mapped_column(nullable=True)
    lower_bound: Mapped[float | None] = mapped_column(nullable=True)
    upper_bound: Mapped[float | None] = mapped_column(nullable=True)
    confidence: Mapped[float | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="available")
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class AdvancedAlert(Base):
    """An alert raised by the advanced intelligence layer (v1.4, v1.4.1).

    Kinds cover product opportunities, demand changes, supplier risk
    and failure, return patterns, and competitor changes. Every alert
    records the method and inputs behind it, so the seller can see
    why it fired. Alerts are computed from stored data only; a
    condition with no data behind it never raises an alert.
    """

    __tablename__ = "advanced_alerts"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('opportunity', 'demand_spike', 'demand_drop', 'supplier_risk', "
            "'supplier_failure', 'return_pattern', 'competitor_change')",
            name="ck_advanced_alert_kind",
        ),
        CheckConstraint("severity IN ('info', 'warning', 'critical')", name="ck_advanced_alert_severity"),
        CheckConstraint("status IN ('open', 'acknowledged', 'resolved')", name="ck_advanced_alert_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="warning")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    related_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    related_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    method: Mapped[str | None] = mapped_column(String(40), nullable=True)
    inputs_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentPlan(Base):
    """A multi-agent plan: ordered workflow steps with dependencies (v1.4).

    A plan does not run agents itself. Each step names one of the
    Phase 5 workflows, and steps run in dependency order through
    run_workflow, sharing one correlation id. A step never starts
    before the steps it depends on have completed. The plan is a
    recommendation and a schedule, never a silent auto-change: any
    step that needs a state change still waits for human approval
    inside its workflow.
    """

    __tablename__ = "agent_plans"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'ready', 'running', 'waiting_approval', 'completed', 'failed', 'cancelled')",
            name="ck_agent_plan_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    steps_json: Mapped[list] = mapped_column(JsonType, nullable=False, default=list)
    output_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    created_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class OptimizationSuggestion(Base):
    """A workflow optimization suggestion from stored executions (v1.4).

    Suggestions are computed from stored workflow and agent runs
    only: failure rates, waiting-on-approval shares, and rules that
    never started a workflow. A suggestion is a recommendation the
    seller can apply or dismiss; applying it never happens silently.
    """

    __tablename__ = "optimization_suggestions"
    __table_args__ = (
        CheckConstraint("area IN ('workflow', 'agent', 'rule', 'approval')", name="ck_optimization_area"),
        CheckConstraint("status IN ('open', 'applied', 'dismissed')", name="ck_optimization_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    area: Mapped[str] = mapped_column(String(20), nullable=False)
    suggestion: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SupplierSwitchRequest(Base):
    """An approval-based supplier switch for a dropshipping product (v1.4.1).

    The request is created by the dropshipping intelligence layer
    with a persistent Decision and Approval. Nothing changes until a
    human approves it and the permission check passes; approving
    replaces the stored product to supplier mapping, and no adapter
    contacts a supplier. A rejected request leaves the mapping
    untouched.
    """

    __tablename__ = "supplier_switch_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'executed', 'failed')",
            name="ck_supplier_switch_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("products.id"), nullable=False, index=True)
    from_supplier_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("suppliers.id"), nullable=True)
    to_supplier_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("suppliers.id"), nullable=False)
    from_supplier_product_id: Mapped[str | None] = mapped_column(String(300), nullable=True)
    to_supplier_product_id: Mapped[str] = mapped_column(String(300), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    decision_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("decisions.id"), nullable=True)
    approval_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("approvals.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    created_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


# --- Phase 9: enterprise readiness (v1.5) ---
#
# Teams, custom roles, organization settings, AI cost budgets, data
# retention, enterprise usage overrides, integration management,
# billing profiles, support SLAs, data exports, and production
# readiness reviews. Every table is tenant scoped by organization_id
# and gets row level security in migration 0009. No enterprise
# customer exists; these tables hold configuration and records for
# the organization that creates them, nothing more.

CUSTOM_PERMISSION_KEYS = (
    "billing.manage",
    "billing.view",
    "team.manage",
    "roles.manage",
    "settings.manage",
    "audit.view",
    "audit.export",
    "integrations.manage",
    "agents.execute",
    "agents.configure",
    "data.export",
    "data.delete",
    "support.manage",
    "support.assign",
)

# Granular permission keys granted by each built in role. A custom
# role adds keys on top of the member's built in role; it never
# removes a key the built in role already grants, and it never grants
# owner-only keys (billing.manage is admin and above, data.delete is
# owner only) unless the member already holds that base role.
BASE_ROLE_PERMISSIONS = {
    "viewer": ("billing.view", "audit.view"),
    "operator": ("billing.view", "audit.view", "support.manage"),
    "manager": ("billing.view", "audit.view", "support.manage", "support.assign", "agents.configure", "data.export"),
    "admin": (
        "billing.view",
        "billing.manage",
        "audit.view",
        "audit.export",
        "support.manage",
        "support.assign",
        "agents.configure",
        "agents.execute",
        "data.export",
        "team.manage",
        "roles.manage",
        "settings.manage",
        "integrations.manage",
    ),
    "owner": CUSTOM_PERMISSION_KEYS,
}

OWNER_ONLY_KEYS = ("data.delete",)


class Team(Base):
    """A team inside an organization (v1.5). Teams group members for
    support assignment and reporting; they grant no access by
    themselves. Membership in the organization is still required."""

    __tablename__ = "teams"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class TeamMembership(Base):
    __tablename__ = "team_memberships"
    __table_args__ = (UniqueConstraint("team_id", "user_id", name="uq_team_membership"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    team_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("teams.id"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("users.id"), nullable=False, index=True)
    added_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CustomRole(Base):
    """A named set of extra granular permission keys (v1.5). Assigned
    to a membership; the effective permissions are the built in role
    keys plus the custom role keys, minus owner-only keys when the
    member is not an owner."""

    __tablename__ = "custom_roles"
    __table_args__ = (UniqueConstraint("organization_id", "name", name="uq_custom_role_org_name"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    permission_keys_json: Mapped[list] = mapped_column(JsonType, nullable=False, default=list)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class OrganizationSetting(Base):
    """One settings row per organization (v1.5). Defaults, locale,
    notification routing, and support contact details live here, not
    in scattered columns."""

    __tablename__ = "organization_settings"
    __table_args__ = (UniqueConstraint("organization_id", name="uq_org_settings_org"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    default_currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    default_timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    default_language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
    support_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    notification_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    weekly_report_day: Mapped[str] = mapped_column(String(10), nullable=False, default="monday")
    settings_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class AiCostBudget(Base):
    """Monthly AI cost budget for one organization (v1.5). Token
    budgets are enforced against stored agent run totals; spend caps
    are in integer minor units and are estimates from the configured
    model price per token, because no live LLM bill exists to read.
    With the stub provider the spend is always zero and only the
    token budget can bind."""

    __tablename__ = "ai_cost_budgets"
    __table_args__ = (UniqueConstraint("organization_id", name="uq_ai_budget_org"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    monthly_token_budget: Mapped[int] = mapped_column(nullable=False, default=100000)
    per_run_token_cap: Mapped[int] = mapped_column(nullable=False, default=10000)
    monthly_spend_cap_minor: Mapped[int | None] = mapped_column(nullable=True)
    price_per_million_tokens_minor: Mapped[int | None] = mapped_column(nullable=True)
    preferred_model: Mapped[str] = mapped_column(String(100), nullable=False, default="stub")
    fallback_model: Mapped[str] = mapped_column(String(100), nullable=False, default="stub")
    enforce_budget: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class DataRetentionPolicy(Base):
    """How long one category of operational data is kept (v1.5).
    Categories are audit_logs and integration_logs. Retention never
    deletes business records (orders, invoices, products); it only
    purges log rows older than the configured days."""

    __tablename__ = "data_retention_policies"
    __table_args__ = (
        UniqueConstraint("organization_id", "category", name="uq_retention_org_category"),
        CheckConstraint("category IN ('audit_logs', 'integration_logs')", name="ck_retention_category"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    retain_days: Mapped[int] = mapped_column(nullable=False, default=365)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class EnterpriseUsageOverride(Base):
    """A per-organization limit override (v1.5). Overrides apply only
    on the enterprise plan: the effective limit is the override when
    one exists and the organization is on enterprise, otherwise the
    plan limit. An override never raises a limit on a lower plan."""

    __tablename__ = "enterprise_usage_overrides"
    __table_args__ = (
        UniqueConstraint("organization_id", "metric", name="uq_usage_override_org_metric"),
        CheckConstraint(
            "metric IN ('stores', 'products_monitored', 'agent_executions', 'ai_tokens', "
            "'workflow_executions', 'orders_processed', 'storage_mb', 'team_members')",
            name="ck_usage_override_metric",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    metric: Mapped[str] = mapped_column(String(40), nullable=False)
    limit_value: Mapped[int] = mapped_column(nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class IntegrationSetting(Base):
    """Per-organization, per-provider integration controls (v1.5).
    Disabling a provider stops new syncs for its stores; it never
    deletes stored data or credentials. Rate limits here cap the
    per-store token bucket below the provider default, never above
    it."""

    __tablename__ = "integration_settings"
    __table_args__ = (
        UniqueConstraint("organization_id", "provider", name="uq_integration_setting_org_provider"),
        CheckConstraint(
            "provider IN ('shopify', 'ebay', 'amazon', 'supplier')", name="ck_integration_setting_provider"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    rate_limit_per_minute: Mapped[int | None] = mapped_column(nullable=True)
    webhooks_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    auto_sync_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class BillingProfile(Base):
    """Billing contact and invoicing controls for one organization
    (v1.5). Invoice approval is a human gate: when required, an
    invoice must be approved before payment is attempted. No price
    is set anywhere, so approval never authorises a real charge."""

    __tablename__ = "billing_profiles"
    __table_args__ = (UniqueConstraint("organization_id", name="uq_billing_profile_org"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    billing_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    billing_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    tax_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    purchase_order_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    invoice_approval_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    dunning_retry_days: Mapped[int] = mapped_column(nullable=False, default=3)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class SupportSlaPolicy(Base):
    """First-response and resolution targets for one support category
    (v1.5). Targets are recorded and reported; nothing in the
    platform enforces a real response time, because there is no
    support team yet. A breach is a stored fact, not an alert to a
    team that does not exist."""

    __tablename__ = "support_sla_policies"
    __table_args__ = (
        UniqueConstraint("organization_id", "category", name="uq_sla_org_category"),
        CheckConstraint(
            "category IN ('billing', 'account', 'store_connection', 'agents', 'bug', "
            "'feature', 'refund', 'dispute', 'legal', 'other')",
            name="ck_sla_category",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    first_response_minutes: Mapped[int] = mapped_column(nullable=False, default=480)
    resolution_minutes: Mapped[int] = mapped_column(nullable=False, default=4320)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class DataExportRequest(Base):
    """A record of an organization data export (v1.5). The export
    itself is generated on demand and returned to the requesting
    owner; the row records who asked, when, and how many records
    each section held, so an export is auditable."""

    __tablename__ = "data_export_requests"
    __table_args__ = (CheckConstraint("status IN ('completed', 'failed')", name="ck_export_status"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="completed")
    counts_json: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProductionReadinessReview(Base):
    """One stored production-readiness review (v1.5). The verdict is
    computed from the open GO conditions at review time and stored
    with them, so a later reader can see exactly what was open when
    the verdict was given. The v1.5 review verdict is NO-GO."""

    __tablename__ = "production_readiness_reviews"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("organizations.id"), nullable=True)
    verdict: Mapped[str] = mapped_column(String(20), nullable=False)
    open_conditions_json: Mapped[list] = mapped_column(JsonType, nullable=False, default=list)
    closed_conditions_json: Mapped[list] = mapped_column(JsonType, nullable=False, default=list)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, ForeignKey("users.id"), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
