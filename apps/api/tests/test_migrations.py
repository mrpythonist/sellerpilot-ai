"""Migration test: Alembic migrations apply cleanly to a fresh SQLite
database and downgrade cleanly. This does not prove a live Postgres
migration; the live Postgres round trip is run separately against a live PostgreSQL database.
"""

import os
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

from alembic import command
from alembic.config import Config


def test_migration_upgrade_and_downgrade(tmp_path):
    db_path = tmp_path / "migration-test.db"
    url = f"sqlite:///{db_path}"
    os.environ["DATABASE_URL"] = url
    alembic_cfg = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(alembic_cfg, "head")
    engine = create_engine(url)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    for expected in (
        "users",
        "organizations",
        "organization_memberships",
        "email_verification_tokens",
        "password_reset_tokens",
        "refresh_tokens",
        "stores",
        "plans",
        "audit_logs",
        "store_credentials",
        "integration_capabilities",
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
        "agents",
        "agent_configs",
        "agent_runs",
        "agent_run_steps",
        "agent_tool_calls",
        "decisions",
        "approvals",
        "execution_history",
        "permissions",
        "emergency_stops",
        "listing_drafts",
        "listing_quality_scores",
        "order_exceptions",
        "customers",
        "conversations",
        "customer_messages",
        "competitor_trackings",
        "competitor_snapshots",
        "support_templates",
        "automation_rules",
        "automation_events",
        "automation_settings",
        "workflow_runs",
        "workflow_steps",
        "purchase_orders",
        "purchase_order_items",
        "subscriptions",
        "invoices",
        "payment_attempts",
        "usage_records",
        "notifications",
        "notification_deliveries",
        "notification_preferences",
        "reports",
        "onboarding_progress",
        "support_requests",
        "support_request_replies",
        "alert_rules",
        "beta_readiness_reports",
        "forecasts",
        "advanced_alerts",
        "agent_plans",
        "optimization_suggestions",
        "supplier_switch_requests",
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
    ):
        assert expected in tables, f"missing table {expected}"
    with engine.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM plans")).scalar_one()
        assert count == 4
        names = {row[0] for row in conn.execute(text("SELECT name FROM plans"))}
        assert names == {"starter", "growth", "professional", "enterprise"}
        cap_count = conn.execute(text("SELECT COUNT(*) FROM integration_capabilities")).scalar_one()
        assert cap_count == 31, f"expected 31 capability rows, got {cap_count}"
        live_supported = conn.execute(
            text(
                "SELECT COUNT(*) FROM integration_capabilities "
                "WHERE provider IN ('shopify', 'ebay', 'amazon') AND support_status = 'supported'"
            )
        ).scalar_one()
        assert live_supported == 0, "live marketplace operations must not be seeded as supported"
        agent_count = conn.execute(text("SELECT COUNT(*) FROM agents")).scalar_one()
        assert agent_count == 8, f"expected 8 seeded agents, got {agent_count}"
        agent_names = {row[0] for row in conn.execute(text("SELECT name FROM agents"))}
        assert agent_names == {
            "product_research",
            "competitor_intelligence",
            "listing_optimization",
            "inventory_intelligence",
            "profit_intelligence",
            "supplier_intelligence",
            "customer_support",
            "order_operations",
        }
    command.downgrade(alembic_cfg, "0008")
    inspector = inspect(engine)
    remaining = set(inspector.get_table_names())
    assert "teams" not in remaining
    assert "custom_roles" not in remaining
    assert "ai_cost_budgets" not in remaining
    assert "production_readiness_reviews" not in remaining
    assert "forecasts" in remaining
    command.downgrade(alembic_cfg, "0007")
    inspector = inspect(engine)
    remaining = set(inspector.get_table_names())
    assert "forecasts" not in remaining
    assert "advanced_alerts" not in remaining
    assert "agent_plans" not in remaining
    assert "optimization_suggestions" not in remaining
    assert "supplier_switch_requests" not in remaining
    assert "beta_readiness_reports" in remaining
    command.downgrade(alembic_cfg, "0006")
    inspector = inspect(engine)
    remaining = set(inspector.get_table_names())
    assert "onboarding_progress" not in remaining
    assert "support_requests" not in remaining
    assert "support_request_replies" not in remaining
    assert "alert_rules" not in remaining
    assert "beta_readiness_reports" not in remaining
    assert "subscriptions" in remaining
    command.downgrade(alembic_cfg, "0005")
    inspector = inspect(engine)
    remaining = set(inspector.get_table_names())
    assert "subscriptions" not in remaining
    assert "invoices" not in remaining
    assert "payment_attempts" not in remaining
    assert "usage_records" not in remaining
    assert "notifications" not in remaining
    assert "notification_deliveries" not in remaining
    assert "notification_preferences" not in remaining
    assert "reports" not in remaining
    assert "workflow_runs" in remaining
    command.downgrade(alembic_cfg, "0003")
    inspector = inspect(engine)
    remaining = set(inspector.get_table_names())
    assert "agent_runs" not in remaining
    assert "listing_drafts" not in remaining
    assert "competitor_snapshots" not in remaining
    assert "workflow_runs" not in remaining
    assert "workflow_steps" not in remaining
    assert "purchase_orders" not in remaining
    assert "purchase_order_items" not in remaining
    assert "automation_rules" not in remaining
    assert "automation_events" not in remaining
    assert "automation_settings" not in remaining
    assert "profit_calculations" in remaining
    command.downgrade(alembic_cfg, "0002")
    inspector = inspect(engine)
    remaining = set(inspector.get_table_names())
    assert "product_variants" not in remaining
    assert "profit_calculations" not in remaining
    assert "inventory_alerts" not in remaining
    assert "products" in remaining
    command.downgrade(alembic_cfg, "0001")
    inspector = inspect(engine)
    remaining = set(inspector.get_table_names())
    assert "products" not in remaining
    assert "store_credentials" not in remaining
    assert "users" in remaining
    command.downgrade(alembic_cfg, "base")
    inspector = inspect(engine)
    assert "users" not in set(inspector.get_table_names())
