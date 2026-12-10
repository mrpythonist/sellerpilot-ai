"""Phase 6: subscription and billing, notifications, reports (v1.2, v1.2.1, v1.2.2).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-11

New tables: subscriptions, invoices, payment_attempts, usage_records,
notifications, notification_deliveries, notification_preferences,
reports.

Row level security is enabled on the tenant scoped tables when the
database is PostgreSQL, following the pattern in 0001 to 0005. On
SQLite (tests) the RLS statements are skipped.
notification_deliveries has no organization_id column (its tenant
scope is its notification), so it has no RLS policy of its own.

No prices and no Stripe price ids are seeded: plans stay limits only,
as in migration 0001. No live data is seeded.
"""

import uuid

import sqlalchemy as sa

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "subscriptions",
    "invoices",
    "payment_attempts",
    "usage_records",
    "notifications",
    "notification_preferences",
    "reports",
)


def _is_postgres():
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("plan_id", sa.Uuid(), sa.ForeignKey("plans.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("stripe_customer_id", sa.String(200), nullable=True),
        sa.Column("stripe_subscription_id", sa.String(200), nullable=True),
        sa.Column("provider_mode", sa.String(20), nullable=False, server_default="stub"),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("canceled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pending_plan_id", sa.Uuid(), sa.ForeignKey("plans.id"), nullable=True),
        sa.Column("pending_plan_effective_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('trialing', 'active', 'past_due', 'canceled', 'incomplete', 'unpaid')",
            name="ck_subscription_status",
        ),
        sa.CheckConstraint("provider_mode IN ('stripe_test', 'stub')", name="ck_subscription_provider_mode"),
        sa.UniqueConstraint("organization_id", name="uq_subscription_org"),
    )
    op.create_index("ix_subscriptions_org", "subscriptions", ["organization_id"])

    op.create_table(
        "invoices",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("subscription_id", sa.Uuid(), sa.ForeignKey("subscriptions.id"), nullable=True),
        sa.Column("number", sa.String(50), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("amount_due_minor", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("amount_paid_minor", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("stripe_invoice_id", sa.String(200), nullable=True),
        sa.Column("provider_mode", sa.String(20), nullable=False, server_default="stub"),
        sa.Column("lines_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('draft', 'open', 'paid', 'void', 'uncollectible')", name="ck_invoice_status"
        ),
        sa.CheckConstraint("provider_mode IN ('stripe_test', 'stub')", name="ck_invoice_provider_mode"),
        sa.UniqueConstraint("organization_id", "number", name="uq_invoice_org_number"),
    )
    op.create_index("ix_invoices_org", "invoices", ["organization_id"])

    op.create_table(
        "payment_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), sa.ForeignKey("invoices.id"), nullable=True),
        sa.Column("subscription_id", sa.Uuid(), sa.ForeignKey("subscriptions.id"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("provider", sa.String(30), nullable=False, server_default="stripe_stub"),
        sa.Column("provider_mode", sa.String(20), nullable=False, server_default="stub"),
        sa.Column("provider_ref", sa.String(200), nullable=True),
        sa.Column("failure_code", sa.String(100), nullable=True),
        sa.Column("failure_message", sa.Text(), nullable=True),
        sa.Column("amount_minor", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("payment_method", sa.String(100), nullable=True),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('succeeded', 'failed', 'pending')", name="ck_payment_attempt_status"),
        sa.CheckConstraint("provider_mode IN ('stripe_test', 'stub')", name="ck_payment_attempt_provider_mode"),
    )
    op.create_index("ix_payment_attempts_org", "payment_attempts", ["organization_id"])

    op.create_table(
        "usage_records",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("metric", sa.String(30), nullable=False),
        sa.Column("period", sa.String(7), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "metric IN ('stores', 'products_monitored', 'agent_executions', 'ai_tokens', "
            "'workflow_executions', 'orders_processed')",
            name="ck_usage_metric",
        ),
        sa.UniqueConstraint("organization_id", "metric", "period", name="uq_usage_org_metric_period"),
    )
    op.create_index("ix_usage_records_org", "usage_records", ["organization_id"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("notification_type", sa.String(40), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False, server_default="info"),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("related_type", sa.String(50), nullable=True),
        sa.Column("related_id", sa.String(200), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="unread"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "notification_type IN ('decision_ready', 'approval_needed', 'payment_failed', "
            "'subscription_changed', 'usage_limit_warning', 'usage_limit_exceeded', "
            "'inventory_alert', 'supplier_price_change', 'competitor_price_change', "
            "'order_exception', 'report_ready', 'agent_completed', 'automation_completed', 'system')",
            name="ck_notification_type",
        ),
        sa.CheckConstraint("severity IN ('info', 'warning', 'critical')", name="ck_notification_severity"),
        sa.CheckConstraint("status IN ('unread', 'read')", name="ck_notification_status"),
    )
    op.create_index("ix_notifications_org", "notifications", ["organization_id"])
    op.create_index("ix_notifications_created", "notifications", ["created_at"])

    op.create_table(
        "notification_deliveries",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("notification_id", sa.Uuid(), sa.ForeignKey("notifications.id"), nullable=False),
        sa.Column("channel", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("provider_ref", sa.String(200), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("channel IN ('in_app', 'email')", name="ck_notification_delivery_channel"),
        sa.CheckConstraint(
            "status IN ('pending', 'delivered', 'failed')", name="ck_notification_delivery_status"
        ),
    )
    op.create_index("ix_notification_deliveries_notification", "notification_deliveries", ["notification_id"])

    op.create_table(
        "notification_preferences",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("email_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("in_app_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("daily_summary", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("weekly_report", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("critical_alerts", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("categories_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_notification_pref_org_user"),
    )
    op.create_index("ix_notification_preferences_org", "notification_preferences", ["organization_id"])

    op.create_table(
        "reports",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("report_type", sa.String(30), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="generated"),
        sa.Column("summary_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("generated_by", sa.String(30), nullable=False, server_default="system"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "report_type IN ('daily_summary', 'weekly_report', 'profit', 'inventory', "
            "'agent_activity', 'automation')",
            name="ck_report_type",
        ),
        sa.CheckConstraint("status IN ('generated', 'failed')", name="ck_report_status"),
    )
    op.create_index("ix_reports_org", "reports", ["organization_id"])
    op.create_index("ix_reports_created", "reports", ["created_at"])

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
        for table in TENANT_TABLES:
            op.execute(sa.text(f"DROP POLICY IF EXISTS tenant_isolation ON {table}"))
            op.execute(sa.text(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY"))
    for table in (
        "reports",
        "notification_preferences",
        "notification_deliveries",
        "notifications",
        "usage_records",
        "payment_attempts",
        "invoices",
        "subscriptions",
    ):
        op.drop_table(table)
