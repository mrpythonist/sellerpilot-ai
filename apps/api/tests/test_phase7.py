"""Phase 7 tests: beta and commercial launch tooling (v1.3, v1.3.1).

Everything here runs against stored data only. No test creates a
real seller, a real store, a live marketplace connection, or a
production deployment. The beta-readiness report is tested on an
empty organization (rates null) and on seeded stub runs.
"""

import uuid

from conftest import auth_headers, make_org, register_user
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import AgentRun, Approval, Decision
from app.tasks import check_alert_rules


def _db():
    engine = create_engine("sqlite:///./test.db", connect_args={"check_same_thread": False})
    return sessionmaker(bind=engine, expire_on_commit=False)()


def _setup(client, outbox, suffix):
    _user, token, _refresh = register_user(client, outbox, email=f"phase7-{suffix}@example.com")
    org = make_org(client, token, f"Phase7 Org {suffix}")
    return token, org


def _launch(client, token, org, path, method="get", json=None, expect=200):
    url = f"/api/v1/launch/organizations/{org['id']}{path}"
    kwargs = {"headers": auth_headers(token)}
    if json is not None:
        kwargs["json"] = json
    response = getattr(client, method)(url, **kwargs)
    assert response.status_code == expect, response.text
    if expect >= 400:
        return response.json()
    return response.json()["data"]


def _seed_runs(org_id, completed=2, failed=1, tokens=300):
    db = _db()
    try:
        for i in range(completed):
            db.add(
                AgentRun(
                    organization_id=uuid.UUID(org_id),
                    agent_id="product_research",
                    trigger="manual",
                    status="completed",
                    tokens_used=tokens,
                )
            )
        for i in range(failed):
            db.add(
                AgentRun(
                    organization_id=uuid.UUID(org_id),
                    agent_id="order_operations",
                    trigger="manual",
                    status="failed",
                    tokens_used=tokens,
                    error_code="stub_error",
                    error_message="Stub failure for testing.",
                )
            )
        db.add(
            Decision(
                organization_id=uuid.UUID(org_id),
                trigger="manual",
                recommendation="Keep the current supplier.",
                confidence=0.9,
                execution_status="verified",
            )
        )
        db.add(
            Decision(
                organization_id=uuid.UUID(org_id),
                trigger="manual",
                recommendation="Raise the price.",
                confidence=0.4,
                execution_status="pending",
            )
        )
        db.add(
            Approval(
                organization_id=uuid.UUID(org_id),
                action_type="purchase",
                status="approved",
            )
        )
        db.add(
            Approval(
                organization_id=uuid.UUID(org_id),
                action_type="purchase",
                status="pending",
            )
        )
        db.commit()
    finally:
        db.close()


def test_public_plans_have_no_prices(client):
    response = client.get("/api/v1/launch/plans")
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["price_status"] == "not_set"
    names = {p["name"] for p in data["plans"]}
    assert names == {"starter", "growth", "professional", "enterprise"}
    for plan in data["plans"]:
        assert plan["price_minor"] is None
        assert plan["price_status"] == "not_set"
        assert plan["limits"]["stores"] in (1, 3, 10, -1)


def test_onboarding_progress_from_stored_records(client, outbox):
    token, org = _setup(client, outbox, "onb1")
    data = _launch(client, token, org, "/onboarding")
    steps = {s["name"]: s for s in data["steps"]}
    assert steps["account"]["status"] == "done"
    assert steps["organization"]["status"] == "done"
    assert steps["store"]["status"] == "pending"
    assert steps["plan"]["status"] == "pending"
    assert steps["first_agent_run"]["status"] == "pending"
    assert data["current_step"] == "store"

    created = client.post(
        f"/api/v1/stores?organization_id={org['id']}",
        json={"provider": "shopify", "provider_store_id": "phase7-onb1.myshopify.com", "name": "Phase7 Store"},
        headers=auth_headers(token),
    )
    assert created.status_code == 201, created.text
    data = _launch(client, token, org, "/onboarding")
    steps = {s["name"]: s for s in data["steps"]}
    assert steps["store"]["status"] == "done"
    assert "unavailable" in steps["store"]["detail"]
    assert data["current_step"] == "plan"

    data = _launch(
        client,
        token,
        org,
        "/onboarding/advance",
        method="post",
        json={"step": "plan", "plan_name": "growth"},
    )
    steps = {s["name"]: s for s in data["steps"]}
    assert steps["plan"]["status"] == "done"
    assert "growth" in steps["plan"]["detail"]
    assert data["current_step"] == "first_agent_run"


