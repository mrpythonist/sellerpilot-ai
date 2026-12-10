"""Initial migration: users, organizations, memberships, tokens, stores, plans, audit logs.

Revision ID: 0001
Revises:
Create Date: 2026-12-10

Plans are seeded with configurable limits only. No prices are set in
Phase 1; prices and Stripe price ids are v1.2 work.

Row level security is enabled on the tenant scoped tables when the
database is PostgreSQL. The policy allows a row when the session
variable app.organization_id matches the row's organization, or when
the session variable is 'system' (system operations such as
registration and organization creation, which run before any
organization context exists). Application level organization filters
are the primary control; RLS is defence in depth only. On SQLite
(tests) the RLS statements are skipped.
"""
import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

PLANS = [
    ("starter", "One store, basic monitoring, limited agent executions.", {
        "stores": 1, "agent_executions_per_month": 100, "products_monitored": 100,
        "orders_processed_per_month": 500, "ai_tokens_per_month": 50000,
        "workflow_executions_per_month": 50, "storage_mb": 500,
    }),
    ("growth", "Multiple stores, more monitoring, advanced analytics, more agent executions.", {
        "stores": 3, "agent_executions_per_month": 1000, "products_monitored": 1000,
        "orders_processed_per_month": 5000, "ai_tokens_per_month": 500000,
        "workflow_executions_per_month": 500, "storage_mb": 5000,
    }),
    ("professional", "Higher store and order limits, advanced workflows, more automation permissions, priority processing.", {
        "stores": 10, "agent_executions_per_month": 5000, "products_monitored": 10000,
        "orders_processed_per_month": 25000, "ai_tokens_per_month": 2500000,
        "workflow_executions_per_month": 2500, "storage_mb": 25000,
    }),
    ("enterprise", "Custom limits, advanced permissions, dedicated support, custom integrations.", {
        "stores": -1, "agent_executions_per_month": -1, "products_monitored": -1,
        "orders_processed_per_month": -1, "ai_tokens_per_month": -1,
        "workflow_executions_per_month": -1, "storage_mb": -1,
    }),
]


def _is_postgres():
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("email", sa.String(320), unique=True, nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_users_email", "users", ["email"])

    op.create_table(
        "organizations",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("slug", sa.String(200), unique=True, nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="UTC"),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_organizations_slug", "organizations", ["slug"])

    op.create_table(
        "organization_memberships",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("invited_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_membership_org_user"),
        sa.CheckConstraint("role IN ('owner', 'admin', 'manager', 'operator', 'viewer')", name="ck_membership_role"),
    )
    op.create_index("ix_memberships_org", "organization_memberships", ["organization_id"])
    op.create_index("ix_memberships_user", "organization_memberships", ["user_id"])

    for table in ("email_verification_tokens", "password_reset_tokens"):
        op.create_table(
            table,
            sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
            sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("token_hash", sa.String(64), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index(f"ix_{table}_user", table, ["user_id"])
        op.create_index(f"ix_{table}_hash", table, ["token_hash"])

    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_refresh_tokens_user", "refresh_tokens", ["user_id"])
    op.create_index("ix_refresh_tokens_hash", "refresh_tokens", ["token_hash"])

    op.create_table(
        "stores",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("provider_store_id", sa.String(200), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("url", sa.String(500), nullable=True),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("status", sa.String(30), nullable=False, server_default="disconnected"),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_sync_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "provider", "provider_store_id", name="uq_store_org_provider_id"),
        sa.CheckConstraint("provider IN ('shopify', 'ebay', 'amazon', 'supplier_csv')", name="ck_store_provider"),
        sa.CheckConstraint(
            "status IN ('connected', 'syncing', 'error', 'needs_reconnection', 'disconnected')",
            name="ck_store_status",
        ),
    )
    op.create_index("ix_stores_org", "stores", ["organization_id"])

    op.create_table(
        "plans",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("name", sa.String(50), unique=True, nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("limits_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("agent_id", sa.String(100), nullable=True),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("resource_type", sa.String(100), nullable=False),
        sa.Column("resource_id", sa.String(200), nullable=True),
        sa.Column("result", sa.String(20), nullable=False),
        sa.Column("details_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_audit_logs_org", "audit_logs", ["organization_id"])
    op.create_index("ix_audit_logs_org_created", "audit_logs", ["organization_id", "created_at"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])

    plans_table = sa.table(
        "plans",
        sa.column("id", sa.Uuid()),
        sa.column("name", sa.String(50)),
        sa.column("description", sa.Text()),
        sa.column("limits_json", sa.JSON()),
    )
    for name, description, limits in PLANS:
        op.execute(
            plans_table.insert().values(id=uuid.uuid4(), name=name, description=description, limits_json=limits)
        )

    if _is_postgres():
        # Row level security, defence in depth only.
        for table, column in (
            ("organizations", "id"),
            ("organization_memberships", "organization_id"),
            ("stores", "organization_id"),
            ("audit_logs", "organization_id"),
        ):
            op.execute(sa.text(f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY'))
            policy = (
                f"CREATE POLICY tenant_isolation ON {table} USING "
                f"({column}::text = current_setting('app.organization_id', true) "
                f"OR current_setting('app.organization_id', true) = 'system') "
                f"WITH CHECK "
                f"({column}::text = current_setting('app.organization_id', true) "
                f"OR current_setting('app.organization_id', true) = 'system')"
            )
            # audit_logs rows can have a null organization; allow those.
            if table == "audit_logs":
                policy = policy.replace(f"({column}::text", f"({column} IS NULL OR {column}::text", 1)
                policy = policy.replace(f"({column}::text", f"({column} IS NULL OR {column}::text", 1)
            op.execute(sa.text(policy))


def downgrade() -> None:
    if _is_postgres():
        for table in ("organizations", "organization_memberships", "stores", "audit_logs"):
            op.execute(sa.text(f"DROP POLICY IF EXISTS tenant_isolation ON {table}"))
            op.execute(sa.text(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY"))
    op.drop_table("audit_logs")
    op.drop_table("plans")
    op.drop_table("stores")
    op.drop_table("refresh_tokens")
    op.drop_table("password_reset_tokens")
    op.drop_table("email_verification_tokens")
    op.drop_table("organization_memberships")
    op.drop_table("organizations")
    op.drop_table("users")
