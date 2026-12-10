"""Phase 2: integration framework and marketplace sync tables.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-10

New tables: store_credentials, integration_capabilities, sync_runs,
integration_logs, webhooks_received, idempotency_keys, products,
product_marketplace_mappings, listings, inventory_levels,
inventory_movements, orders, order_items, suppliers, supplier_products,
supplier_prices, supplier_availability, product_supplier_mappings,
csv_imports.

Capability seed: an operation is marked supported only when it has
been verified by a local test that needs no external account (CSV
import, encryption, webhook signature checks, idempotency, retries).
Live marketplace operations are marked unverified, because no real
test account exists in this build; stub tests alone do not earn
supported. AliExpress is not_supported: feasible through its official
Dropshipping API, but no developer account, app, or token exists.
See docs/decisions/0003 and 0004.

Row level security is enabled on the tenant scoped tables when the
database is PostgreSQL, following the pattern in 0001. On SQLite
(tests) the RLS statements are skipped.
"""
import uuid

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

CAPABILITIES = [
    # Shopify: implemented and stub verified only. Live verification
    # needs a real test account (Aqib only).
    ("shopify", "2024-10", "oauth", "unverified", "OAuth authorization URL and code exchange implemented; live authorization not verified, no test account."),
    ("shopify", "2024-10", "sync_products", "unverified", "Product sync implemented against the Admin API; stub verified only, live sync not verified."),
    ("shopify", "2024-10", "sync_inventory", "unverified", "Inventory sync implemented; stub verified only, live sync not verified."),
    ("shopify", "2024-10", "sync_orders", "unverified", "Order sync implemented; stub verified only, live sync not verified."),
    ("shopify", "2024-10", "webhooks", "unverified", "HMAC signature verification implemented and tested; live webhook delivery not verified."),
    ("shopify", "2024-10", "token_refresh", "unverified", "Offline token refresh implemented; live refresh not verified."),
    ("shopify", "2024-10", "disconnect", "unverified", "Local credential deletion and revoke call implemented; live revoke not verified."),
    # eBay: implemented and stub verified only.
    ("ebay", "sell-inventory-v1", "oauth", "unverified", "OAuth authorization URL and code exchange implemented; live authorization not verified, no test account."),
    ("ebay", "sell-inventory-v1", "sync_listings", "unverified", "Active listing sync implemented; stub verified only, live sync not verified."),
    ("ebay", "sell-inventory-v1", "get_product", "unverified", "Product information retrieval implemented through the Browse API; stub verified only."),
    ("ebay", "sell-inventory-v1", "sync_orders", "partial", "Order sync implemented where supported; eBay order access depends on the scopes granted, live verification not done."),
    ("ebay", "sell-inventory-v1", "sync_inventory", "partial", "Inventory sync implemented where supported; live verification not done."),
    ("ebay", "sell-inventory-v1", "seven_day_sold", "not_supported", "Exact seven day sold data is not claimed: the APIs used do not provide an exact seven day sold count as a field."),
    ("ebay", "sell-inventory-v1", "token_refresh", "unverified", "Token refresh implemented; live refresh not verified."),
    ("ebay", "sell-inventory-v1", "disconnect", "unverified", "Local credential deletion implemented; live revoke not verified."),
    # Amazon SP-API: implemented and stub verified only.
    ("amazon", "sp-api", "sp_api_authorization", "unverified", "LWA authorization and SP-API request signing implemented; live authorization not verified, no seller account."),
    ("amazon", "sp-api", "sync_catalog", "unverified", "Catalog sync implemented; stub verified only, live sync not verified."),
    ("amazon", "sp-api", "sync_listings", "unverified", "Listing sync implemented; stub verified only, live sync not verified."),
    ("amazon", "sp-api", "sync_inventory", "unverified", "Inventory sync implemented; stub verified only, live sync not verified."),
    ("amazon", "sp-api", "sync_orders", "unverified", "Order sync implemented; stub verified only, live sync not verified."),
    ("amazon", "sp-api", "financial_data", "partial", "Financial data integration implemented where authorized; buyer PII access requires Amazon approval and is not assumed."),
    ("amazon", "sp-api", "webhooks", "not_supported", "SP-API does not deliver notifications over HTTP webhooks; notifications arrive through EventBridge or SQS, which is not built in Phase 2."),
    ("amazon", "sp-api", "token_refresh", "unverified", "LWA token refresh implemented; live refresh not verified."),
    ("amazon", "sp-api", "disconnect", "unverified", "Local credential deletion implemented; live revoke not verified."),
    # Suppliers: CSV import is supported, verified by local tests with
    # no external account. Live supplier APIs need a supported official
    # API and credentials, which do not exist in this build.
    ("supplier_csv", "", "csv_import", "supported", "CSV import framework implemented and tested locally; no external account needed."),
    ("supplier_csv", "", "supplier_catalog_import", "supported", "Supplier catalog CSV import implemented and tested locally."),
    ("supplier_csv", "", "supplier_price_import", "supported", "Supplier price CSV import implemented and tested locally."),
    ("supplier_csv", "", "supplier_availability_import", "supported", "Supplier availability CSV import implemented and tested locally."),
    ("supplier_csv", "", "supplier_mapping", "supported", "Supplier mapping by GTIN, then SKU, then normalized title implemented and tested locally."),
    ("supplier_csv", "", "supplier_api", "not_supported", "No live supplier API is configured. A supplier API integration is built only where a supported official API exists."),
    # AliExpress: feasible through the official Dropshipping API, but
    # no developer account, app, or token exists.
    ("aliexpress", "dropshipping-api", "dropshipping_api", "not_supported", "Feasible through the official AliExpress Dropshipping API on the Open Platform, which needs a DS Center buyer account, an approved developer profile, and a Drop Shipping app. None of those exists. See docs/decisions/0004-aliexpress-feasibility.md."),
]

