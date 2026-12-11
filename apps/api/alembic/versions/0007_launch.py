"""Phase 7: beta and commercial launch tooling (v1.3, v1.3.1).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-11

New tables: onboarding_progress, support_requests,
support_request_replies, alert_rules, beta_readiness_reports.

Row level security is enabled on the tenant scoped tables when the
database is PostgreSQL, following the pattern in 0001 to 0006. On
SQLite (tests) the RLS statements are skipped.

No rows are seeded. No real seller, store, or launch data exists.
"""

import uuid

import sqlalchemy as sa

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "onboarding_progress",
    "support_requests",
    "support_request_replies",
    "alert_rules",
    "beta_readiness_reports",
)


def _is_postgres():
    return op.get_bind().dialect.name == "postgresql"


NOTIFICATION_TYPES_OLD = (
    "'decision_ready', 'approval_needed', 'payment_failed', "
    "'subscription_changed', 'usage_limit_warning', 'usage_limit_exceeded', "
    "'inventory_alert', 'supplier_price_change', 'competitor_price_change', "
    "'order_exception', 'report_ready', 'agent_completed', 'automation_completed', 'system'"
)
NOTIFICATION_TYPES_NEW = (
    "'decision_ready', 'approval_needed', 'payment_failed', "
    "'subscription_changed', 'usage_limit_warning', 'usage_limit_exceeded', "
    "'inventory_alert', 'supplier_price_change', 'competitor_price_change', "
    "'order_exception', 'report_ready', 'agent_completed', 'automation_completed', "
    "'alert_rule', 'system'"
)


def upgrade() -> None:
    # Alert rules notify through the notification engine with type
    # 'alert_rule', which the v1.2.1 check constraint did not allow.
    # Widen the constraint first, using the same batch pattern as
    # migration 0003, so the constraint matches the model.
    with op.batch_alter_table("notifications") as batch_op:
        batch_op.drop_constraint("ck_notification_type", type_="check")
        batch_op.create_check_constraint(
            "ck_notification_type",
            f"notification_type IN ({NOTIFICATION_TYPES_NEW})",
        )
    op.create_table(
        "onboarding_progress",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False, unique=True),
        sa.Column("current_step", sa.String(30), nullable=False, server_default="account"),
        sa.Column("steps_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_onboarding_progress_org", "onboarding_progress", ["organization_id"])
    op.create_table(
        "support_requests",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("category", sa.String(30), nullable=False, server_default="other"),
        sa.Column("priority", sa.String(20), nullable=False, server_default="normal"),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "category IN ('billing', 'account', 'store_connection', 'agents', 'bug', "
            "'feature', 'refund', 'dispute', 'legal', 'other')",
            name="ck_support_request_category",
        ),
        sa.CheckConstraint(
            "priority IN ('low', 'normal', 'high', 'urgent')",
            name="ck_support_request_priority",
        ),
        sa.CheckConstraint(
            "status IN ('open', 'in_progress', 'waiting_customer', 'resolved', 'escalated', 'closed')",
            name="ck_support_request_status",
        ),
    )
    op.create_index("ix_support_requests_org", "support_requests", ["organization_id"])
    op.create_index("ix_support_requests_created", "support_requests", ["created_at"])
    op.create_table(
        "support_request_replies",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("request_id", sa.Uuid(), sa.ForeignKey("support_requests.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_staff", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_support_request_replies_org", "support_request_replies", ["organization_id"])
    op.create_index("ix_support_request_replies_request", "support_request_replies", ["request_id"])
    op.create_table(
        "alert_rules",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("metric", sa.String(30), nullable=False),
        sa.Column("threshold", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("severity", sa.String(20), nullable=False, server_default="warning"),
        sa.Column("channel", sa.String(20), nullable=False, server_default="in_app"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_triggered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "metric IN ('failed_agent_runs', 'failed_syncs', 'pending_approvals', "
            "'error_log_events', 'token_usage')",
            name="ck_alert_rule_metric",
        ),
        sa.CheckConstraint("severity IN ('info', 'warning', 'critical')", name="ck_alert_rule_severity"),
        sa.CheckConstraint("channel IN ('in_app', 'email')", name="ck_alert_rule_channel"),
    )
    op.create_index("ix_alert_rules_org", "alert_rules", ["organization_id"])
    op.create_table(
        "beta_readiness_reports",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("summary_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("generated_by", sa.String(30), nullable=False, server_default="system"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_beta_readiness_reports_org", "beta_readiness_reports", ["organization_id"])
    op.create_index("ix_beta_readiness_reports_created", "beta_readiness_reports", ["created_at"])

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
    with op.batch_alter_table("notifications") as batch_op:
        batch_op.drop_constraint("ck_notification_type", type_="check")
        batch_op.create_check_constraint(
            "ck_notification_type",
            f"notification_type IN ({NOTIFICATION_TYPES_OLD})",
        )
    if _is_postgres():
        for table in TENANT_TABLES:
            op.execute(sa.text(f"DROP POLICY IF EXISTS tenant_isolation ON {table}"))
            op.execute(sa.text(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY"))
    for table in (
        "beta_readiness_reports",
        "alert_rules",
        "support_request_replies",
        "support_requests",
        "onboarding_progress",
    ):
        op.drop_table(table)
