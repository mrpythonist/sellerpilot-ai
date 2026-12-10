"""Agent workforce tests (Phase 4, v1.0 to v1.0.5).

Runs execute through the LangGraph engine with the stub model
provider, never a live model call. Publishing and message sending
are verified to fail honestly as not supported, because no adapter
supports them yet. No test here claims a live LLM run, a real
agent conversation, or a real marketplace action.
"""

import uuid
from datetime import datetime, timedelta, timezone

from conftest import auth_headers, make_org, register_user
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agents.model import ModelRouter, estimate_tokens
from app.agents.permissions import check_permission
from app.models import (
    Conversation,
    Customer,
    CustomerMessage,
    InventoryLevel,
    Listing,
    Order,
    Organization,
    Product,
    Supplier,
)


def _db():
    engine = create_engine("sqlite:///./test.db", connect_args={"check_same_thread": False})
    return sessionmaker(bind=engine, expire_on_commit=False)()


def _setup(client, outbox, suffix):
    _user, token, _refresh = register_user(client, outbox, email=f"agent-{suffix}@example.com")
    org = make_org(client, token, f"Agent Org {suffix}")
    created = client.post(
        f"/api/v1/stores?organization_id={org['id']}",
        json={"provider": "shopify", "provider_store_id": f"agent-{suffix}.myshopify.com", "name": "Agent Store"},
        headers=auth_headers(token),
    )
    assert created.status_code == 201, created.text
    store = created.json()["data"]
    return token, org, store


