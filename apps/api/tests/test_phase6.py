"""Phase 6 tests: subscription and billing (v1.2), notifications and
reports (v1.2.1), analytics dashboard (v1.2.2).

Billing runs through the stub provider in tests: no Stripe key is
configured, so every provider reference is a stub id and no money
moves. Plan limits are configurable by design, so limit tests set a
plan's limits in the database and restore the seeded defaults after
each test.
"""

import json
import uuid

import pytest
from conftest import PLANS, auth_headers, make_org, register_user

from app.database import SessionLocal
from app.models import Invoice, Notification, PaymentAttempt, Plan, Report, Subscription, UsageRecord

FULL_LIMITS = {
    "starter": {
        "stores": 1,
        "agent_executions_per_month": 100,
        "products_monitored": 100,
        "orders_processed_per_month": 500,
        "ai_tokens_per_month": 50000,
        "workflow_executions_per_month": 50,
        "storage_mb": 500,
    },
    "growth": {
        "stores": 3,
        "agent_executions_per_month": 1000,
        "products_monitored": 1000,
        "orders_processed_per_month": 5000,
        "ai_tokens_per_month": 500000,
        "workflow_executions_per_month": 500,
        "storage_mb": 5000,
    },
    "professional": {
        "stores": 10,
        "agent_executions_per_month": 5000,
        "products_monitored": 10000,
        "orders_processed_per_month": 25000,
        "ai_tokens_per_month": 2500000,
        "workflow_executions_per_month": 2500,
        "storage_mb": 25000,
    },
    "enterprise": {
        "stores": -1,
        "agent_executions_per_month": -1,
        "products_monitored": -1,
        "orders_processed_per_month": -1,
        "ai_tokens_per_month": -1,
        "workflow_executions_per_month": -1,
        "storage_mb": -1,
    },
}


@pytest.fixture(autouse=True)
def _reset_plan_limits():
    yield
    db = SessionLocal()
    try:
        for name, limits in PLANS.items():
            plan = db.query(Plan).filter_by(name=name).first()
            if plan is not None:
                plan.limits_json = dict(limits)
        db.commit()
    finally:
        db.close()


def _set_limits(plan_name: str, limits: dict):
    db = SessionLocal()
    try:
        plan = db.query(Plan).filter_by(name=plan_name).first()
        merged = dict(plan.limits_json or {})
        merged.update(limits)
        plan.limits_json = merged
        db.commit()
    finally:
        db.close()


def _set_full_limits():
    db = SessionLocal()
    try:
        for name, limits in FULL_LIMITS.items():
            plan = db.query(Plan).filter_by(name=name).first()
            if plan is not None:
                plan.limits_json = dict(limits)
        db.commit()
    finally:
        db.close()


def _setup(client, outbox, email=None):
    if email is None:
        email = f"seller-{uuid.uuid4().hex[:8]}@example.com"
    _user, token, _refresh = register_user(client, outbox, email=email)
    org = make_org(client, token)
    return token, org


def _auth(token):
    return auth_headers(token)


def _create_store(client, token, org_id, provider="shopify", provider_store_id="store-1"):
    return client.post(
        f"/api/v1/stores?organization_id={org_id}",
        json={"provider": provider, "provider_store_id": provider_store_id, "name": "Test Store"},
        headers=_auth(token),
    )


def _create_product(client, token, org_id, sku="SKU-1"):
    return client.post(
        f"/api/v1/products?organization_id={org_id}",
        json={"sku": sku, "name": "Test Product"},
        headers=_auth(token),
    )


def _subscribe(client, token, org_id, plan="growth", payment_method="pm_card_visa"):
    return client.post(
        f"/api/v1/billing/subscriptions?organization_id={org_id}",
        json={"plan_name": plan, "payment_method": payment_method},
        headers=_auth(token),
    )


def _db():
    return SessionLocal()


# ---------------------------------------------------------------------------
# v1.2 - Subscription and Billing
# ---------------------------------------------------------------------------


def test_list_plans_have_limits_and_no_prices(client, outbox):
    token, org = _setup(client, outbox)
    response = client.get(f"/api/v1/billing/plans?organization_id={org['id']}", headers=_auth(token))
    assert response.status_code == 200, response.text
    plans = response.json()["data"]
    assert {plan["name"] for plan in plans} == {"starter", "growth", "professional", "enterprise"}
    for plan in plans:
        assert plan["price_minor"] is None
        assert plan["stripe_price_id"] is None
        assert isinstance(plan["limits"], dict)


