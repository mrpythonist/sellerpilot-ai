"""Phase 9 tests (v1.5): enterprise features, AI cost budgets, data
retention and deletion, advanced audit reports, support workflows,
production-readiness review, tenant isolation on the new tables,
OAuth state security, and API security controls.

All tests run against the SQLite test database. No live service is
used. The readiness verdict test asserts NO-GO, because every GO
condition is open in this phase.
"""

import base64
import io
import json
import os
import time
import uuid
from datetime import timedelta

import pytest
from conftest import auth_headers, make_org, register_user
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BASE = "/api/v1/organizations"


def _ent(org_id: str) -> str:
    return f"{BASE}/{org_id}"


def _owner(client, outbox):
    return register_user(client, outbox, email=f"owner-{uuid.uuid4().hex[:8]}@example.com")


def _second_user(client, outbox, email):
    local = email.split("@")[0]
    unique = f"{local}-{uuid.uuid4().hex[:8]}@example.com"
    user, token, _refresh = register_user(client, outbox, email=unique)
    return user, token


def _invite(client, token, org_id, email, role="operator"):
    response = client.post(
        f"{BASE}/{org_id}/members",
        json={"email": email, "role": role},
        headers=auth_headers(token),
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _make_product(client, token, org_id, name="Widget"):
    response = client.post(
        f"/api/v1/products?organization_id={org_id}",
        json={"name": name, "sku": f"SKU-{uuid.uuid4().hex[:8]}".upper()},
        headers=auth_headers(token),
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _direct_session():
    engine = create_engine("sqlite:///./test.db", connect_args={"check_same_thread": False})
    return sessionmaker(bind=engine)()


# --- Teams ---


def test_team_create_list_add_member_delete(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    other_user, other_token = _second_user(client, outbox, "teammate@example.com")
    _invite(client, token, org["id"], other_user["email"], role="operator")
    created = client.post(
        f"{_ent(org['id'])}/teams",
        json={"name": "Support", "description": "Support team"},
        headers=auth_headers(token),
    )
    assert created.status_code == 201, created.text
    team = created.json()["data"]
    assert team["name"] == "Support"
    added = client.post(
        f"{_ent(org['id'])}/teams/{team['id']}/members",
        json={"user_id": other_user["id"]},
        headers=auth_headers(token),
    )
    assert added.status_code == 201, added.text
    duplicate = client.post(
        f"{_ent(org['id'])}/teams/{team['id']}/members",
        json={"user_id": other_user["id"]},
        headers=auth_headers(token),
    )
    assert duplicate.status_code == 409
    members = client.get(f"{_ent(org['id'])}/teams/{team['id']}/members", headers=auth_headers(token))
    assert members.status_code == 200
    assert len(members.json()["data"]) == 1
    listed = client.get(f"{_ent(org['id'])}/teams", headers=auth_headers(token))
    assert listed.json()["data"][0]["member_count"] == 1
    deleted = client.delete(f"{_ent(org['id'])}/teams/{team['id']}", headers=auth_headers(token))
    assert deleted.status_code == 200


def test_team_add_non_member_returns_404(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    outsider, _tok = _second_user(client, outbox, "outsider@example.com")
    team = client.post(f"{_ent(org['id'])}/teams", json={"name": "Ops"}, headers=auth_headers(token)).json()["data"]
    response = client.post(
        f"{_ent(org['id'])}/teams/{team['id']}/members",
        json={"user_id": outsider["id"]},
        headers=auth_headers(token),
    )
    assert response.status_code == 404


def test_viewer_cannot_create_team(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    viewer, viewer_token = _second_user(client, outbox, "viewer@example.com")
    _invite(client, token, org["id"], viewer["email"], role="viewer")
    response = client.post(f"{_ent(org['id'])}/teams", json={"name": "Nope"}, headers=auth_headers(viewer_token))
    assert response.status_code == 403


# --- Custom roles and effective permissions ---


def test_custom_role_grants_extra_key_and_owner_only_key_is_stripped(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    member, member_token = _second_user(client, outbox, "member@example.com")
    _invite(client, token, org["id"], member["email"], role="operator")
    created = client.post(
        f"{_ent(org['id'])}/custom-roles",
        json={"name": "Billing viewer", "permission_keys": ["billing.manage", "data.delete", "audit.export"]},
        headers=auth_headers(token),
    )
    assert created.status_code == 201, created.text
    role = created.json()["data"]
    assigned = client.patch(
        f"{_ent(org['id'])}/members/{member['id']}/custom-role",
        json={"custom_role_id": role["id"]},
        headers=auth_headers(token),
    )
    assert assigned.status_code == 200, assigned.text
    effective = client.get(f"{_ent(org['id'])}/effective-permissions", headers=auth_headers(member_token))
    assert effective.status_code == 200
    permissions = effective.json()["data"]["permissions"]
    assert "billing.manage" in permissions
    assert "audit.export" in permissions
    # data.delete is owner-only: a non-owner never gets it, even when
    # a custom role grants it.
    assert "data.delete" not in permissions


def test_custom_role_unknown_key_rejected_and_duplicate_name_conflict(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    bad = client.post(
        f"{_ent(org['id'])}/custom-roles",
        json={"name": "Bad", "permission_keys": ["not_a_key"]},
        headers=auth_headers(token),
    )
    assert bad.status_code == 400
    first = client.post(
        f"{_ent(org['id'])}/custom-roles",
        json={"name": "Same", "permission_keys": ["audit.view"]},
        headers=auth_headers(token),
    )
    assert first.status_code == 201
    second = client.post(
        f"{_ent(org['id'])}/custom-roles",
        json={"name": "Same", "permission_keys": ["audit.view"]},
        headers=auth_headers(token),
    )
    assert second.status_code == 409


def test_owner_effective_permissions_include_data_delete(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    effective = client.get(f"{_ent(org['id'])}/effective-permissions", headers=auth_headers(token))
    assert "data.delete" in effective.json()["data"]["permissions"]


# --- Organization settings ---


def test_organization_settings_get_and_patch(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    got = client.get(f"{_ent(org['id'])}/settings", headers=auth_headers(token))
    assert got.status_code == 200
    assert got.json()["data"]["default_currency_code"] == "USD"
    patched = client.patch(
        f"{_ent(org['id'])}/settings",
        json={"default_timezone": "Asia/Karachi", "weekly_report_day": "friday", "support_email": "help@example.com"},
        headers=auth_headers(token),
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["data"]["default_timezone"] == "Asia/Karachi"
    assert patched.json()["data"]["weekly_report_day"] == "friday"
    bad = client.patch(
        f"{_ent(org['id'])}/settings",
        json={"weekly_report_day": "funday"},
        headers=auth_headers(token),
    )
    assert bad.status_code == 400


# --- Advanced audit reports ---


def test_audit_report_lists_actions_and_csv_exports(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    client.post(f"{_ent(org['id'])}/teams", json={"name": "AuditTeam"}, headers=auth_headers(token))
    report = client.get(
        f"{_ent(org['id'])}/audit-report?action=team_created&days=30",
        headers=auth_headers(token),
    )
    assert report.status_code == 200
    data = report.json()["data"]
    assert data["total_returned"] >= 1
    assert data["by_action"].get("team_created", 0) >= 1
    csv_response = client.get(f"{_ent(org['id'])}/audit-report/export.csv?days=30", headers=auth_headers(token))
    assert csv_response.status_code == 200
    assert csv_response.text.startswith("id,action,resource_type")
    assert "team_created" in csv_response.text


# --- Enterprise usage limits ---


def test_usage_override_created_but_not_effective_below_enterprise(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    created = client.post(
        f"{_ent(org['id'])}/usage-overrides",
        json={"metric": "stores", "limit_value": 50, "reason": "Negotiated limit"},
        headers=auth_headers(token),
    )
    assert created.status_code == 201, created.text
    listed = client.get(f"{_ent(org['id'])}/usage-overrides", headers=auth_headers(token))
    assert listed.status_code == 200
    # The organization is on the starter plan, so the override is
    # stored but not effective.
    assert listed.json()["data"][0]["effective"] is False
    bad = client.post(
        f"{_ent(org['id'])}/usage-overrides",
        json={"metric": "not_a_metric", "limit_value": 5},
        headers=auth_headers(token),
    )
    assert bad.status_code == 400


def test_usage_override_effective_on_enterprise_plan(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    subscribed = client.post(
        f"/api/v1/billing/subscriptions?organization_id={org['id']}",
        json={"plan_name": "enterprise", "payment_method": "pm_card_visa"},
        headers=auth_headers(token),
    )
    assert subscribed.status_code == 201, subscribed.text
    client.post(
        f"{_ent(org['id'])}/usage-overrides",
        json={"metric": "stores", "limit_value": 50, "reason": "Enterprise deal"},
        headers=auth_headers(token),
    )
    listed = client.get(f"{_ent(org['id'])}/usage-overrides", headers=auth_headers(token))
    assert listed.json()["data"][0]["effective"] is True


# --- Integration management ---


def test_integration_settings_defaults_and_disable(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    listed = client.get(f"{_ent(org['id'])}/integration-settings", headers=auth_headers(token))
    assert listed.status_code == 200
    assert {row["provider"] for row in listed.json()["data"]} == {"shopify", "ebay", "amazon", "supplier"}
    assert all(row["enabled"] for row in listed.json()["data"])
    updated = client.put(
        f"{_ent(org['id'])}/integration-settings/shopify",
        json={"enabled": False, "rate_limit_per_minute": 10},
        headers=auth_headers(token),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["data"]["enabled"] is False
    assert updated.json()["data"]["rate_limit_per_minute"] == 10
    bad = client.put(
        f"{_ent(org['id'])}/integration-settings/notaprovider",
        json={"enabled": False},
        headers=auth_headers(token),
    )
    assert bad.status_code == 400


# --- Advanced billing ---


def test_billing_profile_and_invoice_approval(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    subscribed = client.post(
        f"/api/v1/billing/subscriptions?organization_id={org['id']}",
        json={"plan_name": "growth", "payment_method": "pm_card_visa"},
        headers=auth_headers(token),
    )
    assert subscribed.status_code == 201, subscribed.text
    profile = client.patch(
        f"{_ent(org['id'])}/billing-profile",
        json={
            "billing_email": "billing@example.com",
            "tax_id": "TAX-1",
            "invoice_approval_required": True,
            "dunning_retry_days": 5,
        },
        headers=auth_headers(token),
    )
    assert profile.status_code == 200, profile.text
    assert profile.json()["data"]["dunning_retry_days"] == 5
    invoice = client.post(
        f"/api/v1/billing/invoices/generate?organization_id={org['id']}",
        headers=auth_headers(token),
    )
    assert invoice.status_code == 201, invoice.text
    invoice_id = invoice.json()["data"]["id"]
    approved = client.post(f"{_ent(org['id'])}/invoices/{invoice_id}/approve", headers=auth_headers(token))
    assert approved.status_code == 200, approved.text
    assert approved.json()["data"]["approved_for_payment"] is True


# --- Support workflows ---


def test_sla_policies_and_assignment(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    member, member_token = _second_user(client, outbox, "supporter@example.com")
    _invite(client, token, org["id"], member["email"], role="manager")
    policy = client.post(
        f"{_ent(org['id'])}/sla-policies",
        json={"category": "billing", "first_response_minutes": 240, "resolution_minutes": 1440},
        headers=auth_headers(token),
    )
    assert policy.status_code == 201, policy.text
    listed = client.get(f"{_ent(org['id'])}/sla-policies", headers=auth_headers(token))
    assert listed.json()["data"][0]["category"] == "billing"
    breaches = client.get(f"{_ent(org['id'])}/sla-breaches", headers=auth_headers(token))
    assert breaches.status_code == 200
    assert breaches.json()["data"] == []
    created = client.post(
        f"/api/v1/launch/organizations/{org['id']}/support-requests",
        json={"subject": "Invoice question", "category": "billing", "body": "Please help."},
        headers=auth_headers(token),
    )
    assert created.status_code in (200, 201), created.text
    request_id = created.json()["data"]["id"]
    assigned = client.post(
        f"{_ent(org['id'])}/support-requests/{request_id}/assign",
        json={"user_id": member["id"]},
        headers=auth_headers(token),
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["data"]["status"] == "in_progress"
    # A viewer cannot assign support requests.
    viewer, viewer_token = _second_user(client, outbox, "sviewer@example.com")
    _invite(client, token, org["id"], viewer["email"], role="viewer")
    denied = client.post(
        f"{_ent(org['id'])}/support-requests/{request_id}/assign",
        json={"user_id": member["id"]},
        headers=auth_headers(viewer_token),
    )
    assert denied.status_code == 403


# --- AI cost budgets ---


def test_ai_budget_default_and_per_run_cap_enforced_on_config(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    budget = client.get(f"{_ent(org['id'])}/ai-cost-budget", headers=auth_headers(token))
    assert budget.status_code == 200
    data = budget.json()["data"]
    assert data["tokens_used_this_month"] == 0
    assert data["allowed"] is True
    assert data["provider"] == "stub"
    patched = client.patch(
        f"{_ent(org['id'])}/ai-cost-budget",
        json={"monthly_token_budget": 1000, "per_run_token_cap": 5},
        headers=auth_headers(token),
    )
    assert patched.status_code == 200
    refused = client.patch(
        f"/api/v1/agents/product_research/config?organization_id={org['id']}",
        json={"token_budget": 100},
        headers=auth_headers(token),
    )
    assert refused.status_code == 400


def _seed_agent_tokens(org_id, tokens):
    from app.models import AgentRun

    db = _direct_session()
    db.add(
        AgentRun(
            organization_id=uuid.UUID(org_id),
            agent_id="product_research",
            trigger="manual",
            status="completed",
            tokens_used=tokens,
        )
    )
    db.commit()
    db.close()


def test_ai_budget_blocks_new_runs_when_monthly_budget_spent(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    client.patch(
        f"{_ent(org['id'])}/ai-cost-budget",
        json={"monthly_token_budget": 1, "per_run_token_cap": 100000},
        headers=auth_headers(token),
    )
    _seed_agent_tokens(org["id"], 50)
    blocked = client.post(
        f"/api/v1/agents/product_research/runs?organization_id={org['id']}",
        json={"trigger": "manual", "inputs": {}},
        headers=auth_headers(token),
    )
    assert blocked.status_code == 403
    assert "budget" in blocked.json()["error"]["message"].lower()


def test_ai_budget_enforcement_disables_over_budget_configs(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    client.patch(
        f"{_ent(org['id'])}/ai-cost-budget",
        json={"monthly_token_budget": 1, "per_run_token_cap": 100000},
        headers=auth_headers(token),
    )
    # Start one run first: the engine creates the agent config row.
    # The run itself is allowed because no tokens are used yet.
    started = client.post(
        f"/api/v1/agents/product_research/runs?organization_id={org['id']}",
        json={"trigger": "manual", "inputs": {}},
        headers=auth_headers(token),
    )
    assert started.status_code == 201, started.text
    # Then put the organization over budget with a seeded run.
    _seed_agent_tokens(org["id"], 50)
    enforced = client.post(f"{_ent(org['id'])}/ai-cost-budget/enforce", headers=auth_headers(token))
    assert enforced.status_code == 200
    data = enforced.json()["data"]
    assert data["over_token_budget"] is True
    assert "product_research" in data["disabled_agents"]


# --- Data retention ---


def test_retention_policy_purges_only_old_logs(client, outbox):
    from app.database import utcnow
    from app.models import AuditLog

    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    created = client.post(
        f"{_ent(org['id'])}/retention-policies",
        json={"category": "audit_logs", "retain_days": 7, "enabled": True},
        headers=auth_headers(token),
    )
    assert created.status_code == 201, created.text
    db = _direct_session()
    old_row = AuditLog(
        organization_id=uuid.UUID(org["id"]),
        action="old_action",
        resource_type="test",
        result="success",
        details_json={},
        created_at=utcnow() - timedelta(days=30),
    )
    db.add(old_row)
    db.commit()
    db.close()
    run = client.post(f"{_ent(org['id'])}/retention/run", headers=auth_headers(token))
    assert run.status_code == 200, run.text
    assert run.json()["data"]["deleted"].get("audit_logs", 0) >= 1
    # Recent audit rows (for example the retention run itself) survive.
    report = client.get(f"{_ent(org['id'])}/audit-report?days=30", headers=auth_headers(token))
    actions = {entry["action"] for entry in report.json()["data"]["entries"]}
    assert "old_action" not in actions
    assert "retention_run" in actions


# --- Data export and deletion ---


def test_data_export_owner_only_and_counts(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    _make_product(client, token, org["id"])
    member, member_token = _second_user(client, outbox, "exporter@example.com")
    _invite(client, token, org["id"], member["email"], role="admin")
    denied = client.post(f"{_ent(org['id'])}/data-export", headers=auth_headers(member_token))
    assert denied.status_code == 403
    exported = client.post(f"{_ent(org['id'])}/data-export", headers=auth_headers(token))
    assert exported.status_code == 201, exported.text
    data = exported.json()["data"]
    assert data["counts"]["products"] == 1
    assert data["counts"]["members"] == 2
    listed = client.get(f"{_ent(org['id'])}/data-exports", headers=auth_headers(token))
    assert len(listed.json()["data"]) == 1


def test_organization_deletion_verifies_data_is_gone(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    _make_product(client, token, org["id"])
    client.post(
        f"/api/v1/stores?organization_id={org['id']}",
        json={"provider": "shopify", "provider_store_id": "store-1", "name": "Shop"},
        headers=auth_headers(token),
    )
    wrong = client.post(
        f"{_ent(org['id'])}/delete",
        json={"confirm": "delete", "export_verified": True},
        headers=auth_headers(token),
    )
    assert wrong.status_code == 400
    unverified = client.post(
        f"{_ent(org['id'])}/delete",
        json={"confirm": "DELETE", "export_verified": False},
        headers=auth_headers(token),
    )
    assert unverified.status_code == 400
    exported = client.post(f"{_ent(org['id'])}/data-export", headers=auth_headers(token))
    assert exported.status_code == 201
    deleted = client.post(
        f"{_ent(org['id'])}/delete",
        json={"confirm": "DELETE", "export_verified": True},
        headers=auth_headers(token),
    )
    assert deleted.status_code == 200, deleted.text
    verification = deleted.json()["data"]["verification"]
    assert verification["fully_deleted"] is True
    assert verification["organization_deleted"] is True
    assert verification["remaining_tables"] == {}
    gone = client.get(f"{BASE}/{org['id']}", headers=auth_headers(token))
    assert gone.status_code == 404


# --- Production-readiness review ---


def test_readiness_verdict_is_no_go_with_open_conditions(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    readiness = client.get(f"{_ent(org['id'])}/readiness", headers=auth_headers(token))
    assert readiness.status_code == 200
    data = readiness.json()["data"]
    assert data["verdict"] == "no_go"
    assert data["open_count"] == 14
    assert data["monitoring_operational"] is False
    open_ids = {condition["id"] for condition in data["open_conditions"]}
    assert "live_llm_key" in open_ids
    assert "live_stripe_keys" in open_ids
    assert "lawyer_review" in open_ids
    assert "docker_verified" in open_ids
    stored = client.post(f"{_ent(org['id'])}/readiness/review", headers=auth_headers(token))
    assert stored.status_code == 201, stored.text
    assert stored.json()["data"]["verdict"] == "no_go"
    again = client.get(f"{_ent(org['id'])}/readiness", headers=auth_headers(token))
    assert again.json()["data"]["latest_stored_review"]["verdict"] == "no_go"


# --- Tenant isolation on enterprise tables ---


def test_enterprise_endpoints_return_404_for_outsiders(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    outsider, outsider_token = _second_user(client, outbox, "stranger@example.com")
    for path in (
        f"{_ent(org['id'])}/teams",
        f"{_ent(org['id'])}/custom-roles",
        f"{_ent(org['id'])}/settings",
        f"{_ent(org['id'])}/audit-report",
        f"{_ent(org['id'])}/readiness",
        f"{_ent(org['id'])}/ai-cost-budget",
        f"{_ent(org['id'])}/integration-settings",
    ):
        response = client.get(path, headers=auth_headers(outsider_token))
        assert response.status_code == 404, path


# --- OAuth security audit ---


def test_oauth_state_valid_tampered_wrong_provider_and_expired():
    from app.integrations.oauth import _sign, create_oauth_state, verify_oauth_state

    org_id = str(uuid.uuid4())
    state = create_oauth_state(provider="shopify", organization_id=org_id, store_id="store-1")
    payload = verify_oauth_state(state, provider="shopify")
    assert payload is not None
    assert payload["organization_id"] == org_id
    # Tampered signature.
    assert verify_oauth_state(state[:-2] + "00", provider="shopify") is None
    # Wrong provider.
    assert verify_oauth_state(state, provider="ebay") is None
    # Expired state: same signing, exp in the past.
    raw = json.dumps(
        {
            "provider": "shopify",
            "organization_id": org_id,
            "store_id": "store-1",
            "nonce": "test-nonce",
            "exp": int(time.time()) - 60,
        },
        sort_keys=True,
    ).encode("utf-8")
    token = base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")
    expired = f"{token}.{_sign(raw)}"
    assert verify_oauth_state(expired, provider="shopify") is None
    # Garbage is rejected, not an error.
    assert verify_oauth_state("not-a-state", provider="shopify") is None


# --- API security ---


def test_api_security_headers_and_auth_required(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    unauthenticated = client.get(f"{_ent(org['id'])}/teams")
    assert unauthenticated.status_code == 401
    bad_token = client.get(f"{_ent(org['id'])}/teams", headers={"Authorization": "Bearer not-a-token"})
    assert bad_token.status_code == 401
    response = client.get(f"{_ent(org['id'])}/teams", headers=auth_headers(token))
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "x-response-time-ms" in response.headers
    assert "x-correlation-id" in response.headers


def test_oversized_request_body_is_rejected(client):
    response = client.post(
        "/api/v1/auth/register",
        content="x" * 1_000_001,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413


def test_chunked_oversized_body_is_rejected(client):
    # A chunked body carries no Content-Length, so the limit must be
    # enforced while the bytes arrive, not only from the header.
    def chunks():
        yield b"x" * 600_000
        yield b"x" * 600_000

    response = client.post(
        "/api/v1/auth/register",
        content=chunks(),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413


def _big_png_bytes() -> bytes:
    # Random pixels so the PNG stays near its raw size (about 1.9 MB),
    # between the 1 MB JSON body limit and the 5 MB upload limit.
    from PIL import Image

    width, height = 800, 800
    image = Image.frombytes("RGB", (width, height), os.urandom(width * height * 3))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_multipart_upload_between_1mb_and_5mb_is_accepted(client, outbox):
    # The 1 MB body limit must not break the intended 5 MB image
    # upload: multipart bodies get a 6 MB limit (file plus overhead).
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    product = _make_product(client, token, org["id"])
    raw = _big_png_bytes()
    assert 1_000_000 < len(raw) < 5_000_000
    response = client.post(
        f"/api/v1/products/{product['id']}/images/upload?organization_id={org['id']}",
        files={"file": ("big.png", raw, "image/png")},
        headers=auth_headers(token),
    )
    assert response.status_code == 201, response.text
    assert response.json()["data"]["hashable"] is True


def test_login_rate_limit_cannot_be_bypassed_by_spoofed_ip(client, outbox):
    # The rate limit key is the email alone. Rotating the spoofed
    # X-Forwarded-For header must not reset the counter.
    user, _token, _refresh = _owner(client, outbox)
    email = user["email"]
    for _ in range(5):
        response = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "wrong-password-123"},
            headers={"X-Forwarded-For": "1.2.3.4"},
        )
        assert response.status_code == 401
    spoofed = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "wrong-password-123"},
        headers={"X-Forwarded-For": "9.9.9.9"},
    )
    assert spoofed.status_code == 429


def test_production_requires_real_secrets():
    from types import SimpleNamespace

    from app.main import (
        DEFAULT_SECRET_KEY,
        DEFAULT_TOKEN_ENCRYPTION_KEY,
        require_production_secrets,
    )

    real_key = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh4="
    dev = SimpleNamespace(
        is_production=False,
        secret_key=DEFAULT_SECRET_KEY,
        token_encryption_key=DEFAULT_TOKEN_ENCRYPTION_KEY,
    )
    require_production_secrets(dev)  # development is unaffected
    prod_default_secret = SimpleNamespace(
        is_production=True, secret_key=DEFAULT_SECRET_KEY, token_encryption_key=real_key
    )
    with pytest.raises(RuntimeError):
        require_production_secrets(prod_default_secret)
    prod_default_token_key = SimpleNamespace(
        is_production=True,
        secret_key="a-real-long-random-secret-value",
        token_encryption_key=DEFAULT_TOKEN_ENCRYPTION_KEY,
    )
    with pytest.raises(RuntimeError):
        require_production_secrets(prod_default_token_key)
    prod_ok = SimpleNamespace(
        is_production=True,
        secret_key="a-real-long-random-secret-value",
        token_encryption_key=real_key,
    )
    require_production_secrets(prod_ok)


# --- Onboarding and billing end to end ---


def test_customer_onboarding_flow_completes_steps(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    progress = client.get(f"/api/v1/launch/organizations/{org['id']}/onboarding", headers=auth_headers(token))
    assert progress.status_code == 200
    steps = {step["name"]: step["status"] for step in progress.json()["data"]["steps"]}
    assert steps["account"] == "done"
    assert steps["organization"] == "done"
    subscribed = client.post(
        f"/api/v1/billing/subscriptions?organization_id={org['id']}",
        json={"plan_name": "growth", "payment_method": "pm_card_visa"},
        headers=auth_headers(token),
    )
    assert subscribed.status_code == 201, subscribed.text
    advanced = client.post(
        f"/api/v1/launch/organizations/{org['id']}/onboarding/advance",
        json={"step": "plan", "plan_name": "growth"},
        headers=auth_headers(token),
    )
    assert advanced.status_code == 200, advanced.text
    steps = {step["name"]: step["status"] for step in advanced.json()["data"]["steps"]}
    assert steps["plan"] == "done"


def test_billing_flow_subscribe_invoice_pay(client, outbox):
    _user, token, _refresh = _owner(client, outbox)
    org = make_org(client, token)
    subscribed = client.post(
        f"/api/v1/billing/subscriptions?organization_id={org['id']}",
        json={"plan_name": "growth", "payment_method": "pm_card_visa"},
        headers=auth_headers(token),
    )
    assert subscribed.status_code == 201, subscribed.text
    invoice = client.post(
        f"/api/v1/billing/invoices/generate?organization_id={org['id']}",
        headers=auth_headers(token),
    )
    assert invoice.status_code == 201, invoice.text
    assert invoice.json()["data"]["amount_due_minor"] == 0
    # With no prices set the invoice totals zero and is recorded
    # paid at generation, so a further payment attempt is refused.
    assert invoice.json()["data"]["status"] == "paid"
    paid = client.post(
        f"/api/v1/billing/invoices/{invoice.json()['data']['id']}/pay?organization_id={org['id']}",
        json={"payment_method": "pm_card_visa"},
        headers=auth_headers(token),
    )
    assert paid.status_code == 402, paid.text
