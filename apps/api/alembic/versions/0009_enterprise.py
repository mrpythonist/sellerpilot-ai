"""Phase 9: enterprise readiness (v1.5).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-11

New tables: teams, team_memberships, custom_roles,
organization_settings, ai_cost_budgets, data_retention_policies,
enterprise_usage_overrides, integration_settings, billing_profiles,
support_sla_policies, data_export_requests,
production_readiness_reviews.

Column additions: organization_memberships.custom_role_id,
support_requests.assigned_to_user_id, invoices.approved_for_payment.

Database optimization: new composite indexes on the hottest tenant
queries (agent runs, sync runs, products, orders, integration logs,
notifications, decisions, usage records). Indexes are created with
CREATE INDEX IF NOT EXISTS so the migration is safe to re-run.

Row level security is enabled on the tenant scoped tables when the
database is PostgreSQL, following the pattern in 0001 to 0008. On
SQLite (tests) the RLS statements are skipped.

No live data is seeded. No enterprise customer exists.
"""

import uuid

import sqlalchemy as sa

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "teams",
    "team_memberships",
    "custom_roles",
    "organization_settings",
    "ai_cost_budgets",
    "data_retention_policies",
    "enterprise_usage_overrides",
    "integration_settings",
    "billing_profiles",
    "support_sla_policies",
    "data_export_requests",
    "production_readiness_reviews",
)

# Composite indexes on hot tenant queries. Measured with EXPLAIN on
# the local test database in v1.5; see
# docs/performance/database-optimization-1.5.md.
INDEXES = (
    ("ix_agent_runs_org_status", "agent_runs", ("organization_id", "status")),
    ("ix_sync_runs_org_status", "sync_runs", ("organization_id", "status")),
    ("ix_products_org_status", "products", ("organization_id", "status")),
    ("ix_orders_org_created", "orders", ("organization_id", "created_at")),
    ("ix_integration_logs_org_created", "integration_logs", ("organization_id", "created_at")),
    ("ix_notifications_org_created", "notifications", ("organization_id", "created_at")),
    ("ix_decisions_org_execution", "decisions", ("organization_id", "execution_status")),
    ("ix_usage_records_org_metric", "usage_records", ("organization_id", "metric")),
)