def _seed_product(db, org_id, suffix, **overrides):
    product = Product(
        organization_id=uuid.UUID(org_id),
        sku=f"SKU-{suffix}",
        name=f"Test Widget {suffix}",
        description="A test widget with a long enough description to score well on listings.",
        brand="TestBrand",
        gtin="4006381333931",
        category="widgets",
        **overrides,
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


def _seed_listing(db, org_id, store_id, product_id, suffix, price_minor=10000, title="Test Widget"):
    listing = Listing(
        organization_id=uuid.UUID(org_id),
        store_id=uuid.UUID(store_id),
        product_id=product_id,
        provider_listing_id=f"listing-{suffix}",
        title=title,
        description=(
            "A test widget listing with a description longer than one hundred characters "
            "so the quality scorer is happy."
        ),
        price_minor=price_minor,
        currency_code="USD",
        quantity=5,
        status="active",
    )
    db.add(listing)
    db.commit()
    db.refresh(listing)
    return listing


def _run_agent(client, token, org, agent_name, inputs=None):
    response = client.post(
        f"/api/v1/agents/{agent_name}/runs?organization_id={org['id']}",
        json={"inputs": inputs or {}},
        headers=auth_headers(token),
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


# --- registry and config ---


def test_registry_lists_eight_agents(client, outbox):
    token, org, _store = _setup(client, outbox, "reg")
    response = client.get(f"/api/v1/agents?organization_id={org['id']}", headers=auth_headers(token))
    assert response.status_code == 200, response.text
    agents = response.json()["data"]
    assert len(agents) == 8
    names = {agent["name"] for agent in agents}
    assert names == {
        "product_research",
        "competitor_intelligence",
        "listing_optimization",
        "inventory_intelligence",
        "profit_intelligence",
        "supplier_intelligence",
        "customer_support",
        "order_operations",
    }
    kinds = {agent["name"]: agent["kind"] for agent in agents}
    assert kinds["inventory_intelligence"] == "deterministic"
    assert kinds["profit_intelligence"] == "deterministic"
    assert kinds["supplier_intelligence"] == "deterministic"
    assert kinds["product_research"] == "langgraph"


def test_unknown_agent_returns_404(client, outbox):
    token, org, _store = _setup(client, outbox, "unk")
    response = client.post(
        f"/api/v1/agents/no_such_agent/runs?organization_id={org['id']}",
        json={"inputs": {}},
        headers=auth_headers(token),
    )
    assert response.status_code == 404


def test_agent_config_update(client, outbox):
    token, org, _store = _setup(client, outbox, "cfg")
    response = client.patch(
        f"/api/v1/agents/product_research/config?organization_id={org['id']}",
        json={"token_budget": 5000, "timeout_seconds": 120, "retry_limit": 1},
        headers=auth_headers(token),
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["token_budget"] == 5000
    assert data["timeout_seconds"] == 120
    assert data["retry_limit"] == 1
    config = client.get(
        f"/api/v1/agents/product_research/config?organization_id={org['id']}",
        headers=auth_headers(token),
    )
    assert config.status_code == 200, config.text
    assert config.json()["data"]["token_budget"] == 5000
    assert config.json()["data"]["permission_level"] == "recommend"


# --- product research agent (v1.0.1) ---


def test_product_research_run_completes_with_decision(client, outbox):
    token, org, _store = _setup(client, outbox, "res")
    db = _db()
    product = _seed_product(db, org["id"], "res")
    db.close()
    run = _run_agent(client, token, org, "product_research", {"product_ids": [str(product.id)]})
    assert run["status"] == "completed", run
    assert run["output"]["ranked_products"], "expected a ranked product"
    ranked = run["output"]["ranked_products"][0]
    assert ranked["product_id"] == str(product.id)
    assert ranked["total_score"] is None or 0 <= ranked["total_score"] <= 100
    steps = client.get(
        f"/api/v1/agents/runs/{run['id']}/steps?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert steps.status_code == 200
    step_names = [step["step_name"] for step in steps.json()["data"]]
    for expected in ("load_context", "analyze", "decide", "execute", "verify", "finalize"):
        assert expected in step_names, step_names
    decisions = client.get(
        f"/api/v1/agents/runs/{run['id']}/decisions?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert decisions.status_code == 200
    assert len(decisions.json()["data"]) == 1
    decision = decisions.json()["data"][0]
    assert decision["execution_status"] == "verified"
    assert decision["confidence_reason"]
    assert decision["data_sources"]["items"]
    tool_calls = client.get(
        f"/api/v1/agents/runs/{run['id']}/tool-calls?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert tool_calls.status_code == 200
    assert any(call["tool_name"] == "research_compute" for call in tool_calls.json()["data"])
    db = _db()
    from app.models import ResearchRun

    assert db.query(ResearchRun).filter_by(organization_id=uuid.UUID(org["id"])).count() == 1
    db.close()


def test_product_research_watchlist(client, outbox):
    token, org, _store = _setup(client, outbox, "watch")
    db = _db()
    product = _seed_product(db, org["id"], "watch")
    db.close()
    run = _run_agent(client, token, org, "product_research", {"watchlist_product_ids": [str(product.id)]})
    assert run["status"] == "completed", run
    db = _db()
    from app.models import ProductWatchlist

    assert (
        db.query(ProductWatchlist).filter_by(organization_id=uuid.UUID(org["id"]), product_id=product.id).count() == 1
    )
    db.close()


# --- competitor intelligence agent (v1.0.2) ---


def test_competitor_price_change_detected(client, outbox):
    token, org, store = _setup(client, outbox, "comp")
    db = _db()
    product = _seed_product(db, org["id"], "comp")
    listing = _seed_listing(db, org["id"], store["id"], product.id, "comp", price_minor=10000)
    db.close()
    created = client.post(
        f"/api/v1/competitor-trackings?organization_id={org['id']}",
        json={"product_id": str(product.id), "provider": "shopify", "provider_listing_id": listing.provider_listing_id},
        headers=auth_headers(token),
    )
    assert created.status_code == 201, created.text
    tracking = created.json()["data"]
    first = client.post(
        f"/api/v1/competitor-trackings/{tracking['id']}/snapshots?organization_id={org['id']}",
        headers=auth_headers(token),
    )
    assert first.status_code == 201, first.text
    assert first.json()["data"]["changes"][0]["change"] == "new_competitor"
    db = _db()
    stored = db.get(Listing, listing.id)
    stored.price_minor = 12000
    db.commit()
    db.close()
    second = client.post(
        f"/api/v1/competitor-trackings/{tracking['id']}/snapshots?organization_id={org['id']}",
        headers=auth_headers(token),
    )
    assert second.status_code == 201, second.text
    changes = second.json()["data"]["changes"]
    assert any(change["change"] == "price_increase" for change in changes), changes
    alerts = client.get(f"/api/v1/competitor-alerts?organization_id={org['id']}", headers=auth_headers(token))
    assert alerts.status_code == 200
    assert any(alert["change"] == "price_increase" for alert in alerts.json()["data"])
    report = client.get(
        f"/api/v1/competitor-trackings/{tracking['id']}/report?organization_id={org['id']}",
        headers=auth_headers(token),
    )
    assert report.status_code == 200
    assert report.json()["data"]["lowest_price_minor"] == 10000
    assert report.json()["data"]["highest_price_minor"] == 12000
    assert report.json()["data"]["review_data_available"] is False


def test_competitor_tracking_without_listing_is_unavailable(client, outbox):
    token, org, _store = _setup(client, outbox, "compna")
    created = client.post(
        f"/api/v1/competitor-trackings?organization_id={org['id']}",
        json={"provider": "ebay", "provider_listing_id": "no-such-listing"},
        headers=auth_headers(token),
    )
    assert created.status_code == 201, created.text
    snapshot = client.post(
        f"/api/v1/competitor-trackings/{created.json()['data']['id']}/snapshots?organization_id={org['id']}",
        headers=auth_headers(token),
    )
    assert snapshot.status_code == 404
    run = _run_agent(client, token, org, "competitor_intelligence", {})
    assert run["status"] == "completed", run
    assert run["output"]["unavailable"] == 1


# --- listing optimization agent (v1.0.3) ---


def _grant_execute(client, token, org, agent_name):
    """Grant an agent Execute permission, as a seller must do before
    the agent can publish, send, or resolve anything."""
    response = client.patch(
        f"/api/v1/agents/{agent_name}/config?organization_id={org['id']}",
        json={"permission_level": "execute"},
        headers=auth_headers(token),
    )
    assert response.status_code == 200, response.text


def test_listing_agent_approval_publish_not_supported(client, outbox):
    token, org, store = _setup(client, outbox, "list")
    _grant_execute(client, token, org, "listing_optimization")
    db = _db()
    product = _seed_product(db, org["id"], "list")
    listing = _seed_listing(db, org["id"], store["id"], product.id, "list")
    db.close()
    run = _run_agent(client, token, org, "listing_optimization", {"listing_ids": [str(listing.id)]})
    assert run["status"] == "waiting_approval", run
    approvals = client.get(f"/api/v1/approvals?organization_id={org['id']}&status=pending", headers=auth_headers(token))
    assert approvals.status_code == 200
    pending = [row for row in approvals.json()["data"] if row["agent_run_id"] == run["id"]]
    assert len(pending) == 1
    assert pending[0]["action_type"] == "listing_publish"
    drafts = client.get(f"/api/v1/drafts?organization_id={org['id']}", headers=auth_headers(token))
    assert drafts.status_code == 200
    assert len(drafts.json()["data"]) == 1
    assert drafts.json()["data"][0]["status"] == "draft"
    approved = client.post(
        f"/api/v1/approvals/{pending[0]['id']}/approve?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["data"]["run"]["status"] == "completed"
    drafts = client.get(f"/api/v1/drafts?organization_id={org['id']}", headers=auth_headers(token))
    assert drafts.json()["data"][0]["status"] == "publish_failed"
    assert "not supported" in drafts.json()["data"][0]["publish_result"]
    decisions = client.get(
        f"/api/v1/agents/runs/{run['id']}/decisions?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert decisions.json()["data"][0]["execution_status"] == "unverified"
    history = client.get(
        f"/api/v1/executions?organization_id={org['id']}&agent_run_id={run['id']}",
        headers=auth_headers(token),
    )
    assert history.status_code == 200
    assert history.json()["data"][0]["verified"] is False
    assert history.json()["data"][0]["result"]["publish_results"][0]["result"] == "not_supported"


def test_listing_agent_reject_stops_publish(client, outbox):
    token, org, store = _setup(client, outbox, "listrej")
    _grant_execute(client, token, org, "listing_optimization")
    db = _db()
    product = _seed_product(db, org["id"], "listrej")
    listing = _seed_listing(db, org["id"], store["id"], product.id, "listrej")
    db.close()
    run = _run_agent(client, token, org, "listing_optimization", {"listing_ids": [str(listing.id)]})
    assert run["status"] == "waiting_approval", run
    approvals = client.get(f"/api/v1/approvals?organization_id={org['id']}&status=pending", headers=auth_headers(token))
    pending = [row for row in approvals.json()["data"] if row["agent_run_id"] == run["id"]]
    rejected = client.post(
        f"/api/v1/approvals/{pending[0]['id']}/reject?organization_id={org['id']}",
        json={"reason": "Title needs work."},
        headers=auth_headers(token),
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["data"]["run"]["status"] == "completed"
    decisions = client.get(
        f"/api/v1/agents/runs/{run['id']}/decisions?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert decisions.json()["data"][0]["execution_status"] == "rejected"
    drafts = client.get(f"/api/v1/drafts?organization_id={org['id']}", headers=auth_headers(token))
    assert drafts.json()["data"][0]["status"] == "draft"


def test_listing_quality_endpoint_and_manual_draft_flow(client, outbox):
    token, org, store = _setup(client, outbox, "qual")
    _grant_execute(client, token, org, "listing_optimization")
    db = _db()
    product = _seed_product(db, org["id"], "qual")
    listing = _seed_listing(db, org["id"], store["id"], product.id, "qual", title="Short")
    db.close()
    quality = client.get(
        f"/api/v1/listings/{listing.id}/quality?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert quality.status_code == 200, quality.text
    assert quality.json()["data"]["score"] >= 50
    draft = client.post(
        f"/api/v1/listings/{listing.id}/drafts?organization_id={org['id']}",
        json={"title": "TestBrand Test Widget qual", "description": "A better description.", "keywords": ["widget"]},
        headers=auth_headers(token),
    )
    assert draft.status_code == 201, draft.text
    draft_id = draft.json()["data"]["id"]
    assert draft.json()["data"]["original_title"] == "Short"
    assert draft.json()["data"]["title"] == "TestBrand Test Widget qual"
    per_listing = client.get(
        f"/api/v1/listings/{listing.id}/drafts?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert per_listing.status_code == 200, per_listing.text
    assert len(per_listing.json()["data"]) == 1
    assert per_listing.json()["data"][0]["id"] == draft_id
    approved = client.post(
        f"/api/v1/listings/drafts/{draft_id}/approve?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert approved.status_code == 200
    assert approved.json()["data"]["status"] == "approved"
    published = client.post(
        f"/api/v1/listings/drafts/{draft_id}/publish?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert published.status_code == 200, published.text
    assert published.json()["data"]["status"] == "publish_failed"
    assert published.json()["data"]["publish_result_detail"] == "not_supported"


# --- customer support agent (v1.0.4) ---


def _seed_conversation(db, org_id, store_id, suffix, body, order_id=None):
    customer = Customer(
        organization_id=uuid.UUID(org_id),
        store_id=uuid.UUID(store_id),
        provider_customer_id=f"cust-{suffix}",
        name="Test Customer",
        email="customer@example.com",
    )
    db.add(customer)
    db.flush()
    conversation = Conversation(
        organization_id=uuid.UUID(org_id),
        store_id=uuid.UUID(store_id),
        customer_id=customer.id,
        order_id=order_id,
        provider_conversation_id=f"conv-{suffix}",
        status="open",
        last_message_at=datetime.now(timezone.utc),
    )
    db.add(conversation)
    db.flush()
    message = CustomerMessage(
        conversation_id=conversation.id,
        direction="inbound",
        sender="customer@example.com",
        body=body,
        classification="unclassified",
    )
    db.add(message)
    db.commit()
    db.refresh(conversation)
    return conversation


def test_support_agent_classifies_escalates_and_send_not_supported(client, outbox):
    token, org, store = _setup(client, outbox, "sup")
    _grant_execute(client, token, org, "customer_support")
    db = _db()
    shipping_conv = _seed_conversation(
        db, org["id"], store["id"], "ship", "Where is my order? The tracking page shows nothing."
    )
    refund_conv = _seed_conversation(db, org["id"], store["id"], "refund", "I want a refund, the item arrived broken.")
    db.close()
    run = _run_agent(client, token, org, "customer_support", {})
    assert run["status"] == "waiting_approval", run
    output = run["output"]
    by_conv = {reply["conversation_id"]: reply for reply in output["replies"]}
    assert by_conv[str(shipping_conv.id)]["classification"] == "shipping"
    assert by_conv[str(shipping_conv.id)]["sensitive"] is False
    assert by_conv[str(refund_conv.id)]["classification"] == "refund"
    assert by_conv[str(refund_conv.id)]["sensitive"] is True
    assert output["escalated"] == 1
    db = _db()
    escalated = db.get(Conversation, refund_conv.id)
    assert escalated.status == "escalated"
    db.close()
    approvals = client.get(f"/api/v1/approvals?organization_id={org['id']}&status=pending", headers=auth_headers(token))
    pending = [row for row in approvals.json()["data"] if row["agent_run_id"] == run["id"]]
    approved = client.post(
        f"/api/v1/approvals/{pending[0]['id']}/approve?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["data"]["run"]["status"] == "completed"
    history = client.get(
        f"/api/v1/executions?organization_id={org['id']}&agent_run_id={run['id']}",
        headers=auth_headers(token),
    )
    assert history.json()["data"][0]["verified"] is False
    assert history.json()["data"][0]["result"]["send_results"][0]["result"] == "not_supported"
    db = _db()
    assert db.query(CustomerMessage).filter_by(conversation_id=shipping_conv.id, direction="outbound").count() == 0
    db.close()


def test_support_draft_template_and_analytics(client, outbox):
    token, org, store = _setup(client, outbox, "supt")
    db = _db()
    conversation = _seed_conversation(db, org["id"], store["id"], "tmpl", "When will my order arrive?")
    db.close()
    template = client.post(
        f"/api/v1/support/templates?organization_id={org['id']}",
        json={
            "name": "Shipping",
            "category": "shipping",
            "body_template": "Hello, your order {order_number} is on its way.",
        },
        headers=auth_headers(token),
    )
    assert template.status_code == 201, template.text
    draft = client.post(
        f"/api/v1/support/conversations/{conversation.id}/draft?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert draft.status_code == 200, draft.text
    assert draft.json()["data"]["classification"] == "shipping"
    assert "on its way" in draft.json()["data"]["reply"]
    escalated = client.post(
        f"/api/v1/support/conversations/{conversation.id}/escalate?organization_id={org['id']}",
        headers=auth_headers(token),
    )
    assert escalated.status_code == 200
    assert escalated.json()["data"]["status"] == "escalated"
    analytics = client.get(f"/api/v1/support/analytics?organization_id={org['id']}", headers=auth_headers(token))
    assert analytics.status_code == 200
    assert analytics.json()["data"]["conversations"] == 1
    assert analytics.json()["data"]["by_status"]["escalated"] == 1


# --- order operations agent (v1.0.5) ---


def _seed_order(db, org_id, store_id, suffix, status, ordered_days_ago, fulfilled=False):
    ordered_at = datetime.now(timezone.utc) - timedelta(days=ordered_days_ago)
    order = Order(
        organization_id=uuid.UUID(org_id),
        store_id=uuid.UUID(store_id),
        provider_order_id=f"order-{suffix}",
        order_number=f"ORD-{suffix}",
        status=status,
        total_minor=5000,
        currency_code="USD",
        ordered_at=ordered_at,
        fulfilled_at=ordered_at + timedelta(days=1) if fulfilled else None,
        tracking_number="TRK-1" if fulfilled else None,
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def test_order_scan_creates_exceptions_and_resolve(client, outbox):
    token, org, store = _setup(client, outbox, "ord")
    db = _db()
    _seed_order(db, org["id"], store["id"], "pay", "payment_failed", 1)
    _seed_order(db, org["id"], store["id"], "late", "processing", 10)
    db.close()
    scan = client.post(f"/api/v1/orders/scan?organization_id={org['id']}", headers=auth_headers(token))
    assert scan.status_code == 201, scan.text
    assert scan.json()["data"]["orders_checked"] == 2
    assert scan.json()["data"]["exceptions_created"] == 2
    again = client.post(f"/api/v1/orders/scan?organization_id={org['id']}", headers=auth_headers(token))
    assert again.json()["data"]["exceptions_created"] == 0
    assert again.json()["data"]["exceptions_reused"] == 2
    rows = client.get(f"/api/v1/orders/exceptions?organization_id={org['id']}", headers=auth_headers(token))
    assert rows.status_code == 200
    types = {row["exception_type"] for row in rows.json()["data"]}
    assert "payment_issue" in types
    assert "late_delivery_risk" in types
    first = rows.json()["data"][0]
    resolved = client.post(
        f"/api/v1/orders/exceptions/{first['id']}/resolve?organization_id={org['id']}",
        json={"resolution": "Contacted the buyer.", "status": "resolved"},
        headers=auth_headers(token),
    )
    assert resolved.status_code == 200
    assert resolved.json()["data"]["status"] == "resolved"


def test_order_agent_detects_and_approves_resolutions(client, outbox):
    token, org, store = _setup(client, outbox, "ordag")
    _grant_execute(client, token, org, "order_operations")
    db = _db()
    _seed_order(db, org["id"], store["id"], "pay2", "payment_failed", 1)
    db.close()
    run = _run_agent(client, token, org, "order_operations", {})
    assert run["status"] == "waiting_approval", run
    assert len(run["output"]["exceptions"]) == 1
    assert run["output"]["exceptions"][0]["exception_type"] == "payment_issue"
    approvals = client.get(f"/api/v1/approvals?organization_id={org['id']}&status=pending", headers=auth_headers(token))
    pending = [row for row in approvals.json()["data"] if row["agent_run_id"] == run["id"]]
    approved = client.post(
        f"/api/v1/approvals/{pending[0]['id']}/approve?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["data"]["run"]["status"] == "completed"
    rows = client.get(f"/api/v1/orders/exceptions?organization_id={org['id']}", headers=auth_headers(token))
    assert rows.json()["data"][0]["status"] == "in_progress"
    assert rows.json()["data"][0]["resolution"]


# --- deterministic agents ---


def test_deterministic_agents_run(client, outbox):
    token, org, store = _setup(client, outbox, "det")
    db = _db()
    product = _seed_product(db, org["id"], "det")
    db.add(
        InventoryLevel(
            organization_id=uuid.UUID(org["id"]),
            store_id=uuid.UUID(store["id"]),
            product_id=product.id,
            quantity_on_hand=10,
            quantity_available=10,
            quantity_reserved=0,
        )
    )
    supplier = Supplier(organization_id=uuid.UUID(org["id"]), name="Test Supplier", status="active")
    db.add(supplier)
    db.commit()
    db.close()
    inventory_run = _run_agent(client, token, org, "inventory_intelligence", {})
    assert inventory_run["status"] == "completed", inventory_run
    profit_run = _run_agent(
        client,
        token,
        org,
        "profit_intelligence",
        {"product_id": str(product.id), "selling_price_minor": 2000, "product_cost_minor": 1000},
    )
    assert profit_run["status"] == "completed", profit_run
    assert profit_run["output"]["net_contribution_minor"] is not None
    supplier_run = _run_agent(client, token, org, "supplier_intelligence", {})
    assert supplier_run["status"] == "completed", supplier_run


# --- permissions, emergency stop, token budget, cross-tenant ---


def test_permission_upsert_and_spending_limit_check(client, outbox):
    token, org, _store = _setup(client, outbox, "perm")
    _grant_execute(client, token, org, "listing_optimization")
    upserted = client.patch(
        f"/api/v1/permissions?organization_id={org['id']}",
        json={
            "agent_id": "listing_optimization",
            "action_type": "listing_publish",
            "permission_level": "execute",
            "requires_approval": True,
            "spending_limit_minor": 100,
        },
        headers=auth_headers(token),
    )
    assert upserted.status_code == 200, upserted.text
    listed = client.get(
        f"/api/v1/permissions?organization_id={org['id']}&agent_id=listing_optimization",
        headers=auth_headers(token),
    )
    assert len(listed.json()["data"]) == 1
    db = _db()
    org_row = db.get(Organization, uuid.UUID(org["id"]))
    over = check_permission(
        db,
        organization_id=org_row.id,
        agent_name="listing_optimization",
        action_type="listing_publish",
        amount_minor=200,
        approval_granted=True,
    )
    assert over["allowed"] is False
    assert "spending limit" in over["reason"]
    under = check_permission(
        db,
        organization_id=org_row.id,
        agent_name="listing_optimization",
        action_type="listing_publish",
        amount_minor=50,
        approval_granted=True,
    )
    assert under["allowed"] is True
    db.close()


def test_emergency_stop_blocks_runs(client, outbox):
    token, org, _store = _setup(client, outbox, "stop")
    activated = client.post(
        f"/api/v1/permissions/emergency-stop?organization_id={org['id']}",
        json={"reason": "Testing the stop."},
        headers=auth_headers(token),
    )
    assert activated.status_code == 201, activated.text
    run = _run_agent(client, token, org, "product_research", {})
    assert run["status"] == "failed", run
    assert run["error_code"] == "emergency_stop"
    released = client.post(
        f"/api/v1/permissions/emergency-stop/release?organization_id={org['id']}",
        headers=auth_headers(token),
    )
    assert released.status_code == 200
    assert released.json()["data"]["active"] is False
    run = _run_agent(client, token, org, "product_research", {})
    assert run["status"] == "completed", run


def test_token_budget_exceeded_fails_run(client, outbox):
    token, org, store = _setup(client, outbox, "tok")
    db = _db()
    product = _seed_product(db, org["id"], "tok")
    listing = _seed_listing(db, org["id"], store["id"], product.id, "tok")
    db.close()
    patched = client.patch(
        f"/api/v1/agents/listing_optimization/config?organization_id={org['id']}",
        json={"token_budget": 1},
        headers=auth_headers(token),
    )
    assert patched.status_code == 200
    run = _run_agent(client, token, org, "listing_optimization", {"listing_ids": [str(listing.id)]})
    assert run["status"] == "failed", run
    assert run["error_code"] == "token_budget_exceeded"
    retried = client.post(
        f"/api/v1/agents/runs/{run['id']}/retry?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert retried.status_code == 201, retried.text
    assert retried.json()["data"]["id"] != run["id"]
    assert retried.json()["data"]["status"] == "failed"


def test_cross_tenant_run_returns_404(client, outbox):
    token_a, org_a, _store_a = _setup(client, outbox, "tena")
    token_b, org_b, _store_b = _setup(client, outbox, "tenb")
    run = _run_agent(client, token_a, org_a, "product_research", {})
    response = client.get(
        f"/api/v1/agents/runs/{run['id']}?organization_id={org_b['id']}", headers=auth_headers(token_b)
    )
    assert response.status_code == 404


def test_model_router_stub_and_estimate(client, outbox):
    router = ModelRouter()
    assert router.provider == "stub"
    text, tokens, provider = router.complete(
        task="listing_title", payload={"product_name": "Test Widget", "brand": "TestBrand"}
    )
    assert provider == "stub"
    assert tokens > 0
    assert "Test Widget" in text
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("a" * 40) == 10
