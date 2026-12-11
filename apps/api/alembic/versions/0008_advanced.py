"""Phase 8: advanced intelligence and dropshipping (v1.4, v1.4.1).

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-11

New tables: forecasts, advanced_alerts, agent_plans,
optimization_suggestions, supplier_switch_requests.

Row level security is enabled on the tenant scoped tables when the
database is PostgreSQL, following the pattern in 0001 to 0007. On
SQLite (tests) the RLS statements are skipped.

No live data is seeded. Forecasts are transparent statistics only:
the method and inputs are stored with every forecast, and a forecast
with too little stored history is stored as unavailable, never with
an invented number.
"""

import uuid

import sqlalchemy as sa

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "forecasts",
    "advanced_alerts",
    "agent_plans",
    "optimization_suggestions",
    "supplier_switch_requests",
)


def _is_postgres():
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "forecasts",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=True),
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id"), nullable=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("method", sa.String(40), nullable=False),
        sa.Column("horizon_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("inputs_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("forecast_value", sa.Float(), nullable=True),
        sa.Column("lower_bound", sa.Float(), nullable=True),
        sa.Column("upper_bound", sa.Float(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="available"),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("kind IN ('demand', 'inventory', 'trend')", name="ck_forecast_kind"),
        sa.CheckConstraint("status IN ('available', 'unavailable')", name="ck_forecast_status"),
        sa.CheckConstraint(
            "method IN ('moving_average', 'linear_trend', 'seasonal_naive')", name="ck_forecast_method"
        ),
    )
    op.create_index("ix_forecasts_org_product", "forecasts", ["organization_id", "product_id"])
    op.create_table(
        "advanced_alerts",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False, server_default="warning"),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("related_type", sa.String(30), nullable=True),
        sa.Column("related_id", sa.String(100), nullable=True),
        sa.Column("method", sa.String(40), nullable=True),
        sa.Column("inputs_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "kind IN ('opportunity', 'demand_spike', 'demand_drop', 'supplier_risk', "
            "'supplier_failure', 'return_pattern', 'competitor_change')",
            name="ck_advanced_alert_kind",
        ),
        sa.CheckConstraint("severity IN ('info', 'warning', 'critical')", name="ck_advanced_alert_severity"),
        sa.CheckConstraint("status IN ('open', 'acknowledged', 'resolved')", name="ck_advanced_alert_status"),
    )
    op.create_index("ix_advanced_alerts_org_status", "advanced_alerts", ["organization_id", "status"])
    op.create_table(
        "agent_plans",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("steps_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("output_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("created_by", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('draft', 'ready', 'running', 'waiting_approval', 'completed', 'failed', 'cancelled')",
            name="ck_agent_plan_status",
        ),
    )
    op.create_table(
        "optimization_suggestions",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("area", sa.String(20), nullable=False),
        sa.Column("suggestion", sa.Text(), nullable=False),
        sa.Column("evidence_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("area IN ('workflow', 'agent', 'rule', 'approval')", name="ck_optimization_area"),
        sa.CheckConstraint("status IN ('open', 'applied', 'dismissed')", name="ck_optimization_status"),
    )
    op.create_table(
        "supplier_switch_requests",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("from_supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id"), nullable=True),
        sa.Column("to_supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id"), nullable=False),
        sa.Column("from_supplier_product_id", sa.String(300), nullable=True),
        sa.Column("to_supplier_product_id", sa.String(300), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("decision_id", sa.Uuid(), sa.ForeignKey("decisions.id"), nullable=True),
        sa.Column("approval_id", sa.Uuid(), sa.ForeignKey("approvals.id"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("created_by", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'executed', 'failed')",
            name="ck_supplier_switch_status",
        ),
    )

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
        "supplier_switch_requests",
        "optimization_suggestions",
        "agent_plans",
        "advanced_alerts",
        "forecasts",
    ):
        op.drop_table(table)
