"""Phase 3: product, profit, inventory and supplier intelligence.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-10

New tables: product_variants, product_images, product_history,
product_reviews, research_runs, product_research_results,
product_rankings, product_watchlists, fee_rules, tax_configs,
currency_rates, profit_calculations, profit_scenarios,
inventory_alerts, reorder_recommendations, supplier_alerts,
supplier_reliability_scores.

No fee rate is seeded: the seller configures fee rules, or supplies
explicit fees per calculation. No live marketplace data is seeded.
Row level security is enabled on the tenant scoped tables when the
database is PostgreSQL, following the pattern in 0001 and 0002. On
SQLite (tests) the RLS statements are skipped.
"""
import uuid

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "product_variants",
    "product_images",
    "product_history",
    "product_reviews",
    "research_runs",
    "product_research_results",
    "product_rankings",
    "product_watchlists",
    "fee_rules",
    "tax_configs",
    "currency_rates",
    "profit_calculations",
    "profit_scenarios",
    "inventory_alerts",
    "reorder_recommendations",
    "supplier_alerts",
    "supplier_reliability_scores",
)


def _is_postgres():
    return op.get_bind().dialect.name == "postgresql"


def _org_columns():
    return [
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    ]


def upgrade() -> None:
    # The reviews CSV import type (v0.7) was missing from the import
    # type check constraint added in 0002. Batch mode keeps this
    # working on SQLite as well as PostgreSQL.
    with op.batch_alter_table("csv_imports") as batch_op:
        batch_op.drop_constraint("ck_csv_import_type", type_="check")
        batch_op.create_check_constraint(
            "ck_csv_import_type",
            "import_type IN ('supplier_catalog', 'supplier_prices', 'supplier_availability', 'products', 'inventory', 'reviews')",
        )

    op.create_table(
        "product_variants",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("sku", sa.String(200), nullable=True),
        sa.Column("name", sa.String(500), nullable=False),
        sa.Column("gtin", sa.String(50), nullable=True),
        sa.Column("upc", sa.String(50), nullable=True),
        sa.Column("ean", sa.String(50), nullable=True),
        sa.Column("attributes_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("price_minor", sa.Integer(), nullable=True),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("image_url", sa.String(1000), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("product_id", "sku", name="uq_variant_product_sku"),
        sa.CheckConstraint("status IN ('active', 'inactive')", name="ck_variant_status"),
    )
    op.create_index("ix_product_variants_org", "product_variants", ["organization_id"])
    op.create_index("ix_product_variants_product", "product_variants", ["product_id"])

    op.create_table(
        "product_images",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("variant_id", sa.Uuid(), sa.ForeignKey("product_variants.id"), nullable=True),
        sa.Column("url", sa.String(1000), nullable=True),
        sa.Column("file_name", sa.String(300), nullable=True),
        sa.Column("average_hash", sa.String(16), nullable=True),
        sa.Column("content_hash", sa.String(64), nullable=True),
        sa.Column("source", sa.String(30), nullable=False, server_default="url"),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_product_images_org", "product_images", ["organization_id"])
    op.create_index("ix_product_images_product", "product_images", ["product_id", "position"])

    op.create_table(
        "product_history",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("field_name", sa.String(100), nullable=False),
        sa.Column("old_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
        sa.Column("source", sa.String(30), nullable=False, server_default="api"),
        sa.Column("reference_id", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_product_history_org", "product_history", ["organization_id"])
    op.create_index("ix_product_history_product", "product_history", ["product_id"])
    op.create_index("ix_product_history_created", "product_history", ["created_at"])

    op.create_table(
        "product_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("source", sa.String(100), nullable=False, server_default="csv"),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(500), nullable=True),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("reviewer", sa.String(200), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_review_rating"),
    )
    op.create_index("ix_product_reviews_org", "product_reviews", ["organization_id"])
    op.create_index("ix_product_reviews_product", "product_reviews", ["product_id"])

    op.create_table(
        "research_runs",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("trigger", sa.String(30), nullable=False, server_default="manual"),
        sa.Column("scope_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
        sa.Column("results_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('queued', 'running', 'completed', 'failed')", name="ck_research_run_status"),
    )
    op.create_index("ix_research_runs_org", "research_runs", ["organization_id"])

    op.create_table(
        "product_research_results",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("research_run_id", sa.Uuid(), sa.ForeignKey("research_runs.id"), nullable=True),
        sa.Column("demand_score", sa.Float(), nullable=True),
        sa.Column("sales_velocity", sa.Float(), nullable=True),
        sa.Column("trend_momentum", sa.Float(), nullable=True),
        sa.Column("competition_score", sa.Float(), nullable=True),
        sa.Column("supplier_match_score", sa.Float(), nullable=True),
        sa.Column("profitability_score", sa.Float(), nullable=True),
        sa.Column("risk_score", sa.Float(), nullable=True),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("total_score", sa.Float(), nullable=True),
        sa.Column("data_sources_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("missing_data_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("dimension_scores_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("evidence_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_research_results_org", "product_research_results", ["organization_id"])
    op.create_index("ix_research_results_product", "product_research_results", ["product_id"])
    op.create_index("ix_research_results_run", "product_research_results", ["research_run_id"])

    op.create_table(
        "product_rankings",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("research_run_id", sa.Uuid(), sa.ForeignKey("research_runs.id"), nullable=True),
        sa.Column("research_result_id", sa.Uuid(), sa.ForeignKey("product_research_results.id"), nullable=True),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("total_score", sa.Float(), nullable=True),
        sa.Column("dimension_scores_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_product_rankings_org", "product_rankings", ["organization_id"])
    op.create_index("ix_product_rankings_run", "product_rankings", ["research_run_id"])

    op.create_table(
        "product_watchlists",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "product_id", name="uq_watchlist_org_product"),
    )
    op.create_index("ix_watchlists_org", "product_watchlists", ["organization_id"])

    op.create_table(
        "fee_rules",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("fee_type", sa.String(20), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("percent_bps", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("flat_minor", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("category", sa.String(200), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("fee_type IN ('marketplace', 'payment')", name="ck_fee_rule_type"),
        sa.CheckConstraint("percent_bps BETWEEN 0 AND 10000", name="ck_fee_rule_bps"),
    )
    op.create_index("ix_fee_rules_org", "fee_rules", ["organization_id"])

    op.create_table(
        "tax_configs",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("rate_bps", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("applies_to", sa.String(30), nullable=False, server_default="selling_price"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", name="uq_tax_config_org"),
        sa.CheckConstraint("rate_bps BETWEEN 0 AND 10000", name="ck_tax_rate_bps"),
    )
    op.create_index("ix_tax_configs_org", "tax_configs", ["organization_id"])

    op.create_table(
        "currency_rates",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("from_currency", sa.String(3), nullable=False),
        sa.Column("to_currency", sa.String(3), nullable=False),
        sa.Column("rate", sa.String(50), nullable=False),
        sa.Column("source", sa.String(50), nullable=False, server_default="manual"),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "from_currency", "to_currency", name="uq_currency_rate"),
    )
    op.create_index("ix_currency_rates_org", "currency_rates", ["organization_id"])

    op.create_table(
        "profit_calculations",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=True),
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id"), nullable=True),
        sa.Column("selling_price_minor", sa.Integer(), nullable=False),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("inputs_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("assumptions_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("formula_version", sa.String(20), nullable=False, server_default="1"),
        sa.Column("gross_profit_minor", sa.Integer(), nullable=False),
        sa.Column("net_contribution_minor", sa.Integer(), nullable=False),
        sa.Column("total_cost_minor", sa.Integer(), nullable=False),
        sa.Column("margin_bps", sa.Integer(), nullable=True),
        sa.Column("roi_bps", sa.Integer(), nullable=True),
        sa.Column("break_even_price_minor", sa.Integer(), nullable=True),
        sa.Column("minimum_selling_price_minor", sa.Integer(), nullable=True),
        sa.Column("calculated_by", sa.String(20), nullable=False, server_default="user"),
        sa.Column("calculated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_profit_calculations_org", "profit_calculations", ["organization_id"])
    op.create_index("ix_profit_calculations_product", "profit_calculations", ["product_id"])

    op.create_table(
        "profit_scenarios",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("profit_calculation_id", sa.Uuid(), sa.ForeignKey("profit_calculations.id"), nullable=True),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("inputs_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("result_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_profit_scenarios_org", "profit_scenarios", ["organization_id"])
    op.create_index("ix_profit_scenarios_product", "profit_scenarios", ["product_id"])

    op.create_table(
        "inventory_alerts",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=True),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("variant_id", sa.Uuid(), sa.ForeignKey("product_variants.id"), nullable=True),
        sa.Column("alert_type", sa.String(30), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False, server_default="warning"),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("quantity_on_hand", sa.Integer(), nullable=True),
        sa.Column("days_of_inventory", sa.Float(), nullable=True),
        sa.Column("threshold_value", sa.String(100), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("alert_type IN ('stockout', 'overstock', 'discrepancy')", name="ck_inventory_alert_type"),
        sa.CheckConstraint("status IN ('open', 'acknowledged', 'resolved')", name="ck_inventory_alert_status"),
        sa.CheckConstraint("severity IN ('info', 'warning', 'critical')", name="ck_inventory_alert_severity"),
    )
    op.create_index("ix_inventory_alerts_org", "inventory_alerts", ["organization_id"])
    op.create_index("ix_inventory_alerts_product", "inventory_alerts", ["product_id"])

    op.create_table(
        "reorder_recommendations",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=True),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id"), nullable=True),
        sa.Column("recommended_quantity", sa.Integer(), nullable=False),
        sa.Column("velocity_per_day", sa.Float(), nullable=True),
        sa.Column("days_of_inventory", sa.Float(), nullable=True),
        sa.Column("lead_time_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("safety_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('open', 'ordered', 'dismissed')", name="ck_reorder_status"),
    )
    op.create_index("ix_reorder_org", "reorder_recommendations", ["organization_id"])
    op.create_index("ix_reorder_product", "reorder_recommendations", ["product_id"])

    op.create_table(
        "supplier_alerts",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id"), nullable=False),
        sa.Column("supplier_product_id", sa.String(300), nullable=False),
        sa.Column("alert_type", sa.String(30), nullable=False),
        sa.Column("old_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "alert_type IN ('price_increase', 'price_decrease', 'stock_out', 'stock_restored', 'shipping_change', 'discontinued_candidate')",
            name="ck_supplier_alert_type",
        ),
        sa.CheckConstraint("status IN ('open', 'acknowledged', 'resolved')", name="ck_supplier_alert_status"),
    )
    op.create_index("ix_supplier_alerts_org", "supplier_alerts", ["organization_id"])
    op.create_index("ix_supplier_alerts_supplier", "supplier_alerts", ["supplier_id"])

    op.create_table(
        "supplier_reliability_scores",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id"), nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("components_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("reason", sa.String(100), nullable=True),
        sa.Column("records_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("calculated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_supplier_reliability_org", "supplier_reliability_scores", ["organization_id"])
    op.create_index("ix_supplier_reliability_supplier", "supplier_reliability_scores", ["supplier_id"])

    if _is_postgres():
        for table in TENANT_TABLES:
            op.execute(sa.text(f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY'))
            op.execute(
                sa.text(
                    f"CREATE POLICY tenant_isolation ON {table} USING "
                    f"(organization_id::text = current_setting('app.organization_id', true) "
                    f"OR current_setting('app.organization_id', true) = 'system') "
                    f"WITH CHECK "
                    f"(organization_id::text = current_setting('app.organization_id', true) "
                    f"OR current_setting('app.organization_id', true) = 'system')"
                )
            )


def downgrade() -> None:
    with op.batch_alter_table("csv_imports") as batch_op:
        batch_op.drop_constraint("ck_csv_import_type", type_="check")
        batch_op.create_check_constraint(
            "ck_csv_import_type",
            "import_type IN ('supplier_catalog', 'supplier_prices', 'supplier_availability', 'products', 'inventory')",
        )
    if _is_postgres():
        for table in TENANT_TABLES:
            op.execute(sa.text(f"DROP POLICY IF EXISTS tenant_isolation ON {table}"))
            op.execute(sa.text(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY"))
    for table in reversed(TENANT_TABLES):
        op.drop_table(table)