def test_onboarding_rejects_unknown_step_and_plan(client, outbox):
    token, org = _setup(client, outbox, "onb2")
    _launch(client, token, org, "/onboarding/advance", method="post", json={"step": "launch"}, expect=400)
    _launch(
        client,
        token,
        org,
        "/onboarding/advance",
        method="post",
        json={"step": "plan", "plan_name": "diamond"},
        expect=400,
    )


def test_onboarding_first_run_step_needs_a_run(client, outbox):
    token, org = _setup(client, outbox, "onb3")
    _seed_runs(org["id"], completed=1, failed=0)
    data = _launch(client, token, org, "/onboarding")
    steps = {s["name"]: s for s in data["steps"]}
    assert steps["first_agent_run"]["status"] == "done"


def test_support_request_flow_and_reply(client, outbox):
    token, org = _setup(client, outbox, "sup1")
    created = _launch(
        client,
        token,
        org,
        "/support-requests",
        method="post",
        json={
            "subject": "Store will not connect",
            "category": "store_connection",
            "body": "The connect button does nothing.",
        },
        expect=200,
    )
    assert created["status"] == "open"
    assert created["priority"] == "normal"
    assert created["replies"] == []
    request_id = created["id"]
    replied = _launch(
        client,
        token,
        org,
        f"/support-requests/{request_id}/replies",
        method="post",
        json={"body": "We are looking into this."},
    )
    assert replied["status"] == "in_progress"
    assert len(replied["replies"]) == 1
    assert replied["replies"][0]["is_staff"] is True
    resolved = _launch(
        client,
        token,
        org,
        f"/support-requests/{request_id}/status",
        method="post",
        json={"status": "resolved"},
    )
    assert resolved["status"] == "resolved"
    listed = _launch(client, token, org, "/support-requests")
    assert len(listed) == 1
    assert listed[0]["id"] == request_id


def test_support_request_sensitive_category_escalates(client, outbox):
    token, org = _setup(client, outbox, "sup2")
    created = _launch(
        client,
        token,
        org,
        "/support-requests",
        method="post",
        json={"subject": "Refund my charge", "category": "refund", "body": "Please refund the last invoice."},
        expect=200,
    )
    assert created["status"] == "escalated"
    assert created["priority"] == "high"


def test_support_request_rejects_unknown_category_and_status(client, outbox):
    token, org = _setup(client, outbox, "sup3")
    _launch(
        client,
        token,
        org,
        "/support-requests",
        method="post",
        json={"subject": "Hi", "category": "telepathy", "body": "Hello."},
        expect=400,
    )
    created = _launch(
        client,
        token,
        org,
        "/support-requests",
        method="post",
        json={"subject": "Hi", "category": "bug", "body": "Something broke."},
        expect=200,
    )
    _launch(
        client,
        token,
        org,
        f"/support-requests/{created['id']}/status",
        method="post",
        json={"status": "teleported"},
        expect=400,
    )


def test_support_request_tenant_isolation(client, outbox):
    token_a, org_a = _setup(client, outbox, "sup4a")
    token_b, org_b = _setup(client, outbox, "sup4b")
    created = _launch(
        client,
        token_a,
        org_a,
        "/support-requests",
        method="post",
        json={"subject": "Private", "category": "bug", "body": "Org A only."},
        expect=200,
    )
    response = client.get(
        f"/api/v1/launch/organizations/{org_b['id']}/support-requests/{created['id']}",
        headers=auth_headers(token_b),
    )
    assert response.status_code == 404, response.text


def test_alert_rule_create_check_and_notify(client, outbox):
    token, org = _setup(client, outbox, "alr1")
    _seed_runs(org["id"], completed=1, failed=2)
    rule = _launch(
        client,
        token,
        org,
        "/alert-rules",
        method="post",
        json={"name": "Failed runs", "metric": "failed_agent_runs", "threshold": 1, "severity": "critical"},
        expect=200,
    )
    assert rule["metric"] == "failed_agent_runs"
    result = _launch(client, token, org, "/alert-rules/check", method="post", json={})
    assert result["notified"] == 1
    assert result["triggered"][0]["value"] == 2
    notifications = client.get(f"/api/v1/notifications?organization_id={org['id']}", headers=auth_headers(token))
    assert notifications.status_code == 200, notifications.text
    items = notifications.json()["data"]
    assert any(n["notification_type"] == "alert_rule" for n in items)