def test_current_subscription_without_subscription_is_starter(client, outbox):
    token, org = _setup(client, outbox)
    response = client.get(f"/api/v1/billing/subscription?organization_id={org['id']}", headers=_auth(token))
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["subscription"] is None
    assert data["plan"]["name"] == "starter"


def test_subscribe_with_test_card_creates_stub_subscription(client, outbox):
    token, org = _setup(client, outbox)
    response = _subscribe(client, token, org["id"], plan="growth")
    assert response.status_code == 201, response.text
    data = response.json()["data"]
    subscription = data["subscription"]
    assert subscription["plan"] == "growth"
    assert subscription["status"] == "active"
    assert subscription["provider_mode"] == "stub"
    assert subscription["stripe_subscription_id"].startswith("stub_sub_")
    assert subscription["stripe_customer_id"].startswith("stub_cus_")
    db = _db()
    try:
        stored = db.query(Subscription).filter_by(organization_id=org["id"]).first()
        assert stored is not None
        assert stored.status == "active"
        note = (
            db.query(Notification)
            .filter_by(organization_id=org["id"], notification_type="subscription_changed")
            .first()
        )
        assert note is not None
        assert note.severity == "info"
    finally:
        db.close()


def test_subscribe_with_declined_card_records_failure(client, outbox):
    token, org = _setup(client, outbox)
    response = _subscribe(client, token, org["id"], plan="growth", payment_method="pm_card_chargeDeclined")
    assert response.status_code == 402, response.text
    db = _db()
    try:
        stored = db.query(Subscription).filter_by(organization_id=org["id"]).first()
        assert stored is not None
        assert stored.status == "incomplete"
        attempt = db.query(PaymentAttempt).filter_by(organization_id=org["id"]).first()
        assert attempt is not None
        assert attempt.status == "failed"
        assert attempt.failure_code == "card_declined"
        note = db.query(Notification).filter_by(organization_id=org["id"], notification_type="payment_failed").first()
        assert note is not None
        assert note.severity == "critical"
    finally:
        db.close()


