"""Phase 5: automation and decision engine (v1.1, v1.1.1, v1.1.2).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-11

New tables: automation_rules, automation_events, automation_settings,
workflow_runs, workflow_steps, purchase_orders, purchase_order_items.

Row level security is enabled on the tenant scoped tables when the
database is PostgreSQL, following the pattern in 0001 to 0004. On
SQLite (tests) the RLS statements are skipped. workflow_steps and
purchase_order_items have no organization_id column (their tenant
scope is their parent row), so they have no RLS policy of their own.

No live data is seeded. Automation settings default to enabled with
an auto-execute limit of zero, which means nothing executes without
a human approval.
"""

import uuid

import sqlalchemy as sa

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "automation_rules",
    "automation_events",
    "automation_settings",
    "workflow_runs",
    "purchase_orders",
)


def _is_postgres():
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "automation_rules",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("trigger_type", sa.String(40), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("condition_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("action_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "trigger_type in ('supplier_price_change', 'stock_threshold', 'listing_quality', "
            "'competitor_price_change', 'order_exception', 'schedule')",
            name="ck_automation_rule_trigger",
        ),
        sa.CheckConstraint("priority >= 0 and priority <= 100", name="ck_automation_rule_priority"),
        sa.UniqueConstraint("organization_id", "name", name="uq_automation_rule_org_name"),
    )
    op.create_index("ix_automation_rules_org", "automation_rules", ["organization_id"])

    op.create_table(
        "automation_events",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("source_type", sa.String(40), nullable=False, server_default="manual"),
        sa.Column("source_id", sa.String(200), nullable=True),
        sa.Column("payload_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("dedupe_key", sa.String(300), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status in ('pending', 'processed', 'failed', 'skipped')", name="ck_automation_event_status"
        ),
        sa.UniqueConstraint("organization_id", "dedupe_key", name="uq_automation_event_org_dedupe"),
    )
    op.create_index("ix_automation_events_org", "automation_events", ["organization_id"])

    op.create_table(
        "automation_settings",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("auto_execute_limit_minor", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("notify_on_decision", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", name="uq_automation_settings_org"),
    )
    op.create_index("ix_automation_settings_org", "automation_settings", ["organization_id"])

    op.create_table(
        "workflow_runs",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("workflow_name", sa.String(60), nullable=False),
        sa.Column("trigger", sa.String(40), nullable=False, server_default="manual"),
        sa.Column("status", sa.String(20), nullable=False, server_default="running"),
        sa.Column("correlation_id", sa.String(64), nullable=False),
        sa.Column("event_id", sa.Uuid(), sa.ForeignKey("automation_events.id"), nullable=True),
        sa.Column("input_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("output_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("decision_id", sa.Uuid(), sa.ForeignKey("decisions.id"), nullable=True),
        sa.Column("error_code", sa.String(60), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status in ('running', 'waiting_approval', 'completed', 'failed', 'rejected', 'cancelled')",
            name="ck_workflow_run_status",
        ),
    )
    op.create_index("ix_workflow_runs_org", "workflow_runs", ["organization_id"])
    op.create_index("ix_workflow_runs_correlation", "workflow_runs", ["correlation_id"])

    op.create_table(
        "workflow_steps",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("workflow_run_id", sa.Uuid(), sa.ForeignKey("workflow_runs.id"), nullable=False),
        sa.Column("step_name", sa.String(60), nullable=False),
        sa.Column("agent_name", sa.String(60), nullable=True),
        sa.Column("agent_run_id", sa.Uuid(), sa.ForeignKey("agent_runs.id"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("input_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("output_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status in ('pending', 'running', 'completed', 'waiting_approval', 'failed', 'skipped')",
            name="ck_workflow_step_status",
        ),
    )
    op.create_index("ix_workflow_steps_run", "workflow_steps", ["workflow_run_id"])

    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id"), nullable=False),
        sa.Column("store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("total_minor", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("approval_id", sa.Uuid(), sa.ForeignKey("approvals.id"), nullable=True),
        sa.Column("decision_id", sa.Uuid(), sa.ForeignKey("decisions.id"), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status in ('draft', 'pending_approval', 'approved', 'ordered', 'received', 'cancelled')",
            name="ck_purchase_order_status",
        ),
    )
    op.create_index("ix_purchase_orders_org", "purchase_orders", ["organization_id"])
    op.create_index("ix_purchase_orders_supplier", "purchase_orders", ["supplier_id"])

    op.create_table(
        "purchase_order_items",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("purchase_order_id", sa.Uuid(), sa.ForeignKey("purchase_orders.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("variant_id", sa.Uuid(), sa.ForeignKey("product_variants.id"), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_cost_minor", sa.Integer(), nullable=False),
        sa.Column("total_minor", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_purchase_order_items_po", "purchase_order_items", ["purchase_order_id"])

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
        "purchase_order_items",
        "purchase_orders",
        "workflow_steps",
        "workflow_runs",
        "automation_settings",
        "automation_events",
        "automation_rules",
    ):
        op.drop_table(table)