TENANT_TABLES = (
    "store_credentials",
    "sync_runs",
    "integration_logs",
    "webhooks_received",
    "idempotency_keys",
    "products",
    "product_marketplace_mappings",
    "listings",
    "inventory_levels",
    "inventory_movements",
    "orders",
    "order_items",
    "suppliers",
    "supplier_products",
    "supplier_prices",
    "supplier_availability",
    "product_supplier_mappings",
    "csv_imports",
)


def _is_postgres():
    return op.get_bind().dialect.name == "postgresql"


def _table(name, *columns, constraints=()):
    op.create_table(name, *columns, *constraints)


def upgrade() -> None:
    op.create_table(
        "store_credentials",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=False, unique=True),
        sa.Column("access_token_encrypted", sa.Text(), nullable=False),
        sa.Column("refresh_token_encrypted", sa.Text(), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scopes", sa.String(500), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_store_credentials_store", "store_credentials", ["store_id"])

    op.create_table(
        "integration_capabilities",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("provider_version", sa.String(50), nullable=False, server_default=""),
        sa.Column("operation", sa.String(100), nullable=False),
        sa.Column("support_status", sa.String(20), nullable=False, server_default="unverified"),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_by", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("provider", "operation", name="uq_capability_provider_operation"),
        sa.CheckConstraint(
            "support_status IN ('supported', 'partial', 'not_supported', 'unverified')",
            name="ck_capability_status",
        ),
    )
    op.create_index("ix_capabilities_provider", "integration_capabilities", ["provider"])

    op.create_table(
        "sync_runs",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("sync_type", sa.String(30), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("records_processed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("records_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("records_updated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("records_failed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(100), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(200), nullable=True, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "sync_type IN ('products', 'listings', 'inventory', 'orders', 'full')", name="ck_sync_run_type"
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'partial', 'failed')", name="ck_sync_run_status"
        ),
    )
    op.create_index("ix_sync_runs_org", "sync_runs", ["organization_id"])
    op.create_index("ix_sync_runs_store", "sync_runs", ["store_id"])

    op.create_table(
        "integration_logs",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=True),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("operation", sa.String(100), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("request_id", sa.String(200), nullable=True),
        sa.Column("response_code", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(100), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_integration_logs_org", "integration_logs", ["organization_id"])
    op.create_index("ix_integration_logs_store", "integration_logs", ["store_id"])
    op.create_index("ix_integration_logs_created", "integration_logs", ["created_at"])

    op.create_table(
        "webhooks_received",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=True),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("event_id", sa.String(300), nullable=False),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("payload_raw", sa.Text(), nullable=False),
        sa.Column("signature_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("provider", "event_id", name="uq_webhook_provider_event"),
    )
    op.create_index("ix_webhooks_org", "webhooks_received", ["organization_id"])
    op.create_index("ix_webhooks_store", "webhooks_received", ["store_id"])

    op.create_table(
        "idempotency_keys",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("key", sa.String(200), nullable=False),
        sa.Column("endpoint", sa.String(200), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("response_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "key", name="uq_idempotency_org_key"),
    )
    op.create_index("ix_idempotency_org", "idempotency_keys", ["organization_id"])

    op.create_table(
        "products",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("sku", sa.String(200), nullable=True),
        sa.Column("name", sa.String(500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("brand", sa.String(200), nullable=True),
        sa.Column("gtin", sa.String(50), nullable=True),
        sa.Column("upc", sa.String(50), nullable=True),
        sa.Column("ean", sa.String(50), nullable=True),
        sa.Column("category", sa.String(200), nullable=True),
        sa.Column("image_url", sa.String(1000), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "sku", name="uq_product_org_sku"),
    )
    op.create_index("ix_products_org", "products", ["organization_id"])
    op.create_index("ix_products_org_gtin", "products", ["organization_id", "gtin"])

    op.create_table(
        "product_marketplace_mappings",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("provider_product_id", sa.String(300), nullable=False),
        sa.Column("provider_listing_id", sa.String(300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("store_id", "provider_product_id", name="uq_mapping_store_provider_product"),
    )
    op.create_index("ix_mappings_org", "product_marketplace_mappings", ["organization_id"])
    op.create_index("ix_mappings_product", "product_marketplace_mappings", ["product_id"])

    op.create_table(
        "listings",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=True),
        sa.Column("provider_listing_id", sa.String(300), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("price_minor", sa.Integer(), nullable=True),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("quantity", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="unknown"),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("store_id", "provider_listing_id", name="uq_listing_store_provider"),
        sa.CheckConstraint(
            "status IN ('active', 'inactive', 'sold_out', 'ended', 'unknown')", name="ck_listing_status"
        ),
    )
    op.create_index("ix_listings_org", "listings", ["organization_id"])
    op.create_index("ix_listings_store", "listings", ["store_id", "provider_listing_id"])

    op.create_table(
        "inventory_levels",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("variant_id", sa.Uuid(), nullable=True),
        sa.Column("quantity_on_hand", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("quantity_reserved", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("quantity_available", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("store_id", "product_id", "variant_id", name="uq_inventory_store_product_variant"),
    )
    op.create_index("ix_inventory_org", "inventory_levels", ["organization_id"])

    op.create_table(
        "inventory_movements",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("variant_id", sa.Uuid(), nullable=True),
        sa.Column("quantity_change", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(30), nullable=False),
        sa.Column("reference_id", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "reason IN ('sync', 'sale', 'return', 'adjustment', 'purchase', 'correction')",
            name="ck_inventory_movement_reason",
        ),
    )
    op.create_index("ix_inventory_movements_org", "inventory_movements", ["organization_id"])

    op.create_table(
        "orders",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("provider_order_id", sa.String(300), nullable=False),
        sa.Column("order_number", sa.String(200), nullable=True),
        sa.Column("status", sa.String(50), nullable=False, server_default="unknown"),
        sa.Column("total_minor", sa.Integer(), nullable=True),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("buyer_name", sa.String(200), nullable=True),
        sa.Column("ordered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fulfilled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tracking_number", sa.String(200), nullable=True),
        sa.Column("carrier", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("store_id", "provider_order_id", name="uq_order_store_provider"),
    )
    op.create_index("ix_orders_org", "orders", ["organization_id"])
    op.create_index("ix_orders_store", "orders", ["store_id", "provider_order_id"])

    op.create_table(
        "order_items",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("order_id", sa.Uuid(), sa.ForeignKey("orders.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=True),
        sa.Column("listing_id", sa.Uuid(), sa.ForeignKey("listings.id"), nullable=True),
        sa.Column("sku", sa.String(200), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("price_minor", sa.Integer(), nullable=True),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_order_items_order", "order_items", ["order_id"])

    op.create_table(
        "suppliers",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("website", sa.String(500), nullable=True),
        sa.Column("contact_email", sa.String(320), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="unverified"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('active', 'inactive', 'unverified')", name="ck_supplier_status"),
    )
    op.create_index("ix_suppliers_org", "suppliers", ["organization_id"])

    op.create_table(
        "supplier_products",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id"), nullable=False),
        sa.Column("supplier_product_id", sa.String(300), nullable=False),
        sa.Column("name", sa.String(500), nullable=False),
        sa.Column("sku", sa.String(200), nullable=True),
        sa.Column("gtin", sa.String(50), nullable=True),
        sa.Column("price_minor", sa.Integer(), nullable=True),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("stock_quantity", sa.Integer(), nullable=True),
        sa.Column("shipping_estimate_days", sa.Integer(), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("supplier_id", "supplier_product_id", name="uq_supplier_product"),
    )
    op.create_index("ix_supplier_products_org", "supplier_products", ["organization_id"])
    op.create_index("ix_supplier_products_supplier", "supplier_products", ["supplier_id"])

    op.create_table(
        "supplier_prices",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id"), nullable=False),
        sa.Column("supplier_product_id", sa.String(300), nullable=False),
        sa.Column("price_minor", sa.Integer(), nullable=False),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index(
        "ix_supplier_prices_history", "supplier_prices", ["supplier_id", "supplier_product_id", "recorded_at"]
    )

    op.create_table(
        "supplier_availability",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id"), nullable=False),
        sa.Column("supplier_product_id", sa.String(300), nullable=False),
        sa.Column("in_stock", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("quantity", sa.Integer(), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_supplier_availability_org", "supplier_availability", ["organization_id"])

    op.create_table(
        "product_supplier_mappings",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id"), nullable=False),
        sa.Column("supplier_product_id", sa.String(300), nullable=False),
        sa.Column("match_type", sa.String(20), nullable=False),
        sa.Column("match_confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "match_type IN ('gtin', 'sku', 'title', 'image', 'text', 'manual')", name="ck_mapping_match_type"
        ),
    )
    op.create_index("ix_product_supplier_mappings_org", "product_supplier_mappings", ["organization_id"])
    op.create_index("ix_product_supplier_mappings_product", "product_supplier_mappings", ["product_id"])

    op.create_table(
        "csv_imports",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("import_type", sa.String(50), nullable=False),
        sa.Column("file_name", sa.String(300), nullable=False),
        sa.Column("rows_total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_succeeded", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_failed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False, server_default="completed"),
        sa.Column("error_summary_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "import_type IN ('supplier_catalog', 'supplier_prices', 'supplier_availability', 'products', 'inventory')",
            name="ck_csv_import_type",
        ),
        sa.CheckConstraint("status IN ('completed', 'partial', 'failed')", name="ck_csv_import_status"),
    )
    op.create_index("ix_csv_imports_org", "csv_imports", ["organization_id"])

    capabilities_table = sa.table(
        "integration_capabilities",
        sa.column("id", sa.Uuid()),
        sa.column("provider", sa.String(30)),
        sa.column("provider_version", sa.String(50)),
        sa.column("operation", sa.String(100)),
        sa.column("support_status", sa.String(20)),
        sa.column("notes", sa.Text()),
    )
    for provider, version, operation, status, notes in CAPABILITIES:
        op.execute(
            capabilities_table.insert().values(
                id=uuid.uuid4(),
                provider=provider,
                provider_version=version,
                operation=operation,
                support_status=status,
                notes=notes,
            )
        )

    if _is_postgres():
        # Row level security, defence in depth only. store_credentials
        # has no organization_id column; it is reached only through its
        # store, and is never returned by the API.
        for table, column in (
            ("sync_runs", "organization_id"),
            ("integration_logs", "organization_id"),
            ("idempotency_keys", "organization_id"),
            ("products", "organization_id"),
            ("product_marketplace_mappings", "organization_id"),
            ("listings", "organization_id"),
            ("inventory_levels", "organization_id"),
            ("inventory_movements", "organization_id"),
            ("orders", "organization_id"),
            ("order_items", None),
            ("suppliers", "organization_id"),
            ("supplier_products", "organization_id"),
            ("supplier_prices", "organization_id"),
            ("supplier_availability", "organization_id"),
            ("product_supplier_mappings", "organization_id"),
            ("csv_imports", "organization_id"),
        ):
            if column is None:
                continue
            op.execute(sa.text(f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY'))
            op.execute(
                sa.text(
                    f"CREATE POLICY tenant_isolation ON {table} USING "
                    f"({column}::text = current_setting('app.organization_id', true) "
                    f"OR current_setting('app.organization_id', true) = 'system') "
                    f"WITH CHECK "
                    f"({column}::text = current_setting('app.organization_id', true) "
                    f"OR current_setting('app.organization_id', true) = 'system')"
                )
            )
        # webhooks_received rows can have a null organization (a webhook
        # for an unknown store, or one that fails signature checks).
        op.execute(sa.text("ALTER TABLE webhooks_received ENABLE ROW LEVEL SECURITY"))
        op.execute(
            sa.text(
                "CREATE POLICY tenant_isolation ON webhooks_received USING "
                "(organization_id IS NULL OR organization_id::text = current_setting('app.organization_id', true) "
                "OR current_setting('app.organization_id', true) = 'system') "
                "WITH CHECK "
                "(organization_id IS NULL OR organization_id::text = current_setting('app.organization_id', true) "
                "OR current_setting('app.organization_id', true) = 'system')"
            )
        )


def downgrade() -> None:
    if _is_postgres():
        for table in (
            "sync_runs",
            "integration_logs",
            "webhooks_received",
            "idempotency_keys",
            "products",
            "product_marketplace_mappings",
            "listings",
            "inventory_levels",
            "inventory_movements",
            "orders",
            "order_items",
            "suppliers",
            "supplier_products",
            "supplier_prices",
            "supplier_availability",
            "product_supplier_mappings",
            "csv_imports",
        ):
            op.execute(sa.text(f"DROP POLICY IF EXISTS tenant_isolation ON {table}"))
            op.execute(sa.text(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY"))
    for table in (
        "csv_imports",
        "product_supplier_mappings",
        "supplier_availability",
        "supplier_prices",
        "supplier_products",
        "suppliers",
        "order_items",
        "orders",
        "inventory_movements",
        "inventory_levels",
        "listings",
        "product_marketplace_mappings",
        "products",
        "idempotency_keys",
        "webhooks_received",
        "integration_logs",
        "sync_runs",
        "integration_capabilities",
        "store_credentials",
    ):
        op.drop_table(table)