def test_upgrade_applies_at_once(client, outbox):
    token, org = _setup(client, outbox)
    assert _subscribe(client, token, org["id"], plan="starter").status_code == 201
    response = client.post(
        f"/api/v1/billing/subscriptions/change-plan?organization_id={org['id']}",
        json={"plan_name": "professional"},
        headers=_auth(token),
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["subscription"]["plan"] == "professional"
    assert data["subscription"]["pending_plan"] is None


def test_downgrade_is_scheduled_not_immediate(client, outbox):
    token, org = _setup(client, outbox)
    assert _subscribe(client, token, org["id"], plan="professional").status_code == 201
    response = client.post(
        f"/api/v1/billing/subscriptions/change-plan?organization_id={org['id']}",
        json={"plan_name": "growth"},
        headers=_auth(token),
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["subscription"]["plan"] == "professional"
    assert data["subscription"]["pending_plan"] == "growth"
    assert data["subscription"]["pending_plan_effective_at"] is not None


def test_cancel_at_period_end_then_reactivate(client, outbox):
    token, org = _setup(client, outbox)
    assert _subscribe(client, token, org["id"], plan="growth").status_code == 201
    response = client.post(
        f"/api/v1/billing/subscriptions/cancel?organization_id={org['id']}",
        json={"at_period_end": True},
        headers=_auth(token),
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["subscription"]["status"] == "active"
    assert data["subscription"]["cancel_at_period_end"] is True
    response = client.post(
        f"/api/v1/billing/subscriptions/reactivate?organization_id={org['id']}",
        headers=_auth(token),
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["subscription"]["cancel_at_period_end"] is False


def test_cancel_immediately(client, outbox):
    token, org = _setup(client, outbox)
    assert _subscribe(client, token, org["id"], plan="growth").status_code == 201
    response = client.post(
        f"/api/v1/billing/subscriptions/cancel?organization_id={org['id']}",
        json={"at_period_end": False},
        headers=_auth(token),
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["subscription"]["status"] == "canceled"
    assert data["subscription"]["canceled_at"] is not None


def test_usage_dashboard_counts_real_stored_usage(client, outbox):
    _set_full_limits()
    token, org = _setup(client, outbox)
    assert _create_store(client, token, org["id"]).status_code == 201
    assert _create_product(client, token, org["id"]).status_code == 201
    response = client.get(f"/api/v1/billing/usage?organization_id={org['id']}", headers=_auth(token))
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["plan"] == "starter"
    assert data["token_source"] == "stub"
    assert data["metrics"]["stores"]["used"] == 1
    assert data["metrics"]["stores"]["limit"] == 1
    assert data["metrics"]["stores"]["over"] is True
    assert data["metrics"]["products_monitored"]["used"] == 1
    assert data["metrics"]["products_monitored"]["limit"] == 100
    assert data["metrics"]["products_monitored"]["over"] is False
    assert data["metrics"]["storage_mb"]["available"] is False
    assert data["metrics"]["storage_mb"]["reason"]
    db = _db()
    try:
        row = db.query(UsageRecord).filter_by(organization_id=org["id"], metric="stores").first()
        assert row is not None
        assert row.quantity == 1
    finally:
        db.close()


def test_store_limit_is_enforced(client, outbox):
    token, org = _setup(client, outbox)
    assert _create_store(client, token, org["id"]).status_code == 201
    response = _create_store(client, token, org["id"], provider="ebay", provider_store_id="store-2")
    assert response.status_code == 403, response.text
    assert "Plan limit reached" in response.text


def test_product_limit_is_enforced(client, outbox):
    token, org = _setup(client, outbox)
    _set_limits("starter", {"products_monitored": 1})
    assert _create_product(client, token, org["id"], sku="SKU-1").status_code == 201
    response = _create_product(client, token, org["id"], sku="SKU-2")
    assert response.status_code == 403, response.text
    assert "Plan limit reached" in response.text


def test_agent_execution_limit_is_enforced(client, outbox):
    token, org = _setup(client, outbox)
    _set_limits("starter", {"agent_executions_per_month": 0})
    response = client.post(
        f"/api/v1/agents/product_research/runs?organization_id={org['id']}",
        json={"trigger": "manual", "inputs": {}},
        headers=_auth(token),
    )
    assert response.status_code == 403, response.text
    assert "Plan limit reached" in response.text


def test_workflow_execution_limit_is_enforced(client, outbox):
    token, org = _setup(client, outbox)
    assert _subscribe(client, token, org["id"], plan="growth").status_code == 201
    _set_limits("growth", {"workflow_executions_per_month": 0})
    response = client.post(
        f"/api/v1/automation/workflows/run?organization_id={org['id']}",
        json={"workflow_name": "inventory_reorder", "trigger": "manual", "inputs": {}},
        headers=_auth(token),
    )
    assert response.status_code == 403, response.text
    assert "Plan limit reached" in response.text


def test_invoice_generation_is_zero_with_no_prices(client, outbox):
    token, org = _setup(client, outbox)
    assert _subscribe(client, token, org["id"], plan="growth").status_code == 201
    response = client.post(
        f"/api/v1/billing/invoices/generate?organization_id={org['id']}",
        headers=_auth(token),
    )
    assert response.status_code == 201, response.text
    invoice = response.json()["data"]
    assert invoice["number"].startswith("INV-")
    assert invoice["amount_due_minor"] == 0
    assert invoice["status"] == "paid"
    assert invoice["provider_mode"] == "stub"
    assert any("growth" in line["description"] for line in invoice["lines"])
    history = client.get(f"/api/v1/billing/invoices?organization_id={org['id']}", headers=_auth(token))
    assert history.status_code == 200
    assert len(history.json()["data"]) == 1
    db = _db()
    try:
        stored = db.query(Invoice).filter_by(organization_id=org["id"]).first()
        assert stored is not None
        assert stored.amount_due_minor == 0
    finally:
        db.close()


def test_stripe_webhook_payment_failed_marks_past_due(client, outbox):
    token, org = _setup(client, outbox)
    sub = _subscribe(client, token, org["id"], plan="growth")
    assert sub.status_code == 201
    stub_sub_id = sub.json()["data"]["subscription"]["stripe_subscription_id"]
    event = {
        "type": "invoice.payment_failed",
        "data": {
            "object": {
                "id": "stub_in_test",
                "subscription": stub_sub_id,
                "amount_due": 0,
                "currency": "usd",
                "last_payment_error": {"code": "card_declined", "message": "The card was declined."},
            }
        },
    }
    response = client.post("/api/v1/billing/webhooks/stripe", json=event)
    assert response.status_code == 200, response.text
    assert response.json()["data"]["handled"] is True
    db = _db()
    try:
        stored = db.query(Subscription).filter_by(organization_id=org["id"]).first()
        assert stored.status == "past_due"
        attempt = db.query(PaymentAttempt).filter_by(organization_id=org["id"], status="failed").first()
        assert attempt is not None
        assert attempt.failure_code == "card_declined"
        note = db.query(Notification).filter_by(organization_id=org["id"], notification_type="payment_failed").first()
        assert note is not None
    finally:
        db.close()


def test_stripe_webhook_unknown_event_is_ignored(client, outbox):
    response = client.post("/api/v1/billing/webhooks/stripe", json={"type": "customer.created", "data": {"object": {}}})
    assert response.status_code == 200, response.text
    assert response.json()["data"]["handled"] is False


def test_live_stripe_key_is_refused(monkeypatch):
    from app.billing.stripe_client import BillingError, get_stripe_client
    from app.config import settings

    monkeypatch.setattr(settings, "stripe_secret_key", "sk_live_abcdef")
    with pytest.raises(BillingError, match="Live Stripe keys are not accepted"):
        get_stripe_client()


def test_real_sdk_client_needs_a_price_id(monkeypatch):
    from app.billing.stripe_client import BillingError, StripeSdkClient, get_stripe_client
    from app.config import settings

    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_abcdef")
    client = get_stripe_client()
    assert isinstance(client, StripeSdkClient)
    assert client.provider_mode == "stripe_test"
    with pytest.raises(BillingError, match="No Stripe price id is configured"):
        client.create_subscription(customer_id="cus_test", plan_name="growth")


def test_end_to_end_billing_flow(client, outbox):
    """Subscribe, record metered usage, hit a plan limit, invoice, cancel."""
    _set_full_limits()
    token, org = _setup(client, outbox)
    sub = _subscribe(client, token, org["id"], plan="starter")
    assert sub.status_code == 201, sub.text
    assert _create_store(client, token, org["id"]).status_code == 201
    second = _create_store(client, token, org["id"], provider="ebay", provider_store_id="store-2")
    assert second.status_code == 403
    usage = client.get(f"/api/v1/billing/usage?organization_id={org['id']}", headers=_auth(token))
    assert usage.json()["data"]["metrics"]["stores"]["over"] is True
    invoice = client.post(f"/api/v1/billing/invoices/generate?organization_id={org['id']}", headers=_auth(token))
    assert invoice.status_code == 201
    assert invoice.json()["data"]["amount_due_minor"] == 0
    cancel = client.post(
        f"/api/v1/billing/subscriptions/cancel?organization_id={org['id']}",
        json={"at_period_end": False},
        headers=_auth(token),
    )
    assert cancel.status_code == 200
    assert cancel.json()["data"]["subscription"]["status"] == "canceled"


def test_billing_is_tenant_isolated(client, outbox):
    token_a, org_a = _setup(client, outbox, email="a@example.com")
    token_b, org_b = _setup(client, outbox, email="b@example.com")
    assert _subscribe(client, token_a, org_a["id"], plan="growth").status_code == 201
    response = client.get(f"/api/v1/billing/subscription?organization_id={org_a['id']}", headers=_auth(token_b))
    assert response.status_code == 404
    response = client.get(f"/api/v1/billing/usage?organization_id={org_a['id']}", headers=_auth(token_b))
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# v1.2.1 - Notifications and Reporting
# ---------------------------------------------------------------------------


def test_notifications_list_mark_read_and_preferences(client, outbox):
    token, org = _setup(client, outbox)
    assert _subscribe(client, token, org["id"], plan="growth").status_code == 201
    response = client.get(f"/api/v1/notifications?organization_id={org['id']}", headers=_auth(token))
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["unread_count"] >= 1
    notifications = data["data"]
    assert notifications[0]["notification_type"] == "subscription_changed"
    deliveries = notifications[0]["deliveries"]
    assert any(d["channel"] == "in_app" and d["status"] == "delivered" for d in deliveries)
    assert any(d["channel"] == "email" and d["status"] == "delivered" for d in deliveries)
    note_id = notifications[0]["id"]
    read = client.post(f"/api/v1/notifications/{note_id}/read?organization_id={org['id']}", headers=_auth(token))
    assert read.status_code == 200
    assert read.json()["data"]["status"] == "read"
    prefs = client.get(f"/api/v1/notifications/preferences?organization_id={org['id']}", headers=_auth(token))
    assert prefs.status_code == 200
    assert prefs.json()["data"]["email_enabled"] is True
    updated = client.patch(
        f"/api/v1/notifications/preferences?organization_id={org['id']}",
        json={"email_enabled": False, "daily_summary": False},
        headers=_auth(token),
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["email_enabled"] is False
    assert updated.json()["data"]["daily_summary"] is False


def test_email_preference_off_suppresses_email_delivery(client, outbox):
    token, org = _setup(client, outbox)
    client.patch(
        f"/api/v1/notifications/preferences?organization_id={org['id']}",
        json={"email_enabled": False},
        headers=_auth(token),
    )
    assert _subscribe(client, token, org["id"], plan="growth").status_code == 201
    db = _db()
    try:
        note = (
            db.query(Notification)
            .filter_by(organization_id=org["id"], notification_type="subscription_changed")
            .first()
        )
        assert note is not None
        from app.models import NotificationDelivery

        deliveries = db.query(NotificationDelivery).filter_by(notification_id=note.id).all()
        assert all(d.channel == "in_app" for d in deliveries)
        assert all(d.status == "delivered" for d in deliveries)
    finally:
        db.close()


def test_generate_all_report_types(client, outbox):
    token, org = _setup(client, outbox)
    for report_type in ("daily_summary", "weekly_report", "profit", "inventory", "agent_activity", "automation"):
        response = client.post(
            f"/api/v1/reports/generate?organization_id={org['id']}",
            json={"report_type": report_type},
            headers=_auth(token),
        )
        assert response.status_code == 201, response.text
        report = response.json()["data"]
        assert report["status"] == "generated"
        assert report["report_type"] == report_type
    profit = client.get(f"/api/v1/reports?organization_id={org['id']}", headers=_auth(token))
    reports = {r["report_type"]: r for r in profit.json()["data"]}
    assert reports["profit"]["summary"]["profit"]["available"] is False
    assert "No profit calculations" in reports["profit"]["summary"]["profit"]["reason"]
    db = _db()
    try:
        assert db.query(Report).filter_by(organization_id=org["id"]).count() == 6
    finally:
        db.close()


def test_report_csv_export(client, outbox):
    token, org = _setup(client, outbox)
    response = client.post(
        f"/api/v1/reports/generate?organization_id={org['id']}",
        json={"report_type": "agent_activity"},
        headers=_auth(token),
    )
    assert response.status_code == 201
    report_id = response.json()["data"]["id"]
    export = client.get(f"/api/v1/reports/{report_id}/export.csv?organization_id={org['id']}", headers=_auth(token))
    assert export.status_code == 200
    assert "agent_id" in export.text
    assert "status" in export.text


def test_daily_summary_celery_task_builds_report_and_notifies(client, outbox):
    from app.tasks import send_daily_summary

    token, org = _setup(client, outbox)
    result = send_daily_summary.apply(args=[org["id"]])
    assert result.get()["status"] == "generated"
    assert result.get()["notified"] == 1
    db = _db()
    try:
        report = db.query(Report).filter_by(organization_id=org["id"], report_type="daily_summary").first()
        assert report is not None
        assert report.summary_json["agent_runs_total"] == 0
        note = db.query(Notification).filter_by(organization_id=org["id"], notification_type="report_ready").first()
        assert note is not None
    finally:
        db.close()


def test_weekly_report_task_respects_preference(client, outbox):
    from app.tasks import send_weekly_report

    token, org = _setup(client, outbox)
    client.patch(
        f"/api/v1/notifications/preferences?organization_id={org['id']}",
        json={"weekly_report": False},
        headers=_auth(token),
    )
    result = send_weekly_report.apply(args=[org["id"]])
    assert result.get()["status"] == "generated"
    assert result.get()["notified"] == 0
    db = _db()
    try:
        report = db.query(Report).filter_by(organization_id=org["id"], report_type="weekly_report").first()
        assert report is not None
        assert report.summary_json["period_days"] == 7
    finally:
        db.close()


def test_notification_delivery_is_never_faked(client, outbox):
    token, org = _setup(client, outbox)
    assert _subscribe(client, token, org["id"], plan="growth").status_code == 201
    records = [json.loads(line) for line in outbox.read_text().splitlines() if line.strip()]
    assert any("Subscribed to the growth plan" in r["subject"] for r in records)
    db = _db()
    try:
        from app.models import NotificationDelivery

        delivered = db.query(NotificationDelivery).filter_by(status="delivered").count()
        assert delivered >= 2
        assert db.query(NotificationDelivery).filter_by(status="pending").count() == 0
    finally:
        db.close()


# ---------------------------------------------------------------------------
# v1.2.2 - Analytics Dashboard
# ---------------------------------------------------------------------------


def test_analytics_empty_org_reports_unavailable_not_invented(client, outbox):
    token, org = _setup(client, outbox)
    response = client.get(f"/api/v1/analytics/overview?organization_id={org['id']}", headers=_auth(token))
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    for section in (
        "store_performance",
        "product_performance",
        "profit_analytics",
        "inventory_analytics",
        "supplier_analytics",
        "competitor_analytics",
        "order_exception_analytics",
        "customer_support_analytics",
        "agent_productivity",
        "financial_impact",
    ):
        assert section in data
        assert data[section]["available"] is False
        assert data[section]["reason"]
    assert data["financial_impact"]["data"]["total_impact_minor"] == 0


def test_analytics_with_real_stored_data(client, outbox):
    token, org = _setup(client, outbox)
    org_id = org["id"]
    store = _create_store(client, token, org_id)
    assert store.status_code == 201
    store_id = store.json()["data"]["id"]
    product = _create_product(client, token, org_id)
    assert product.status_code == 201
    product_id = product.json()["data"]["id"]
    profit = client.post(
        f"/api/v1/profit/calculate?organization_id={org_id}",
        json={
            "product_id": product_id,
            "store_id": store_id,
            "selling_price_minor": 10000,
            "product_cost_minor": 4000,
            "marketplace_fee_minor": 1000,
            "payment_fee_minor": 300,
            "shipping_minor": 500,
            "fulfilment_minor": 200,
            "packaging_minor": 100,
            "advertising_minor": 500,
            "return_allowance_minor": 200,
        },
        headers=_auth(token),
    )
    assert profit.status_code == 201, profit.text
    assert profit.json()["data"]["net_contribution_minor"] == 3200
    db = _db()
    try:
        from app.models import Order, OrderItem

        order = Order(
            organization_id=org_id,
            store_id=store_id,
            provider_order_id="ord-1",
            order_number="1001",
            status="fulfilled",
            total_minor=10000,
            currency_code="USD",
        )
        db.add(order)
        db.flush()
        db.add(OrderItem(order_id=order.id, product_id=product_id, quantity=2, price_minor=10000, currency_code="USD"))
        db.commit()
    finally:
        db.close()
    run = client.post(
        f"/api/v1/agents/product_research/runs?organization_id={org_id}",
        json={"trigger": "manual", "inputs": {}},
        headers=_auth(token),
    )
    assert run.status_code == 201, run.text
    response = client.get(f"/api/v1/analytics/overview?organization_id={org_id}", headers=_auth(token))
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["store_performance"]["available"] is True
    store_row = data["store_performance"]["data"]["stores"][0]
    assert store_row["orders"] == 1
    assert store_row["revenue_minor"] == 10000
    assert data["product_performance"]["available"] is True
    product_row = data["product_performance"]["data"]["products"][0]
    assert product_row["units_sold"] == 2
    assert product_row["revenue_minor"] == 20000
    assert product_row["latest_net_contribution_minor"] == 3200
    assert data["profit_analytics"]["available"] is True
    assert data["profit_analytics"]["data"]["net_contribution_minor"] == 3200
    assert data["profit_analytics"]["data"]["gross_profit_minor"] == 3900
    assert data["agent_productivity"]["available"] is True
    assert data["agent_productivity"]["data"]["total_runs"] >= 1
    assert data["agent_productivity"]["data"]["token_source"] == "stub"
    assert data["inventory_analytics"]["available"] is False
    assert data["supplier_analytics"]["available"] is False
    assert data["financial_impact"]["data"]["decisions_without_calculable_impact"] >= 0
