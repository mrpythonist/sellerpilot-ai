"""Phase 4: AI agent workforce (v1.0 to v1.0.5).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-10

New tables: agents, agent_configs, agent_runs, agent_run_steps,
agent_tool_calls, decisions, approvals, execution_history,
permissions, emergency_stops, listing_drafts,
listing_quality_scores, order_exceptions, customers,
conversations, customer_messages, competitor_trackings,
competitor_snapshots, support_templates.

The agents table is seeded with the eight registered agents from
app/agents/registry.py. agent_id in agent_configs, agent_runs and
permissions stores the registered agent name, not the agents.id
UUID; see docs/decisions/0008-agent-orchestration.md.

No live model, marketplace, or customer data is seeded. Row level
security is enabled on the tenant scoped tables when the database
is PostgreSQL, following the pattern in 0001 to 0003. On SQLite
(tests) the RLS statements are skipped. customer_messages has no
organization_id column (its tenant scope is its conversation), so
it has no RLS policy of its own.
"""
import uuid

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "agent_configs",
    "agent_runs",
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
    "competitor_trackings",
    "competitor_snapshots",
    "support_templates",
)

AGENT_SEED = (
    ("product_research", "Observe and Recommend. Discovers and ranks products from stored evidence."),
    ("competitor_intelligence", "Observe and Recommend. Monitors configured competitor listings from permitted data."),
    ("listing_optimization", "Draft. Prepares listing improvements as drafts; publishing requires approval."),
    ("inventory_intelligence", "Observe and Recommend. Deterministic inventory analysis from Phase 3."),
    ("profit_intelligence", "Observe. Deterministic profit calculation from Phase 3, never a language model."),
    ("supplier_intelligence", "Observe and Recommend. Deterministic supplier analysis from Phase 3."),
    ("customer_support", "Draft. Drafts replies; sending requires approval except inside a narrow policy."),
    ("order_operations", "Observe and Recommend. Detects order exceptions; executing a resolution requires approval."),
)

DEFAULT_PERMISSIONS = {
    "product_research": "recommend",
    "competitor_intelligence": "recommend",
    "listing_optimization": "draft",
    "inventory_intelligence": "recommend",
    "profit_intelligence": "observe",
    "supplier_intelligence": "recommend",
    "customer_support": "draft",
    "order_operations": "recommend",
}


def _is_postgres():
    return op.get_bind().dialect.name == "postgresql"


