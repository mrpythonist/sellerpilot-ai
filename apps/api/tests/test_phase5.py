"""Automation and decision engine tests (Phase 5, v1.1, v1.1.1, v1.1.2).

Workflows run with the stub model provider only, never a live model
call, and on seeded stored data only. Every seeded price, stock
level, and order is test data, marked as such in the test names and
comments. No test claims a live LLM run, a real supplier contact, or
a real marketplace action: approved publishes are verified to be
recorded as not supported, and approved purchase orders are records
inside SellerPilot, not supplier orders.
"""

import uuid
from datetime import datetime, timedelta, timezone

from conftest import auth_headers, make_org, register_user
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.automation.rules import evaluate_condition
from app.models import (
    CompetitorTracking,
    InventoryLevel,
    Listing,
    Order,
    OrderItem,
    Product,
    ProductSupplierMapping,
    Supplier,
    SupplierPrice,
    SupplierProduct,
)


def _db():
    engine = create_engine("sqlite:///./test.db", connect_args={"check_same_thread": False})
    return sessionmaker(bind=engine, expire_on_commit=False)()


def _setup(client, outbox, suffix):
    _user, token, _refresh = register_user(client, outbox, email=f"phase5-{suffix}@example.com")
    org = make_org(client, token, f"Phase5 Org {suffix}")
    created = client.post(
        f"/api/v1/stores?organization_id={org['id']}",
        json={"provider": "shopify", "provider_store_id": f"phase5-{suffix}.myshopify.com", "name": "Phase5 Store"},
        headers=auth_headers(token),
    )
    assert created.status_code == 201, created.text
    return token, org, created.json()["data"]


def _seed_product(db, org_id, suffix, **overrides):
    fields = {
        "organization_id": uuid.UUID(org_id),
        "sku": f"SKU-{suffix}",
        "name": f"Test Widget {suffix}",
        "description": "A test widget with a long enough description to score well on listings.",
        "brand": "TestBrand",
        "gtin": "4006381333931",
        "category": "widgets",
    }
    fields.update(overrides)
    product = Product(**fields)
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