def test_alert_rule_below_threshold_does_not_notify(client, outbox):
    token, org = _setup(client, outbox, "alr2")
    _launch(
        client,
        token,
        org,
        "/alert-rules",
        method="post",
        json={"name": "Failed runs", "metric": "failed_agent_runs", "threshold": 5, "severity": "warning"},
        expect=200,
    )
    result = _launch(client, token, org, "/alert-rules/check", method="post", json={})
    assert result["notified"] == 0


def test_alert_rule_rejects_unknown_metric(client, outbox):
    token, org = _setup(client, outbox, "alr3")
    _launch(
        client,
        token,
        org,
        "/alert-rules",
        method="post",
        json={"name": "Bad", "metric": "telepathy", "threshold": 1},
        expect=400,
    )


def test_alert_rule_celery_task(client, outbox):
    token, org = _setup(client, outbox, "alr4")
    _seed_runs(org["id"], completed=0, failed=1)
    _launch(
        client,
        token,
        org,
        "/alert-rules",
        method="post",
        json={"name": "Failed runs", "metric": "failed_agent_runs", "threshold": 1, "severity": "warning"},
        expect=200,
    )
    result = check_alert_rules.apply(args=[org["id"]]).get()
    assert result["status"] == "ok"
    assert result["triggered"] == 1


def test_metrics_endpoint_from_stored_data(client, outbox):
    token, org = _setup(client, outbox, "met1")
    _seed_runs(org["id"], completed=2, failed=1, tokens=300)
    data = _launch(client, token, org, "/metrics")
    assert data["source"] == "stored_data_only"
    assert data["agent_runs_total"] == 3
    assert data["agent_runs_completed"] == 2
    assert data["agent_runs_failed"] == 1
    assert data["tokens_used_total"] == 900
    assert data["tokens_source"] == "stub"
    assert data["decisions_total"] == 2
    assert data["approvals_pending"] == 1
    assert data["error_tracking_provider"] == "none"


def test_beta_readiness_empty_organization(client, outbox):
    token, org = _setup(client, outbox, "beta1")
    result = _launch(client, token, org, "/beta-readiness/run", method="post", json={})
    summary = result["summary"]
    assert summary["source"] == "stored_data_only"
    assert summary["model_source"] == "stub"
    assert summary["agent_runs"]["total"] == 0
    assert summary["agent_runs"]["success_rate"] is None
    assert summary["decisions"]["average_confidence"] is None
    assert summary["approvals"]["approval_rate"] is None
    assert summary["ai_costs"]["tokens_used_total"] == 0
    assert summary["operational_failures"]["total"] == 0
    assert "no_beta_seller" in summary["open_gaps"]
    assert "no_live_llm_key" in summary["open_gaps"]
    assert summary["verdict"] == "not_ready_for_beta"
    latest = _launch(client, token, org, "/beta-readiness/latest")
    assert latest["summary"]["verdict"] == "not_ready_for_beta"


def test_beta_readiness_with_seeded_stub_runs(client, outbox):
    token, org = _setup(client, outbox, "beta2")
    _seed_runs(org["id"], completed=2, failed=1, tokens=300)
    result = _launch(client, token, org, "/beta-readiness/run", method="post", json={})
    summary = result["summary"]
    assert summary["agent_runs"]["total"] == 3
    assert summary["agent_runs"]["success_rate"] == round(2 / 3, 4)
    assert summary["agent_runs"]["failure_rate"] == round(1 / 3, 4)
    assert summary["decisions"]["total"] == 2
    assert summary["decisions"]["average_confidence"] == 0.65
    assert summary["decisions"]["low_confidence_below_0_5"] == 1
    assert summary["approvals"]["approval_rate"] == 1.0
    assert summary["ai_costs"]["tokens_used_total"] == 900
    assert summary["operational_failures"]["failed_agent_runs"] == 1
    assert summary["operational_failures"]["total"] >= 1
    assert summary["verdict"] == "not_ready_for_beta"


def test_beta_readiness_tenant_isolation(client, outbox):
    token_a, org_a = _setup(client, outbox, "beta3a")
    token_b, org_b = _setup(client, outbox, "beta3b")
    response = client.post(
        f"/api/v1/launch/organizations/{org_a['id']}/beta-readiness/run",
        json={},
        headers=auth_headers(token_b),
    )
    assert response.status_code == 404, response.text


def test_error_tracking_hook_reports_no_provider():
    from app.launch.monitoring import record_error_event

    event = record_error_event(organization_id=uuid.uuid4(), error_code="test_error", message="Test only.")
    assert event["provider"] == "none"
    assert event["error_code"] == "test_error"
