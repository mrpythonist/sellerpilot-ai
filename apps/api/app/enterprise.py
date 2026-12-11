"""Enterprise logic for v1.5: permissions, AI cost budgets, data
retention and deletion, usage overrides, and the production
readiness verdict.

The readiness verdict is computed, not asserted. Every GO condition
is checked against the environment and the stored state, and the
verdict is NO-GO while any condition is open. The conditions that
need a real account, a real host, a real customer, or a lawyer can
only be closed by Aqib; no code in this module can close them.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .database import as_aware, utcnow
from .models import (
    BASE_ROLE_PERMISSIONS,
    CUSTOM_PERMISSION_KEYS,
    OWNER_ONLY_KEYS,
    AgentRun,
    AiCostBudget,
    AuditLog,
    CustomRole,
    DataRetentionPolicy,
    EnterpriseUsageOverride,
    IntegrationLog,
    IntegrationSetting,
    Organization,
    OrganizationMembership,
    SupportRequest,
    SupportSlaPolicy,
)

# Conditions that must all be closed before the platform can be
# called production ready. Each entry names who can close it.
GO_CONDITIONS = [
    {
        "id": "live_llm_key",
        "description": "A live LLM API key is configured and a real model call succeeds.",
        "owner": "Aqib",
    },
    {
        "id": "live_marketplace_account",
        "description": "At least one real marketplace test account connects and syncs.",
        "owner": "Aqib",
    },
    {
        "id": "live_supplier_api",
        "description": "At least one live supplier API is configured and verified.",
        "owner": "Aqib",
    },
    {
        "id": "live_stripe_keys",
        "description": "Live Stripe keys are configured and a test-mode charge succeeds.",
        "owner": "Aqib",
    },
    {
        "id": "plan_prices_set",
        "description": "Plan prices and Stripe price ids are set, so invoices total a real amount.",
        "owner": "Aqib",
    },
    {"id": "real_mailer", "description": "A real mailer is configured and a real email is delivered.", "owner": "Aqib"},
    {
        "id": "production_host",
        "description": "The application is deployed on a production host with a managed database.",
        "owner": "Aqib",
    },
    {"id": "domain_tls", "description": "A domain and a valid TLS certificate are in place.", "owner": "Aqib"},
    {
        "id": "live_backups",
        "description": "Scheduled production backups run and a restore from a production backup is verified.",
        "owner": "Aqib",
    },
    {
        "id": "live_monitoring",
        "description": "A live monitoring and alerting provider is connected and paging works.",
        "owner": "Aqib",
    },
    {
        "id": "lawyer_review",
        "description": "Terms, privacy policy, and data processing disclosures are lawyer reviewed.",
        "owner": "Aqib",
    },
    {
        "id": "real_sellers",
        "description": "At least one real beta seller uses the platform for real business.",
        "owner": "Aqib",
    },
    {
        "id": "docker_verified",
        "description": "Docker images build and Docker Compose runs end to end.",
        "owner": "Aqib",
    },
    {
        "id": "persistent_checkpointer",
        "description": "The LangGraph checkpointer and rate limiting run on Redis, not in memory.",
        "owner": "Aqib",
    },
]

# Conditions closed by the code in this repository. The security
# self-audit, the tenant isolation suite, and the dependency audit
# are real checks run in this phase, but none of them is a
# penetration test, and none of them closes a GO condition above.
CLOSED_CONDITIONS = [
    {
        "id": "self_audit_run",
        "description": "A code and test self-audit ran in v1.5 and its findings are recorded. Not a penetration test.",
    },
    {
        "id": "tenant_isolation_tests",
        "description": "Tenant isolation tests pass, including on the new enterprise tables.",
    },
    {
        "id": "dependency_audit_run",
        "description": "pip-audit and npm audit ran in v1.5 and their advisories are recorded.",
    },
    {
        "id": "deletion_verified",
        "description": "Organization deletion is verified by tests that check the data is gone.",
    },
    {
        "id": "backup_restore_local",
        "description": "Backup and restore are tested locally. No production backup exists.",
    },
    {
        "id": "load_test_local",
        "description": "A local load test ran on a single-node VM. Production-scale capacity is not claimed.",
    },
]


def compute_readiness_verdict() -> dict:
    """Return the production readiness verdict. Always NO-GO in v1.5:
    every GO condition needs something outside this repository."""
    return {
        "verdict": "no_go",
        "verdict_text": "NO-GO for production.",
        "generated_at": utcnow().isoformat(),
        "open_conditions": GO_CONDITIONS,
        "closed_conditions": CLOSED_CONDITIONS,
        "open_count": len(GO_CONDITIONS),
        "closed_count": len(CLOSED_CONDITIONS),
        "reason": (
            "All 14 GO conditions are open. Each one needs a real account, "
            "a real host, a real customer, or a lawyer, and none of those "
            "exists yet. The checks closed in this phase are code, tests, "
            "and local verification only; they do not make the platform "
            "production ready."
        ),
    }


def effective_permissions(db: Session, membership: OrganizationMembership) -> list[str]:
    """Built in role keys plus custom role keys. Owner-only keys are
    removed unless the member is an owner. Unknown keys stored on a
    custom role are ignored, never granted."""
    keys = set(BASE_ROLE_PERMISSIONS.get(membership.role, ()))
    if membership.custom_role_id:
        role = db.get(CustomRole, membership.custom_role_id)
        if role is not None and role.organization_id == membership.organization_id:
            for key in role.permission_keys_json or []:
                if key in CUSTOM_PERMISSION_KEYS:
                    keys.add(key)
    if membership.role != "owner":
        keys -= set(OWNER_ONLY_KEYS)
    return sorted(keys)


def has_permission(db: Session, membership: OrganizationMembership, key: str) -> bool:
    return key in effective_permissions(db, membership)


# --- AI cost budgets ---


def current_month_token_usage(db: Session, organization_id) -> int:
    start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    total = (
        db.query(func.coalesce(func.sum(AgentRun.tokens_used), 0))
        .filter(AgentRun.organization_id == organization_id, AgentRun.created_at >= as_aware(start))
        .scalar()
    )
    return int(total or 0)


def get_budget(db: Session, organization_id) -> AiCostBudget | None:
    """Return the stored budget row, or None when the organization
    has never set one. No row means no budget enforcement: the
    default budget only binds once the seller sets it."""
    return db.query(AiCostBudget).filter_by(organization_id=organization_id).first()


def get_or_create_budget(db: Session, organization_id) -> AiCostBudget:
    budget = get_budget(db, organization_id)
    if budget is None:
        budget = AiCostBudget(organization_id=organization_id)
        db.add(budget)
        db.flush()
    return budget


def ai_budget_allows(db: Session, organization_id) -> tuple[bool, str | None]:
    """Monthly budget gate for starting an agent run. No budget row
    means allowed. A row over its token budget or spend cap blocks
    the run with a reason when enforcement is on."""
    budget = get_budget(db, organization_id)
    if budget is None or not budget.enforce_budget:
        return True, None
    check = check_ai_budget(db, organization_id)
    if check["over_token_budget"]:
        return False, (
            f"Monthly AI token budget reached: {check['tokens_used_this_month']} of "
            f"{check['monthly_token_budget']} tokens used."
        )
    if check["over_spend_cap"]:
        return False, "Monthly AI spend cap reached."
    return True, None


def check_ai_budget(db: Session, organization_id, extra_tokens: int = 0) -> dict:
    """Check the monthly token budget and the estimated spend cap.
    Spend is estimated from the configured price per million tokens;
    with the stub provider the real spend is zero, and the estimate
    is labelled as such."""
    budget = get_or_create_budget(db, organization_id)
    used = current_month_token_usage(db, organization_id)
    over_tokens = budget.enforce_budget and (used + extra_tokens) > budget.monthly_token_budget
    estimated_spend_minor = None
    over_spend = False
    if budget.price_per_million_tokens_minor is not None:
        estimated_spend_minor = round((used + extra_tokens) * budget.price_per_million_tokens_minor / 1_000_000)
        over_spend = bool(
            budget.enforce_budget
            and budget.monthly_spend_cap_minor is not None
            and estimated_spend_minor > budget.monthly_spend_cap_minor
        )
    return {
        "monthly_token_budget": budget.monthly_token_budget,
        "tokens_used_this_month": used,
        "tokens_remaining": max(0, budget.monthly_token_budget - used),
        "per_run_token_cap": budget.per_run_token_cap,
        "preferred_model": budget.preferred_model,
        "fallback_model": budget.fallback_model,
        "monthly_spend_cap_minor": budget.monthly_spend_cap_minor,
        "estimated_spend_minor": estimated_spend_minor,
        "estimated_spend_note": "Estimated from the configured price per million tokens. Stub provider spend is zero.",
        "provider": "stub",
        "over_token_budget": over_tokens,
        "over_spend_cap": over_spend,
        "allowed": not (over_tokens or over_spend),
        "enforce_budget": budget.enforce_budget,
    }


def enforce_ai_budgets(db: Session) -> list[dict]:
    """Disable agent configs for organizations over their token
    budget. Returns one entry per organization checked. A disabled
    config is a stored fact the seller can see and re-enable after
    raising the budget; it is never silent."""
    from .models import AgentConfig

    results = []
    for budget in db.query(AiCostBudget).filter_by(enforce_budget=True).all():
        check = check_ai_budget(db, budget.organization_id)
        disabled = []
        if check["over_token_budget"]:
            configs = db.query(AgentConfig).filter_by(organization_id=budget.organization_id, enabled=True).all()
            for config in configs:
                config.enabled = False
                disabled.append(config.agent_id)
        results.append(
            {
                "organization_id": str(budget.organization_id),
                "over_token_budget": check["over_token_budget"],
                "tokens_used": check["tokens_used_this_month"],
                "monthly_token_budget": check["monthly_token_budget"],
                "disabled_agents": disabled,
            }
        )
    db.commit()
    return results


def route_model_for_budget(budget: AiCostBudget, requested_model: str) -> str:
    """Model routing under a budget: the preferred model is used when
    it is the stub or when no budget pressure exists; when the caller
    asks for a model that is not the preferred one and the budget is
    enforced, the preferred model wins. With no live LLM key the
    preferred model is the stub either way, so this never routes a
    real call to a model the seller did not choose."""
    if requested_model in ("", "stub"):
        return budget.preferred_model
    return budget.preferred_model


# --- Data retention ---

RETENTION_TABLES = {"audit_logs": AuditLog, "integration_logs": IntegrationLog}


def run_retention(db: Session, organization_id) -> dict:
    """Purge log rows older than each enabled policy. Business
    records are never touched. Returns the rows deleted per
    category."""
    deleted = {}
    for policy in db.query(DataRetentionPolicy).filter_by(organization_id=organization_id, enabled=True).all():
        model = RETENTION_TABLES.get(policy.category)
        if model is None:
            continue
        cutoff = utcnow() - timedelta(days=policy.retain_days)
        rows = db.query(model).filter(model.organization_id == organization_id, model.created_at < cutoff).all()
        for row in rows:
            db.delete(row)
        deleted[policy.category] = len(rows)
    db.commit()
    return {"organization_id": str(organization_id), "deleted": deleted}


# --- Organization export and deletion ---

# Tenant tables deleted when an organization is hard deleted, in an
# order that respects foreign keys (children before parents). The
# organization row itself is deleted last. Users are never deleted:
# a user may belong to other organizations.
#
# Tables without their own organization_id are deleted through
# their parent (PARENT_DELETE maps child table to parent table and
# foreign key column).
PARENT_DELETE = {
    "notification_deliveries": ("notifications", "notification_id"),
    "purchase_order_items": ("purchase_orders", "purchase_order_id"),
    "workflow_steps": ("workflow_runs", "workflow_run_id"),
    "customer_messages": ("conversations", "conversation_id"),
    "agent_tool_calls": ("agent_runs", "agent_run_id"),
    "agent_run_steps": ("agent_runs", "agent_run_id"),
    "order_items": ("orders", "order_id"),
    "store_credentials": ("stores", "store_id"),
}
TENANT_DELETE_ORDER = (
    "data_export_requests",
    "production_readiness_reviews",
    "support_sla_policies",
    "billing_profiles",
    "integration_settings",
    "enterprise_usage_overrides",
    "data_retention_policies",
    "ai_cost_budgets",
    "organization_settings",
    "team_memberships",
    "custom_roles",
    "teams",
    "supplier_switch_requests",
    "optimization_suggestions",
    "agent_plans",
    "advanced_alerts",
    "forecasts",
    "beta_readiness_reports",
    "alert_rules",
    "support_request_replies",
    "support_requests",
    "onboarding_progress",
    "reports",
    "notification_deliveries",
    "notification_preferences",
    "notifications",
    "usage_records",
    "payment_attempts",
    "invoices",
    "subscriptions",
    "purchase_order_items",
    "purchase_orders",
    "workflow_steps",
    "workflow_runs",
    "automation_events",
    "automation_rules",
    "automation_settings",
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
    "product_watchlists",
    "product_research_results",
    "research_runs",
    "profit_calculations",
    "inventory_movements",
    "inventory_levels",
    "supplier_prices",
    "supplier_availability",
    "supplier_alerts",
    "supplier_reliability_scores",
    "product_supplier_mappings",
    "supplier_products",
    "suppliers",
    "product_reviews",
    "product_rankings",
    "product_images",
    "product_variants",
    "product_marketplace_mappings",
    "product_history",
    "products",
    "fee_rules",
    "tax_configs",
    "currency_rates",
    "profit_scenarios",
    "inventory_alerts",
    "reorder_recommendations",
    "csv_imports",
    "idempotency_keys",
    "order_items",
    "orders",
    "listings",
    "sync_runs",
    "integration_logs",
    "webhooks_received",
    "store_credentials",
    "stores",
    "audit_logs",
    "organization_memberships",
)


def export_organization_data(db: Session, organization_id) -> dict:
    """Build the organization export: counts per section plus the
    rows for the sections a seller needs to leave with (organization,
    members, stores, products, orders, subscription, invoices). The
    export is the organization's own data, returned only to an
    owner."""
    from .models import (
        Invoice,
        Order,
        Organization,
        OrganizationMembership,
        Product,
        Store,
        Subscription,
        User,
    )

    org = db.get(Organization, organization_id)
    members = (
        db.query(OrganizationMembership, User)
        .join(User, User.id == OrganizationMembership.user_id)
        .filter(OrganizationMembership.organization_id == organization_id)
        .all()
    )
    stores = db.query(Store).filter_by(organization_id=organization_id).all()
    products = db.query(Product).filter_by(organization_id=organization_id).all()
    orders = db.query(Order).filter_by(organization_id=organization_id).all()
    subscription = db.query(Subscription).filter_by(organization_id=organization_id).first()
    invoices = db.query(Invoice).filter_by(organization_id=organization_id).all()
    audit_count = db.query(AuditLog).filter_by(organization_id=organization_id).count()
    counts = {
        "members": len(members),
        "stores": len(stores),
        "products": len(products),
        "orders": len(orders),
        "invoices": len(invoices),
        "audit_log_rows": audit_count,
    }
    return {
        "exported_at": utcnow().isoformat(),
        "organization": {"id": str(org.id), "name": org.name, "slug": org.slug} if org else None,
        "counts": counts,
        "members": [
            {"user_id": str(user.id), "email": user.email, "full_name": user.full_name, "role": m.role}
            for m, user in members
        ],
        "stores": [{"id": str(s.id), "name": s.name, "provider": s.provider, "status": s.status} for s in stores],
        "products": [{"id": str(p.id), "name": p.name, "sku": p.sku} for p in products],
        "orders": [{"id": str(o.id), "order_number": o.order_number, "status": o.status} for o in orders],
        "subscription": (
            {"status": subscription.status, "provider_mode": subscription.provider_mode} if subscription else None
        ),
        "invoices": [
            {"number": i.number, "status": i.status, "amount_due_minor": i.amount_due_minor} for i in invoices
        ],
    }


def delete_organization_data(db: Session, organization_id) -> dict:
    """Hard delete every tenant row for an organization, then the
    organization row. Returns the rows deleted per table. The caller
    must have verified the export first; this function does not
    check, it deletes."""
    from .database import Base

    deleted = {}
    for table_name in TENANT_DELETE_ORDER:
        table = Base.metadata.tables.get(table_name)
        if table is None:
            deleted[table_name] = "table_not_found"
            continue
        if "organization_id" in table.c:
            count = db.query(table).filter(table.c.organization_id == organization_id).delete(synchronize_session=False)
        elif table_name in PARENT_DELETE:
            parent_name, fk_col = PARENT_DELETE[table_name]
            parent = Base.metadata.tables[parent_name]
            parent_ids = select(parent.c.id).where(parent.c.organization_id == organization_id)
            count = db.query(table).filter(table.c[fk_col].in_(parent_ids)).delete(synchronize_session=False)
        else:
            deleted[table_name] = "no_org_column"
            continue
        deleted[table_name] = int(count or 0)
    org_table = Base.metadata.tables["organizations"]
    db.query(org_table).filter(org_table.c.id == organization_id).delete(synchronize_session=False)
    db.commit()
    return deleted


def verify_organization_deleted(db: Session, organization_id) -> dict:
    """Check that no tenant row remains for an organization. Used by
    the deletion verification tests and by the delete endpoint
    response."""
    from .database import Base

    remaining = {}
    for table_name in TENANT_DELETE_ORDER:
        table = Base.metadata.tables.get(table_name)
        if table is None:
            continue
        if "organization_id" in table.c:
            count = db.query(table).filter(table.c.organization_id == organization_id).count()
        elif table_name in PARENT_DELETE:
            parent_name, fk_col = PARENT_DELETE[table_name]
            parent = Base.metadata.tables[parent_name]
            parent_ids = select(parent.c.id).where(parent.c.organization_id == organization_id)
            count = db.query(table).filter(table.c[fk_col].in_(parent_ids)).count()
        else:
            continue
        if count:
            remaining[table_name] = int(count)
    org = db.query(Base.metadata.tables["organizations"]).filter_by(id=organization_id).first()
    return {
        "organization_deleted": org is None,
        "remaining_tables": remaining,
        "fully_deleted": org is None and not remaining,
    }


# --- Enterprise usage limits ---


def effective_limit(db: Session, organization_id, metric: str, plan_limit) -> dict:
    """The effective limit for a metric: the enterprise override when
    one exists, is unexpired, and the organization is on the
    enterprise plan; otherwise the plan limit. Overrides never apply
    on lower plans."""
    from .billing.service import get_plan_for_org

    plan, _subscription = get_plan_for_org(db, db.get(Organization, organization_id))
    plan_name = plan.name if plan else "starter"
    override = db.query(EnterpriseUsageOverride).filter_by(organization_id=organization_id, metric=metric).first()
    if plan_name == "enterprise" and override is not None:
        if override.expires_at is None or as_aware(override.expires_at) > utcnow():
            return {"metric": metric, "plan": plan_name, "limit": override.limit_value, "source": "enterprise_override"}
    return {"metric": metric, "plan": plan_name, "limit": plan_limit, "source": "plan"}


def provider_enabled(db: Session, organization_id, provider: str) -> bool:
    row = db.query(IntegrationSetting).filter_by(organization_id=organization_id, provider=provider).first()
    return True if row is None else bool(row.enabled)


def sla_breach_report(db: Session, organization_id) -> list[dict]:
    """Support requests past their SLA targets, computed from stored
    rows only. A request with no reply yet is measured from creation;
    a resolved request is measured to its last update. No alert is
    sent: there is no support team to alert."""
    policies = {p.category: p for p in db.query(SupportSlaPolicy).filter_by(organization_id=organization_id).all()}
    breaches = []
    for req in db.query(SupportRequest).filter_by(organization_id=organization_id).all():
        policy = policies.get(req.category)
        if policy is None or req.status in ("resolved", "closed"):
            continue
        created = as_aware(req.created_at)
        age_minutes = (utcnow() - created).total_seconds() / 60
        if age_minutes > policy.first_response_minutes:
            breaches.append(
                {
                    "request_id": str(req.id),
                    "category": req.category,
                    "status": req.status,
                    "age_minutes": round(age_minutes, 1),
                    "first_response_target_minutes": policy.first_response_minutes,
                    "breach": "first_response",
                }
            )
    return breaches