def _seed_listing(db, org_id, store_id, product_id, suffix, price_minor=10000, title="Test Widget", description=None):
    listing = Listing(
        organization_id=uuid.UUID(org_id),
        store_id=uuid.UUID(store_id),
        product_id=product_id,
        provider_listing_id=f"listing-{suffix}",
        title=title,
        description=description
        or (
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


def _seed_supplier(db, org_id, name):
    supplier = Supplier(organization_id=uuid.UUID(org_id), name=name, status="active")
    db.add(supplier)
    db.commit()
    db.refresh(supplier)
    return supplier


def _seed_supplier_product(db, org_id, supplier_id, sp_id, price_minor):
    row = SupplierProduct(
        organization_id=uuid.UUID(org_id),
        supplier_id=supplier_id,
        supplier_product_id=sp_id,
        name="Test Widget",
        price_minor=price_minor,
        currency_code="USD",
    )
    db.add(row)
    db.add(
        SupplierPrice(
            organization_id=uuid.UUID(org_id),
            supplier_id=supplier_id,
            supplier_product_id=sp_id,
            price_minor=price_minor,
            currency_code="USD",
        )
    )
    db.commit()
    db.refresh(row)
    return row


def _seed_mapping(db, org_id, product_id, supplier_id, sp_id):
    mapping = ProductSupplierMapping(
        organization_id=uuid.UUID(org_id),
        product_id=product_id,
        supplier_id=supplier_id,
        supplier_product_id=sp_id,
        match_type="manual",
        match_confidence=1.0,
    )
    db.add(mapping)
    db.commit()
    db.refresh(mapping)
    return mapping


def _seed_level(db, org_id, store_id, product_id, on_hand, available):
    level = InventoryLevel(
        organization_id=uuid.UUID(org_id),
        store_id=uuid.UUID(store_id),
        product_id=product_id,
        quantity_on_hand=on_hand,
        quantity_reserved=0,
        quantity_available=available,
        last_synced_at=datetime.now(timezone.utc),
    )
    db.add(level)
    db.commit()
    db.refresh(level)
    return level


def _seed_daily_orders(db, org_id, store_id, product_id, units_per_day, days=30):
    now = datetime.now(timezone.utc)
    for day in range(days):
        order = Order(
            organization_id=uuid.UUID(org_id),
            store_id=uuid.UUID(store_id),
            provider_order_id=f"order-{product_id}-{day}-{uuid.uuid4().hex[:6]}",
            status="paid",
            total_minor=10000,
            currency_code="USD",
            ordered_at=now - timedelta(days=day),
        )
        db.add(order)
        db.flush()
        db.add(OrderItem(order_id=order.id, product_id=product_id, quantity=units_per_day, price_minor=10000))
    db.commit()


def _grant_execute(client, token, org, agent_name):
    response = client.patch(
        f"/api/v1/agents/{agent_name}/config?organization_id={org['id']}",
        json={"permission_level": "execute"},
        headers=auth_headers(token),
    )
    assert response.status_code == 200, response.text


def _create_price_rule(client, token, org):
    response = client.post(
        f"/api/v1/automation/rules?organization_id={org['id']}",
        json={
            "name": "Supplier price increase",
            "trigger_type": "supplier_price_change",
            "enabled": True,
            "priority": 50,
            "condition_json": {"field": "price_change_pct", "op": ">=", "value": 5},
            "action_json": {"workflow": "supplier_price_increase"},
        },
        headers=auth_headers(token),
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _seed_price_scenario(client, outbox, suffix, new_price_minor, alt_price_minor):
    """Seeded stored data for a supplier price increase.

    Selling price 10000, old cost 4000, 2 units a day for 30 days,
    10 units available, one competitor listing at 9500, and an
    alternative supplier at alt_price_minor. All of it is test data.
    """
    token, org, store = _setup(client, outbox, suffix)
    db = _db()
    product = _seed_product(db, org["id"], suffix)
    listing = _seed_listing(db, org["id"], store["id"], product.id, suffix, price_minor=10000)
    supplier_a = _seed_supplier(db, org["id"], "Supplier A")
    supplier_b = _seed_supplier(db, org["id"], "Supplier B")
    _seed_supplier_product(db, org["id"], supplier_a.id, "sp-a-1", 4000)
    _seed_supplier_product(db, org["id"], supplier_b.id, "sp-b-1", alt_price_minor)
    _seed_mapping(db, org["id"], product.id, supplier_a.id, "sp-a-1")
    _seed_mapping(db, org["id"], product.id, supplier_b.id, "sp-b-1")
    _seed_level(db, org["id"], store["id"], product.id, 10, 10)
    _seed_daily_orders(db, org["id"], store["id"], product.id, 2)
    competitor_listing = _seed_listing(
        db, org["id"], store["id"], product.id, f"comp-{suffix}", price_minor=9500, title="Competitor Widget"
    )
    db.add(
        CompetitorTracking(
            organization_id=uuid.UUID(org["id"]),
            product_id=product.id,
            provider="shopify",
            provider_listing_id=competitor_listing.provider_listing_id,
            enabled=True,
        )
    )
    db.commit()
    db.close()
    return token, org, store, product, listing, supplier_a, supplier_b


def _ingest_price_event(client, token, org, product, supplier_a, store, new_price_minor):
    response = client.post(
        f"/api/v1/automation/events?organization_id={org['id']}",
        json={
            "event_type": "supplier_price_change",
            "source_type": "supplier_price_import",
            "source_id": str(supplier_a.id),
            "payload": {
                "supplier_id": str(supplier_a.id),
                "supplier_ids": [str(supplier_a.id)],
                "product_id": str(product.id),
                "store_id": str(store["id"]),
                "old_price_minor": 4000,
                "new_price_minor": new_price_minor,
                "price_change_pct": round((new_price_minor - 4000) / 4000 * 100),
            },
        },
        headers=auth_headers(token),
    )
    assert response.status_code == 201, response.text
    return response.json()


def _pending_workflow_approval(client, token, org, run_id):
    approvals = client.get(f"/api/v1/approvals?organization_id={org['id']}&status=pending", headers=auth_headers(token))
    assert approvals.status_code == 200, approvals.text
    matches = [
        row for row in approvals.json()["data"] if (row["action_payload"] or {}).get("workflow_run_id") == run_id
    ]
    assert len(matches) == 1, approvals.json()["data"]
    return matches[0]


# --- rule engine ---


def test_rule_condition_operators():
    context = {"price_change_pct": 25, "supplier": {"name": "Acme"}, "tags": ["a", "b"]}
    assert evaluate_condition({}, context) is True
    assert evaluate_condition({"field": "price_change_pct", "op": ">=", "value": 5}, context) is True
    assert evaluate_condition({"field": "price_change_pct", "op": "<", "value": 5}, context) is False
    assert evaluate_condition({"field": "supplier.name", "op": "==", "value": "Acme"}, context) is True
    assert evaluate_condition({"field": "missing", "op": "==", "value": 1}, context) is False
    assert evaluate_condition({"field": "tags", "op": "contains", "value": "a"}, context) is True
    assert (
        evaluate_condition(
            {
                "all": [
                    {"field": "price_change_pct", "op": ">=", "value": 5},
                    {"field": "price_change_pct", "op": "<", "value": 100},
                ]
            },
            context,
        )
        is True
    )
    assert (
        evaluate_condition(
            {
                "any": [
                    {"field": "price_change_pct", "op": ">", "value": 100},
                    {"field": "price_change_pct", "op": "==", "value": 25},
                ]
            },
            context,
        )
        is True
    )
    assert evaluate_condition({"not": {"field": "price_change_pct", "op": "==", "value": 1}}, context) is True
    assert evaluate_condition({"field": "price_change_pct", "op": "between", "value": 5}, context) is False
    assert evaluate_condition({"field": "price_change_pct", "op": ">=", "value": "five"}, context) is False


def test_rule_crud_and_unknown_workflow_rejected(client, outbox):
    token, org, _store = _setup(client, outbox, "rules")
    bad = client.post(
        f"/api/v1/automation/rules?organization_id={org['id']}",
        json={
            "name": "Bad rule",
            "trigger_type": "schedule",
            "action_json": {"workflow": "no_such_workflow"},
        },
        headers=auth_headers(token),
    )
    assert bad.status_code == 400
    rule = _create_price_rule(client, token, org)
    assert rule["trigger_type"] == "supplier_price_change"
    listed = client.get(f"/api/v1/automation/rules?organization_id={org['id']}", headers=auth_headers(token))
    assert len(listed.json()["data"]) == 1
    updated = client.patch(
        f"/api/v1/automation/rules/{rule['id']}?organization_id={org['id']}",
        json={"enabled": False},
        headers=auth_headers(token),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["data"]["enabled"] is False
    deleted = client.delete(
        f"/api/v1/automation/rules/{rule['id']}?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert deleted.status_code == 200
    listed = client.get(f"/api/v1/automation/rules?organization_id={org['id']}", headers=auth_headers(token))
    assert listed.json()["data"] == []


def test_config_defaults_and_update(client, outbox):
    token, org, _store = _setup(client, outbox, "config")
    config = client.get(f"/api/v1/automation/config?organization_id={org['id']}", headers=auth_headers(token))
    assert config.status_code == 200, config.text
    assert config.json()["data"]["enabled"] is True
    assert config.json()["data"]["auto_execute_limit_minor"] == 0
    updated = client.patch(
        f"/api/v1/automation/config?organization_id={org['id']}",
        json={"notify_on_decision": False},
        headers=auth_headers(token),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["data"]["notify_on_decision"] is False


# --- supplier price increase reference workflow ---


def test_supplier_price_increase_example_end_to_end(client, outbox):
    """The reference workflow, step by step, on seeded stored data.

    Supplier A raises the cost from 4000 to 5000 minor units. Selling
    price is 10000, so the new net is 5000 per unit, still positive,
    and the decision is to keep the supplier. The seven steps:
    1. Supplier Intelligence evaluates Supplier A.
    2. Profit Intelligence recalculates the margin.
    3. Competitor Intelligence checks the market price (9500).
    4. The decision engine evaluates the alternatives.
    5. The seller receives a recommendation (the decision row).
    6. No action is executed, because keeping the supplier needs none.
    7. The result is verified by re-reading the stored rows.
    """
    token, org, store, product, listing, supplier_a, supplier_b = _seed_price_scenario(
        client, outbox, "example", 5000, 4200
    )
    _create_price_rule(client, token, org)
    ingested = _ingest_price_event(client, token, org, product, supplier_a, store, 5000)
    assert ingested["created"] is True
    assert len(ingested["workflow_runs"]) == 1
    run_id = ingested["workflow_runs"][0]
    run = client.get(f"/api/v1/automation/workflows/{run_id}?organization_id={org['id']}", headers=auth_headers(token))
    assert run.status_code == 200, run.text
    data = run.json()["data"]
    assert data["status"] == "completed", data
    assert data["correlation_id"]
    step_names = [step["step_name"] for step in data["steps"]]
    assert step_names == ["detect_supplier_change", "recalculate_profit", "check_competitor_prices"]
    assert all(step["status"] == "completed" for step in data["steps"])
    # Steps 1 and 2 delegated to deterministic agents with the shared correlation id.
    delegated = {step["step_name"]: step for step in data["steps"]}
    assert delegated["detect_supplier_change"]["agent_name"] == "supplier_intelligence"
    assert delegated["recalculate_profit"]["agent_name"] == "profit_intelligence"
    assert delegated["check_competitor_prices"]["agent_name"] == "competitor_intelligence"
    # Step 4: the decision engine evaluated alternatives.
    decision_id = data["decision_id"]
    assert decision_id
    decision = client.get(f"/api/v1/decisions/{decision_id}?organization_id={org['id']}", headers=auth_headers(token))
    assert decision.status_code == 200, decision.text
    decision_data = decision.json()["data"]
    assert decision_data["trigger"] == "supplier_price_change"
    evidence = decision_data["evidence"]
    assert evidence["old_net_per_unit_minor"] == 6000
    assert evidence["new_net_per_unit_minor"] == 5000
    assert evidence["competitor_min_price_minor"] == 9500
    actions = [alt["action"] for alt in evidence["alternatives"]]
    assert "keep_supplier" in actions
    assert "switch_supplier" in actions
    assert "raise_price" in actions
    # Step 5: the recommendation is to keep the supplier.
    assert "Keep the current supplier" in decision_data["recommendation"]
    # The 30-day impact: (5000 - 6000) net change, 2 units a day, 30 days.
    assert decision_data["estimated_financial_impact_minor"] == -60000
    assert decision_data["financial_impact_calculable"] is True
    assert decision_data["confidence"] == 1.0
    # Step 6: nothing was executed, because keeping the supplier needs no action.
    assert decision_data["execution_status"] == "executed"
    # Step 7: verification re-reads the stored rows.
    verified = client.get(
        f"/api/v1/automation/workflows/{run_id}/verify?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["data"]["verified"] is True
    # The duplicate event is not processed twice.
    duplicate = _ingest_price_event(client, token, org, product, supplier_a, store, 5000)
    assert duplicate["created"] is False
    assert duplicate["workflow_runs"] == []


def test_supplier_price_increase_switch_approved_and_verified(client, outbox):
    """Cost jumps to 11000, above the 10000 selling price.

    Keeping the supplier loses 1000 per unit. The alternative supplier
    at 3800 leaves a net of 6200, better than raising the price to
    restore the old margin, so the decision recommends switching.
    Approving executes the switch in our own stored mappings, and
    verification re-reads them.
    """
    token, org, store, product, listing, supplier_a, supplier_b = _seed_price_scenario(
        client, outbox, "switch", 11000, 3800
    )
    _grant_execute(client, token, org, "supplier_intelligence")
    _create_price_rule(client, token, org)
    ingested = _ingest_price_event(client, token, org, product, supplier_a, store, 11000)
    run_id = ingested["workflow_runs"][0]
    run = client.get(f"/api/v1/automation/workflows/{run_id}?organization_id={org['id']}", headers=auth_headers(token))
    data = run.json()["data"]
    assert data["status"] == "waiting_approval", data
    assert data["output_json"]["chosen_action"] == "switch_supplier"
    approval = _pending_workflow_approval(client, token, org, run_id)
    assert approval["action_type"] == "supplier_switch"
    approved = client.post(
        f"/api/v1/automation/approvals/{approval['id']}/approve?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["workflow_run"]["status"] == "completed"
    execution = approved.json()["execution"]
    assert execution["executed"] is True
    assert execution["verified"] is True
    decision = client.get(
        f"/api/v1/decisions/{data['decision_id']}?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert decision.json()["data"]["execution_status"] == "executed"
    db = _db()
    mappings = (
        db.query(ProductSupplierMapping).filter_by(organization_id=uuid.UUID(org["id"]), product_id=product.id).all()
    )
    supplier_ids = {mapping.supplier_id for mapping in mappings}
    assert supplier_b.id in supplier_ids
    assert supplier_a.id not in supplier_ids
    db.close()
    verified = client.get(
        f"/api/v1/automation/workflows/{run_id}/verify?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert verified.json()["data"]["verified"] is True


def test_supplier_price_increase_raise_price_not_supported(client, outbox):
    """Cost jumps to 11000 and the alternative supplier is 4500.

    Raising the price to 10600 restores the old net of 6000, which
    beats switching at a net of 5500, so the decision recommends a
    price change. No adapter supports price updates, so the approved
    execution is recorded as not supported and the listing is left
    unchanged.
    """
    token, org, store, product, listing, supplier_a, supplier_b = _seed_price_scenario(
        client, outbox, "raise", 11000, 4500
    )
    _grant_execute(client, token, org, "listing_optimization")
    _create_price_rule(client, token, org)
    ingested = _ingest_price_event(client, token, org, product, supplier_a, store, 11000)
    run_id = ingested["workflow_runs"][0]
    run = client.get(f"/api/v1/automation/workflows/{run_id}?organization_id={org['id']}", headers=auth_headers(token))
    data = run.json()["data"]
    assert data["status"] == "waiting_approval", data
    assert data["output_json"]["chosen_action"] == "raise_price"
    approval = _pending_workflow_approval(client, token, org, run_id)
    assert approval["action_type"] == "price_change"
    approved = client.post(
        f"/api/v1/automation/approvals/{approval['id']}/approve?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert approved.status_code == 200, approved.text
    execution = approved.json()["execution"]
    assert execution["status"] == "not_supported"
    decision = client.get(
        f"/api/v1/decisions/{data['decision_id']}?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert decision.json()["data"]["execution_status"] == "unverified"
    db = _db()
    refreshed = db.get(Listing, listing.id)
    assert refreshed.price_minor == 10000
    assert refreshed.title == "Test Widget"
    db.close()


def test_workflow_approval_reject_stops_action(client, outbox):
    token, org, store, product, listing, supplier_a, supplier_b = _seed_price_scenario(
        client, outbox, "reject", 11000, 3800
    )
    _create_price_rule(client, token, org)
    ingested = _ingest_price_event(client, token, org, product, supplier_a, store, 11000)
    run_id = ingested["workflow_runs"][0]
    approval = _pending_workflow_approval(client, token, org, run_id)
    rejected = client.post(
        f"/api/v1/automation/approvals/{approval['id']}/reject?organization_id={org['id']}",
        json={"reason": "Stay with Supplier A for now."},
        headers=auth_headers(token),
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["workflow_run"]["status"] == "rejected"
    run = client.get(f"/api/v1/automation/workflows/{run_id}?organization_id={org['id']}", headers=auth_headers(token))
    decision_id = run.json()["data"]["decision_id"]
    decision = client.get(f"/api/v1/decisions/{decision_id}?organization_id={org['id']}", headers=auth_headers(token))
    assert decision.json()["data"]["execution_status"] == "rejected"
    db = _db()
    mappings = (
        db.query(ProductSupplierMapping).filter_by(organization_id=uuid.UUID(org["id"]), product_id=product.id).all()
    )
    assert {mapping.supplier_id for mapping in mappings} == {supplier_a.id, supplier_b.id}
    db.close()


def test_unknown_workflow_rejected(client, outbox):
    token, org, _store = _setup(client, outbox, "unknown")
    response = client.post(
        f"/api/v1/automation/workflows/run?organization_id={org['id']}",
        json={"workflow_name": "no_such_workflow", "inputs": {}},
        headers=auth_headers(token),
    )
    assert response.status_code == 400


# --- inventory operations ---


def _seed_inventory_scenario(client, outbox, suffix):
    """2 units a day for 30 days, 2 units available, supplier at 4000,
    selling price 10000. Recommended quantity is 26: target 28 for
    14 days of cover minus 2 available. All seeded test data."""
    token, org, store = _setup(client, outbox, suffix)
    db = _db()
    product = _seed_product(db, org["id"], suffix)
    _seed_listing(db, org["id"], store["id"], product.id, suffix, price_minor=10000)
    supplier = _seed_supplier(db, org["id"], "Supplier A")
    _seed_supplier_product(db, org["id"], supplier.id, "sp-a-1", 4000)
    _seed_mapping(db, org["id"], product.id, supplier.id, "sp-a-1")
    _seed_level(db, org["id"], store["id"], product.id, 2, 2)
    _seed_daily_orders(db, org["id"], store["id"], product.id, 2)
    db.close()
    return token, org, store, product, supplier


def test_inventory_reorder_workflow_orders_and_receives(client, outbox):
    token, org, store, product, supplier = _seed_inventory_scenario(client, outbox, "reorder")
    _grant_execute(client, token, org, "inventory_intelligence")
    started = client.post(
        f"/api/v1/automation/workflows/run?organization_id={org['id']}",
        json={
            "workflow_name": "inventory_reorder",
            "inputs": {"product_id": str(product.id), "store_id": store["id"]},
        },
        headers=auth_headers(token),
    )
    assert started.status_code == 201, started.text
    data = started.json()["data"]
    assert data["status"] == "waiting_approval", data
    assert [step["step_name"] for step in data["steps"]] == [
        "check_stock_threshold",
        "forecast_and_compare",
        "prepare_purchase_order",
    ]
    po_id = data["output_json"]["purchase_order_id"]
    po = client.get(
        f"/api/v1/automation/purchase-orders/{po_id}?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert po.status_code == 200, po.text
    po_data = po.json()["data"]
    assert po_data["status"] == "pending_approval"
    assert po_data["total_minor"] == 26 * 4000
    assert po_data["items"][0]["quantity"] == 26
    assert po_data["items"][0]["unit_cost_minor"] == 4000
    approval = _pending_workflow_approval(client, token, org, data["id"])
    assert approval["action_type"] == "purchase"
    approved = client.post(
        f"/api/v1/automation/approvals/{approval['id']}/approve?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["workflow_run"]["status"] == "completed"
    po = client.get(
        f"/api/v1/automation/purchase-orders/{po_id}?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert po.json()["data"]["status"] == "ordered"
    received = client.post(
        f"/api/v1/automation/purchase-orders/{po_id}/receive?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert received.status_code == 200, received.text
    assert received.json()["data"]["status"] == "received"
    db = _db()
    level = db.query(InventoryLevel).filter_by(organization_id=uuid.UUID(org["id"]), product_id=product.id).first()
    assert level.quantity_available == 28
    db.close()


def test_purchase_order_spending_limit_blocks_execution(client, outbox):
    token, org, store, product, supplier = _seed_inventory_scenario(client, outbox, "limit")
    _grant_execute(client, token, org, "inventory_intelligence")
    created = client.post(
        f"/api/v1/automation/purchase-orders?organization_id={org['id']}",
        json={"product_id": str(product.id), "store_id": store["id"]},
        headers=auth_headers(token),
    )
    assert created.status_code == 201, created.text
    po_id = created.json()["data"]["id"]
    assert created.json()["data"]["total_minor"] == 26 * 4000
    submitted = client.post(
        f"/api/v1/automation/purchase-orders/{po_id}/submit?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["data"]["status"] == "pending_approval"
    limited = client.patch(
        f"/api/v1/permissions?organization_id={org['id']}",
        json={
            "agent_id": "inventory_intelligence",
            "action_type": "purchase",
            "permission_level": "execute",
            "requires_approval": True,
            "spending_limit_minor": 1000,
        },
        headers=auth_headers(token),
    )
    assert limited.status_code == 200, limited.text
    approval_id = submitted.json()["data"]["approval_id"]
    approved = client.post(
        f"/api/v1/automation/approvals/{approval_id}/approve?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["execution"]["executed"] is False
    po = client.get(
        f"/api/v1/automation/purchase-orders/{po_id}?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert po.json()["data"]["status"] == "pending_approval"
    decision = client.get(
        f"/api/v1/decisions/{submitted.json()['data']['decision_id']}?organization_id={org['id']}",
        headers=auth_headers(token),
    )
    assert decision.json()["data"]["execution_status"] == "failed"


def test_purchase_order_cancel_rules(client, outbox):
    token, org, store, product, supplier = _seed_inventory_scenario(client, outbox, "cancel")
    created = client.post(
        f"/api/v1/automation/purchase-orders?organization_id={org['id']}",
        json={"product_id": str(product.id), "store_id": store["id"]},
        headers=auth_headers(token),
    )
    po_id = created.json()["data"]["id"]
    cancelled = client.post(
        f"/api/v1/automation/purchase-orders/{po_id}/cancel?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["data"]["status"] == "cancelled"
    again = client.post(
        f"/api/v1/automation/purchase-orders/{po_id}/cancel?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert again.status_code == 200
    receive = client.post(
        f"/api/v1/automation/purchase-orders/{po_id}/receive?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert receive.status_code == 409


def test_emergency_stop_blocks_purchase_execution(client, outbox):
    token, org, store, product, supplier = _seed_inventory_scenario(client, outbox, "estop")
    _grant_execute(client, token, org, "inventory_intelligence")
    created = client.post(
        f"/api/v1/automation/purchase-orders?organization_id={org['id']}",
        json={"product_id": str(product.id), "store_id": store["id"]},
        headers=auth_headers(token),
    )
    po_id = created.json()["data"]["id"]
    submitted = client.post(
        f"/api/v1/automation/purchase-orders/{po_id}/submit?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    stopped = client.post(
        f"/api/v1/permissions/emergency-stop?organization_id={org['id']}",
        json={"reason": "Test emergency stop."},
        headers=auth_headers(token),
    )
    assert stopped.status_code == 201, stopped.text
    approval_id = submitted.json()["data"]["approval_id"]
    approved = client.post(
        f"/api/v1/automation/approvals/{approval_id}/approve?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["execution"]["executed"] is False
    po = client.get(
        f"/api/v1/automation/purchase-orders/{po_id}?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert po.json()["data"]["status"] == "pending_approval"


# --- listing operations ---


def test_listing_optimization_workflow_drafts_and_publish_not_supported(client, outbox):
    token, org, store = _setup(client, outbox, "listopt")
    _grant_execute(client, token, org, "listing_optimization")
    db = _db()
    # No GTIN, category, or brand: the score is 45 (short title 10,
    # short description 10, price 15, quantity 10), below the 70
    # threshold, so a draft is prepared.
    product = _seed_product(db, org["id"], "listopt", gtin=None, category=None, brand=None)
    listing = _seed_listing(
        db, org["id"], store["id"], product.id, "listopt", price_minor=10000, title="Short", description="Short."
    )
    db.close()
    started = client.post(
        f"/api/v1/automation/workflows/run?organization_id={org['id']}",
        json={"workflow_name": "listing_optimization", "inputs": {"listing_ids": [str(listing.id)]}},
        headers=auth_headers(token),
    )
    assert started.status_code == 201, started.text
    data = started.json()["data"]
    assert data["status"] == "waiting_approval", data
    draft_ids = data["output_json"]["draft_ids"]
    assert len(draft_ids) == 1
    approval = _pending_workflow_approval(client, token, org, data["id"])
    assert approval["action_type"] == "listing_publish"
    approved = client.post(
        f"/api/v1/automation/approvals/{approval['id']}/approve?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert approved.status_code == 200, approved.text
    execution = approved.json()["execution"]
    assert execution["drafts"][0]["result"] == "not_supported"
    assert execution["drafts"][0]["verified"] is False
    drafts = client.get(f"/api/v1/drafts?organization_id={org['id']}", headers=auth_headers(token))
    assert drafts.json()["data"][0]["status"] == "publish_failed"
    assert "not supported" in drafts.json()["data"][0]["publish_result"]
    decision = client.get(
        f"/api/v1/decisions/{data['decision_id']}?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert decision.json()["data"]["execution_status"] == "unverified"
    db = _db()
    refreshed = db.get(Listing, listing.id)
    assert refreshed.title == "Short"
    db.close()
    # Rollback: a new draft restoring the listing's current values.
    draft_id = drafts.json()["data"][0]["id"]
    rollback = client.post(
        f"/api/v1/automation/listings/drafts/{draft_id}/rollback?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert rollback.status_code == 200, rollback.text
    assert rollback.json()["data"]["title"] == "Short"
    assert rollback.json()["data"]["status"] == "draft"


def test_listing_optimization_no_changes_needed(client, outbox):
    token, org, store = _setup(client, outbox, "listok")
    db = _db()
    product = _seed_product(db, org["id"], "listok")
    _seed_listing(db, org["id"], store["id"], product.id, "listok", price_minor=10000)
    db.close()
    started = client.post(
        f"/api/v1/automation/workflows/run?organization_id={org['id']}",
        json={"workflow_name": "listing_optimization", "inputs": {}},
        headers=auth_headers(token),
    )
    assert started.status_code == 201, started.text
    data = started.json()["data"]
    assert data["status"] == "completed", data
    assert data["output_json"]["draft_ids"] == []
    decision = client.get(
        f"/api/v1/decisions/{data['decision_id']}?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert decision.json()["data"]["execution_status"] == "executed"


def test_workflow_cancel_rejects_pending_approval(client, outbox):
    token, org, store, product, supplier = _seed_inventory_scenario(client, outbox, "wfcancel")
    started = client.post(
        f"/api/v1/automation/workflows/run?organization_id={org['id']}",
        json={
            "workflow_name": "inventory_reorder",
            "inputs": {"product_id": str(product.id), "store_id": store["id"]},
        },
        headers=auth_headers(token),
    )
    data = started.json()["data"]
    assert data["status"] == "waiting_approval", data
    cancelled = client.post(
        f"/api/v1/automation/workflows/{data['id']}/cancel?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["data"]["status"] == "cancelled"
    approvals = client.get(f"/api/v1/approvals?organization_id={org['id']}&status=pending", headers=auth_headers(token))
    assert approvals.json()["data"] == []