def _cols(org=True):
    cols = [sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4)]
    if org:
        cols.append(sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False))
    cols.append(sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    return cols


def upgrade() -> None:
    op.create_table(
        "agents",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("version", sa.String(20), nullable=False, server_default="1.0.0"),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("default_permission", sa.String(20), nullable=False, server_default="observe"),
        sa.Column("config_schema_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_agents_name", "agents", ["name"])

    op.create_table(
        "agent_configs",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("agent_id", sa.String(100), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("permission_level", sa.String(20), nullable=False, server_default="observe"),
        sa.Column("schedule", sa.String(100), nullable=True),
        sa.Column("model", sa.String(100), nullable=False, server_default="stub"),
        sa.Column("token_budget", sa.Integer(), nullable=False, server_default="10000"),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="300"),
        sa.Column("retry_limit", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("settings_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "agent_id", name="uq_agent_config_org_agent"),
    )
    op.create_index("ix_agent_configs_org", "agent_configs", ["organization_id"])

    op.create_table(
        "agent_runs",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("agent_id", sa.String(100), nullable=False),
        sa.Column("trigger", sa.String(30), nullable=False, server_default="manual"),
        sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
        sa.Column("correlation_id", sa.String(100), nullable=False, server_default=""),
        sa.Column("input_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("output_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("tokens_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(100), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'waiting_approval', 'completed', 'failed', 'cancelled', 'timed_out')",
            name="ck_agent_run_status",
        ),
        sa.CheckConstraint(
            "trigger IN ('schedule', 'webhook', 'event', 'manual', 'agent_handoff')",
            name="ck_agent_run_trigger",
        ),
    )
    op.create_index("ix_agent_runs_org", "agent_runs", ["organization_id"])
    op.create_index("ix_agent_runs_agent", "agent_runs", ["agent_id"])
    op.create_index("ix_agent_runs_org_agent_started", "agent_runs", ["organization_id", "agent_id", "created_at"])

    op.create_table(
        "agent_run_steps",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("agent_run_id", sa.Uuid(), sa.ForeignKey("agent_runs.id"), nullable=False),
        sa.Column("step_name", sa.String(100), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="completed"),
        sa.Column("input_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("output_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_agent_run_steps_run", "agent_run_steps", ["agent_run_id"])

    op.create_table(
        "agent_tool_calls",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("agent_run_id", sa.Uuid(), sa.ForeignKey("agent_runs.id"), nullable=False),
        sa.Column("step_id", sa.Uuid(), sa.ForeignKey("agent_run_steps.id"), nullable=True),
        sa.Column("tool_name", sa.String(100), nullable=False),
        sa.Column("input_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("output_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("tokens_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_agent_tool_calls_run", "agent_tool_calls", ["agent_run_id"])

    op.create_table(
        "decisions",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("agent_run_id", sa.Uuid(), sa.ForeignKey("agent_runs.id"), nullable=True),
        sa.Column("trigger", sa.String(30), nullable=False, server_default="manual"),
        sa.Column("evidence_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("data_sources_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("analysis", sa.Text(), nullable=False, server_default=""),
        sa.Column("recommendation", sa.Text(), nullable=False, server_default=""),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("confidence_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("estimated_financial_impact_minor", sa.Integer(), nullable=True),
        sa.Column("financial_impact_calculable", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("risk_assessment", sa.Text(), nullable=False, server_default=""),
        sa.Column("required_permission", sa.String(20), nullable=False, server_default="observe"),
        sa.Column("execution_status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("verification_result", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "execution_status IN ('pending', 'approved', 'rejected', 'executed', 'failed', 'verified', 'unverified')",
            name="ck_decision_execution_status",
        ),
    )
    op.create_index("ix_decisions_org", "decisions", ["organization_id"])
    op.create_index("ix_decisions_run", "decisions", ["agent_run_id"])

    op.create_table(
        "approvals",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("agent_run_id", sa.Uuid(), sa.ForeignKey("agent_runs.id"), nullable=True),
        sa.Column("decision_id", sa.Uuid(), sa.ForeignKey("decisions.id"), nullable=True),
        sa.Column("action_type", sa.String(30), nullable=False),
        sa.Column("action_payload_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("requested_by", sa.String(100), nullable=False, server_default="agent"),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("decided_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired', 'cancelled')", name="ck_approval_status"
        ),
        sa.CheckConstraint(
            "action_type IN ('listing_publish', 'message_send', 'refund', 'cancellation', 'purchase', "
            "'price_change', 'supplier_switch', 'other')",
            name="ck_approval_action_type",
        ),
    )
    op.create_index("ix_approvals_org", "approvals", ["organization_id"])
    op.create_index("ix_approvals_org_status", "approvals", ["organization_id", "status"])

    op.create_table(
        "execution_history",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("agent_run_id", sa.Uuid(), sa.ForeignKey("agent_runs.id"), nullable=True),
        sa.Column("decision_id", sa.Uuid(), sa.ForeignKey("decisions.id"), nullable=True),
        sa.Column("approval_id", sa.Uuid(), sa.ForeignKey("approvals.id"), nullable=True),
        sa.Column("action_type", sa.String(30), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("result_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_execution_history_org", "execution_history", ["organization_id"])

    op.create_table(
        "permissions",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("agent_id", sa.String(100), nullable=False),
        sa.Column("store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=True),
        sa.Column("action_type", sa.String(30), nullable=False),
        sa.Column("permission_level", sa.String(20), nullable=False, server_default="observe"),
        sa.Column("spending_limit_minor", sa.Integer(), nullable=True),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("requires_approval", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "permission_level IN ('observe', 'recommend', 'draft', 'approve', 'execute')",
            name="ck_permission_level",
        ),
    )
    op.create_index("ix_permissions_org", "permissions", ["organization_id"])

    op.create_table(
        "emergency_stops",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("activated_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deactivated_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_emergency_stops_org", "emergency_stops", ["organization_id"])

    op.create_table(
        "listing_drafts",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("listing_id", sa.Uuid(), sa.ForeignKey("listings.id"), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("agent_run_id", sa.Uuid(), sa.ForeignKey("agent_runs.id"), nullable=True),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("keywords_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("attributes_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("approved_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("publish_result", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('draft', 'pending_approval', 'approved', 'rejected', 'published', 'publish_failed')",
            name="ck_listing_draft_status",
        ),
    )
    op.create_index("ix_listing_drafts_org", "listing_drafts", ["organization_id"])
    op.create_index("ix_listing_drafts_listing", "listing_drafts", ["listing_id"])

    op.create_table(
        "listing_quality_scores",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("listing_id", sa.Uuid(), sa.ForeignKey("listings.id"), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completeness_score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("issues_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("calculated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_listing_quality_org", "listing_quality_scores", ["organization_id"])
    op.create_index("ix_listing_quality_listing", "listing_quality_scores", ["listing_id"])

    op.create_table(
        "order_exceptions",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("order_id", sa.Uuid(), sa.ForeignKey("orders.id"), nullable=False),
        sa.Column("exception_type", sa.String(30), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False, server_default="warning"),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("details_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "exception_type IN ('payment_issue', 'fulfillment_delay', 'tracking_issue', 'late_delivery_risk', "
            "'supplier_stock_issue', 'cancellation_request', 'failed_fulfillment')",
            name="ck_order_exception_type",
        ),
        sa.CheckConstraint(
            "status IN ('open', 'in_progress', 'resolved', 'closed_unresolved')", name="ck_order_exception_status"
        ),
        sa.CheckConstraint("severity IN ('info', 'warning', 'critical')", name="ck_order_exception_severity"),
    )
    op.create_index("ix_order_exceptions_org", "order_exceptions", ["organization_id"])
    op.create_index("ix_order_exceptions_order", "order_exceptions", ["order_id"])

    op.create_table(
        "customers",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("provider_customer_id", sa.String(300), nullable=False),
        sa.Column("name", sa.String(200), nullable=True),
        sa.Column("email", sa.String(320), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("store_id", "provider_customer_id", name="uq_customer_store_provider"),
    )
    op.create_index("ix_customers_org", "customers", ["organization_id"])

    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=True),
        sa.Column("customer_id", sa.Uuid(), sa.ForeignKey("customers.id"), nullable=True),
        sa.Column("order_id", sa.Uuid(), sa.ForeignKey("orders.id"), nullable=True),
        sa.Column("provider_conversation_id", sa.String(300), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('open', 'waiting_seller', 'waiting_customer', 'resolved', 'escalated')",
            name="ck_conversation_status",
        ),
    )
    op.create_index("ix_conversations_org", "conversations", ["organization_id"])

    op.create_table(
        "customer_messages",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("conversation_id", sa.Uuid(), sa.ForeignKey("conversations.id"), nullable=False),
        sa.Column("direction", sa.String(20), nullable=False),
        sa.Column("sender", sa.String(200), nullable=False, server_default=""),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("classification", sa.String(20), nullable=False, server_default="unclassified"),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("direction IN ('inbound', 'outbound')", name="ck_customer_message_direction"),
        sa.CheckConstraint(
            "classification IN ('question', 'shipping', 'return', 'refund', 'complaint', 'dispute', 'other', "
            "'unclassified')",
            name="ck_customer_message_classification",
        ),
    )
    op.create_index("ix_customer_messages_conversation", "customer_messages", ["conversation_id"])

    op.create_table(
        "competitor_trackings",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=True),
        sa.Column("competitor_store_id", sa.Uuid(), sa.ForeignKey("stores.id"), nullable=True),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("provider_listing_id", sa.String(300), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "organization_id", "product_id", "provider", "provider_listing_id", name="uq_competitor_tracking"
        ),
    )
    op.create_index("ix_competitor_trackings_org", "competitor_trackings", ["organization_id"])

    op.create_table(
        "competitor_snapshots",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("tracking_id", sa.Uuid(), sa.ForeignKey("competitor_trackings.id"), nullable=False),
        sa.Column("title", sa.String(500), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("price_minor", sa.Integer(), nullable=True),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("quantity", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="unknown"),
        sa.Column("review_count", sa.Integer(), nullable=True),
        sa.Column("average_rating", sa.Float(), nullable=True),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_competitor_snapshots_org", "competitor_snapshots", ["organization_id"])
    op.create_index("ix_competitor_snapshots_tracking", "competitor_snapshots", ["tracking_id"])

    op.create_table(
        "support_templates",
        sa.Column("id", sa.Uuid(), primary_key=True, default=uuid.uuid4),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("category", sa.String(30), nullable=False, server_default="question"),
        sa.Column("body_template", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "name", name="uq_support_template_org_name"),
    )
    op.create_index("ix_support_templates_org", "support_templates", ["organization_id"])

    agents_table = sa.table(
        "agents",
        sa.column("id", sa.Uuid()),
        sa.column("name", sa.String(100)),
        sa.column("version", sa.String(20)),
        sa.column("description", sa.Text()),
        sa.column("default_permission", sa.String(20)),
        sa.column("config_schema_json", sa.JSON()),
    )
    op.bulk_insert(
        agents_table,
        [
            {
                "id": uuid.uuid4(),
                "name": name,
                "version": "1.0.0",
                "description": description,
                "default_permission": DEFAULT_PERMISSIONS[name],
                "config_schema_json": {
                    "enabled": True,
                    "permission_level": DEFAULT_PERMISSIONS[name],
                    "schedule": None,
                    "model": "stub",
                    "token_budget": 10000,
                    "timeout_seconds": 300,
                    "retry_limit": 2,
                },
            }
            for name, description in AGENT_SEED
        ],
    )

    if _is_postgres():
        for table in TENANT_TABLES:
            op.execute(sa.text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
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
    if _is_postgres():
        for table in TENANT_TABLES:
            op.execute(sa.text(f"DROP POLICY IF EXISTS tenant_isolation ON {table}"))
            op.execute(sa.text(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY"))
    for table in (
        "support_templates",
        "competitor_snapshots",
        "competitor_trackings",
        "customer_messages",
        "conversations",
        "customers",
        "order_exceptions",
        "listing_quality_scores",
        "listing_drafts",
        "emergency_stops",
        "permissions",
        "execution_history",
        "approvals",
        "decisions",
        "agent_tool_calls",
        "agent_run_steps",
        "agent_runs",
        "agent_configs",
        "agents",
    ):
        op.drop_table(table)