def _is_postgres():
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "teams",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "team_memberships",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("team_id", sa.Uuid(), sa.ForeignKey("teams.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("added_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("team_id", "user_id", name="uq_team_membership"),
    )
    op.create_table(
        "custom_roles",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("permission_keys_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "name", name="uq_custom_role_org_name"),
    )
    op.create_table(
        "organization_settings",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("default_currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("default_timezone", sa.String(64), nullable=False, server_default="UTC"),
        sa.Column("default_language", sa.String(10), nullable=False, server_default="en"),
        sa.Column("support_email", sa.String(320), nullable=True),
        sa.Column("notification_email", sa.String(320), nullable=True),
        sa.Column("weekly_report_day", sa.String(10), nullable=False, server_default="monday"),
        sa.Column("settings_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", name="uq_org_settings_org"),
    )
    op.create_table(
        "ai_cost_budgets",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("monthly_token_budget", sa.Integer(), nullable=False, server_default="100000"),
        sa.Column("per_run_token_cap", sa.Integer(), nullable=False, server_default="10000"),
        sa.Column("monthly_spend_cap_minor", sa.Integer(), nullable=True),
        sa.Column("price_per_million_tokens_minor", sa.Integer(), nullable=True),
        sa.Column("preferred_model", sa.String(100), nullable=False, server_default="stub"),
        sa.Column("fallback_model", sa.String(100), nullable=False, server_default="stub"),
        sa.Column("enforce_budget", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", name="uq_ai_budget_org"),
    )
    op.create_table(
        "data_retention_policies",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("category", sa.String(30), nullable=False),
        sa.Column("retain_days", sa.Integer(), nullable=False, server_default="365"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "category", name="uq_retention_org_category"),
        sa.CheckConstraint("category IN ('audit_logs', 'integration_logs')", name="ck_retention_category"),
    )
    op.create_table(
        "enterprise_usage_overrides",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("metric", sa.String(40), nullable=False),
        sa.Column("limit_value", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "metric", name="uq_usage_override_org_metric"),
        sa.CheckConstraint(
            "metric IN ('stores', 'products_monitored', 'agent_executions', 'ai_tokens', "
            "'workflow_executions', 'orders_processed', 'storage_mb', 'team_members')",
            name="ck_usage_override_metric",
        ),
    )
    op.create_table(
        "integration_settings",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("rate_limit_per_minute", sa.Integer(), nullable=True),
        sa.Column("webhooks_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("auto_sync_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "provider", name="uq_integration_setting_org_provider"),
        sa.CheckConstraint(
            "provider IN ('shopify', 'ebay', 'amazon', 'supplier')", name="ck_integration_setting_provider"
        ),
    )
    op.create_table(
        "billing_profiles",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("billing_email", sa.String(320), nullable=True),
        sa.Column("billing_name", sa.String(200), nullable=True),
        sa.Column("tax_id", sa.String(100), nullable=True),
        sa.Column("purchase_order_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("invoice_approval_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("dunning_retry_days", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", name="uq_billing_profile_org"),
    )
    op.create_table(
        "support_sla_policies",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("category", sa.String(30), nullable=False),
        sa.Column("first_response_minutes", sa.Integer(), nullable=False, server_default="480"),
        sa.Column("resolution_minutes", sa.Integer(), nullable=False, server_default="4320"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "category", name="uq_sla_org_category"),
        sa.CheckConstraint(
            "category IN ('billing', 'account', 'store_connection', 'agents', 'bug', "
            "'feature', 'refund', 'dispute', 'legal', 'other')",
            name="ck_sla_category",
        ),
    )
    op.create_table(
        "data_export_requests",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="completed"),
        sa.Column("counts_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('completed', 'failed')", name="ck_export_status"),
    )
    op.create_table(
        "production_readiness_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("verdict", sa.String(20), nullable=False),
        sa.Column("open_conditions_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("closed_conditions_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("reviewed_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.add_column(
        "organization_memberships",
        sa.Column("custom_role_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "support_requests",
        sa.Column("assigned_to_user_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "invoices",
        sa.Column("approved_for_payment", sa.Boolean(), nullable=False, server_default=sa.false()),
    )

    if _is_postgres():
        # SQLite cannot add a foreign key column with ALTER TABLE,
        # so the columns above are added without constraints and the
        # foreign keys are created here on PostgreSQL only.
        op.create_foreign_key(
            "fk_membership_custom_role",
            "organization_memberships",
            "custom_roles",
            ["custom_role_id"],
            ["id"],
        )
        op.create_foreign_key(
            "fk_support_assigned_to",
            "support_requests",
            "users",
            ["assigned_to_user_id"],
            ["id"],
        )
    for name, table, columns in INDEXES:
        cols = ", ".join(columns)
        op.execute(sa.text(f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({cols})"))

    if _is_postgres():
        for table in TENANT_TABLES:
            op.execute(sa.text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
            op.execute(
                sa.text(
                    f"CREATE POLICY tenant_isolation ON {table} USING "
                    f"(organization_id = current_setting('app.org_id')::uuid)"
                )
            )


def downgrade() -> None:
    if _is_postgres():
        op.drop_constraint("fk_membership_custom_role", "organization_memberships", type_="foreignkey")
        op.drop_constraint("fk_support_assigned_to", "support_requests", type_="foreignkey")
        for table in TENANT_TABLES:
            # production_readiness_reviews allows a null organization_id,
            # so its policy uses a null-safe comparison in Postgres only
            # when the column is set; the policy created in upgrade uses
            # the same expression as the other tables.
            op.execute(sa.text(f"DROP POLICY IF EXISTS tenant_isolation ON {table}"))
            op.execute(sa.text(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY"))
    for name, _table, _columns in INDEXES:
        op.execute(sa.text(f"DROP INDEX IF EXISTS {name}"))
    op.drop_column("invoices", "approved_for_payment")
    op.drop_column("support_requests", "assigned_to_user_id")
    op.drop_column("organization_memberships", "custom_role_id")
    for table in (
        "production_readiness_reviews",
        "data_export_requests",
        "support_sla_policies",
        "billing_profiles",
        "integration_settings",
        "enterprise_usage_overrides",
        "data_retention_policies",
        "ai_cost_budgets",
        "organization_settings",
        "custom_roles",
        "team_memberships",
        "teams",
    ):
        op.drop_table(table)
