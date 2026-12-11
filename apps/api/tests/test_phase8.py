"""Advanced intelligence and dropshipping tests (Phase 8, v1.4, v1.4.1).

Forecasts are transparent statistics only: moving averages, least
squares trends, and seasonal naive values computed from seeded
stored orders. Every seeded price, stock level, order, and review
is test data. No test claims a live model call, a live supplier
signal, or a real marketplace action: approved supplier switches
change the stored mapping only, and no adapter contacts a supplier.
"""

import uuid
from datetime import datetime, timedelta, timezone

from conftest import auth_headers, make_org, register_user
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import (
    CompetitorSnapshot,
    CompetitorTracking,
    InventoryLevel,
    InventoryMovement,
    Listing,
    Order,
    OrderItem,
    Product,
    ProductReview,
    ProductSupplierMapping,
    Supplier,
    SupplierAlert,
    SupplierAvailability,
    SupplierPrice,
    SupplierProduct,
)


def _db():
    engine = create_engine("sqlite:///./test.db", connect_args={"check_same_thread": False})
    return sessionmaker(bind=engine, expire_on_commit=False)()


def _setup(client, outbox, suffix):
    _user, token, _refresh = register_user(client, outbox, email=f"phase8-{suffix}@example.com")
    org = make_org(client, token, f"Phase8 Org {suffix}")
    created = client.post(
        f"/api/v1/stores?organization_id={org['id']}",
        json={"provider": "shopify", "provider_store_id": f"phase8-{suffix}.myshopify.com", "name": "Phase8 Store"},
        headers=auth_headers(token),
    )
    assert created.status_code == 201, created.text
    return token, org, created.json()["data"]


def _url(org, path):
    # Callers pass extra query params after "&" in the path; they
    # belong after the organization_id query parameter, not before it.
    if "&" in path:
        endpoint, extra = path.split("&", 1)
        return f"/api/v1/{endpoint}?organization_id={org['id']}&{extra}"
    return f"/api/v1/{path}?organization_id={org['id']}"


def _get(client, token, org, path, expect=200):
    response = client.get(_url(org, path), headers=auth_headers(token))
    assert response.status_code == expect, response.text
    body = response.json()
    return body if expect >= 400 else body["data"]


def _post(client, token, org, path, json, expect=200):
    response = client.post(_url(org, path), json=json, headers=auth_headers(token))
    assert response.status_code == expect, response.text
    body = response.json()
    return body if expect >= 400 else body["data"]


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


def _seed_listing(db, org_id, store_id, product_id, suffix, price_minor=10000):
    listing = Listing(
        organization_id=uuid.UUID(org_id),
        store_id=uuid.UUID(store_id),
        product_id=product_id,
        provider_listing_id=f"listing-{suffix}",
        title="Test Widget",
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


def _seed_daily_orders(db, org_id, store_id, product_id, units_per_day, days=30, start_days_ago=0):
    """One order per day, `units_per_day` units each, for `days` days.

    `units_per_day` may be an int or a function of the day index
    (0 is the most recent day). `start_days_ago` shifts the window
    back, so the most recent seeded day is that many days ago.
    """
    now = datetime.now(timezone.utc)
    for day in range(days):
        units = units_per_day(day) if callable(units_per_day) else units_per_day
        order = Order(
            organization_id=uuid.UUID(org_id),
            store_id=uuid.UUID(store_id),
            provider_order_id=f"order-{product_id}-{day}-{uuid.uuid4().hex[:6]}",
            status="paid",
            total_minor=10000 * units,
            currency_code="USD",
            ordered_at=now - timedelta(days=start_days_ago + day),
        )
        db.add(order)
        db.flush()
        db.add(OrderItem(order_id=order.id, product_id=product_id, quantity=units, price_minor=10000))
    db.commit()


def _seed_supplier(db, org_id, name):
    supplier = Supplier(organization_id=uuid.UUID(org_id), name=name, status="active")
    db.add(supplier)
    db.commit()
    db.refresh(supplier)
    return supplier


def _seed_supplier_product(db, org_id, supplier_id, sp_id, price_minor, stock=None, shipping=None, gtin=None):
    row = SupplierProduct(
        organization_id=uuid.UUID(org_id),
        supplier_id=supplier_id,
        supplier_product_id=sp_id,
        name="Test Widget",
        gtin=gtin,
        price_minor=price_minor,
        currency_code="USD",
        stock_quantity=stock,
        shipping_estimate_days=shipping,
        last_checked_at=datetime.now(timezone.utc),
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
        organization_id=org_id if isinstance(org_id, uuid.UUID) else uuid.UUID(org_id),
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


# ---------------------------------------------------------------------------
# v1.4 forecasting: transparent statistics, exact values
# ---------------------------------------------------------------------------


def test_demand_forecast_moving_average_exact(client, outbox):
    token, org, store = _setup(client, outbox, "fc1")
    db = _db()
    product = _seed_product(db, org["id"], "fc1")
    _seed_daily_orders(db, org["id"], store["id"], product.id, 2, days=14)
    db.close()
    data = _get(client, token, org, f"advanced/forecasts/demand&product_id={product.id}")
    assert data["available"] is True, data
    assert data["method"] == "moving_average"
    assert data["forecast_value"] == 14.0
    assert data["lower_bound"] == 14.0
    assert data["upper_bound"] == 14.0
    assert data["confidence"] == 1.0
    assert data["inputs"]["window_mean_per_day"] == 2.0
    assert data["status"] == "available"


def test_demand_forecast_linear_trend_exact(client, outbox):
    token, org, store = _setup(client, outbox, "fc2")
    db = _db()
    product = _seed_product(db, org["id"], "fc2")
    # A flat 30-day series, so the fitted slope is 0 and the fitted
    # daily value is 2 units: 7 days forecast to 14 units.
    _seed_daily_orders(db, org["id"], store["id"], product.id, 2, days=30)
    db.close()
    data = _get(client, token, org, f"advanced/forecasts/demand&product_id={product.id}&method=linear_trend")
    assert data["available"] is True, data
    assert data["forecast_value"] == 14.0
    assert data["inputs"]["slope_per_day"] == 0.0
    assert data["inputs"]["intercept"] == 2.0


def test_demand_forecast_seasonal_naive_exact(client, outbox):
    token, org, store = _setup(client, outbox, "fc3")
    db = _db()
    product = _seed_product(db, org["id"], "fc3")
    # A flat 30-day series, so every weekday mean is 2 units.
    _seed_daily_orders(db, org["id"], store["id"], product.id, 2, days=30)
    db.close()
    data = _get(client, token, org, f"advanced/forecasts/demand&product_id={product.id}&method=seasonal_naive")
    assert data["available"] is True, data
    assert data["forecast_value"] == 14.0
    assert data["inputs"]["weekday_means"]["0"] == 2.0


def test_demand_forecast_insufficient_history_is_unavailable(client, outbox):
    token, org, store = _setup(client, outbox, "fc4")
    db = _db()
    product = _seed_product(db, org["id"], "fc4")
    _seed_daily_orders(db, org["id"], store["id"], product.id, 2, days=3)
    db.close()
    data = _get(client, token, org, f"advanced/forecasts/demand&product_id={product.id}")
    assert data["available"] is False
    assert data["forecast_value"] is None
    assert "14" in data["reason"]
    assert data["status"] == "unavailable"


def test_demand_forecast_unknown_method_rejected(client, outbox):
    token, org, store = _setup(client, outbox, "fc5")
    db = _db()
    product = _seed_product(db, org["id"], "fc5")
    db.close()
    _get(client, token, org, f"advanced/forecasts/demand&product_id={product.id}&method=ai_magic", expect=400)


def test_inventory_forecast_from_velocity_and_stock(client, outbox):
    token, org, store = _setup(client, outbox, "fc6")
    db = _db()
    product = _seed_product(db, org["id"], "fc6")
    _seed_daily_orders(db, org["id"], store["id"], product.id, 2, days=30)
    _seed_level(db, org["id"], store["id"], product.id, 10, 10)
    db.close()
    data = _get(client, token, org, f"advanced/forecasts/inventory&product_id={product.id}")
    assert data["available"] is True, data
    assert data["forecast_value"] == 5.0
    assert data["inputs"]["velocity_per_day"] == 2.0
    assert data["inputs"]["available"] == 10
    assert data["inputs"]["days_of_inventory"] == 5.0
    assert data["inputs"]["stockout_date"] is not None
    assert data["inputs"]["reorder_by_date"] is not None


def test_inventory_forecast_no_velocity_is_unavailable(client, outbox):
    token, org, store = _setup(client, outbox, "fc7")
    db = _db()
    product = _seed_product(db, org["id"], "fc7")
    _seed_level(db, org["id"], store["id"], product.id, 10, 10)
    db.close()
    data = _get(client, token, org, f"advanced/forecasts/inventory&product_id={product.id}")
    assert data["available"] is False
    assert "Velocity is unavailable" in data["reason"]


def test_trend_detection_rising_and_stable(client, outbox):
    token, org, store = _setup(client, outbox, "tr1")
    db = _db()
    rising = _seed_product(db, org["id"], "tr1-rising")
    flat = _seed_product(db, org["id"], "tr1-flat")
    # Rising: 1 unit a day for the older days, 3 a day for the recent 7.
    _seed_daily_orders(db, org["id"], store["id"], rising.id, lambda day: 3 if day < 7 else 1, days=30)
    _seed_daily_orders(db, org["id"], store["id"], flat.id, 2, days=30)
    db.close()
    rising_data = _get(client, token, org, f"advanced/trends&product_id={rising.id}")
    assert rising_data["available"] is True
    assert rising_data["trend"] == "rising"
    assert rising_data["change_percent"] == 200.0
    assert rising_data["slope_per_day"] > 0
    flat_data = _get(client, token, org, f"advanced/trends&product_id={flat.id}")
    assert flat_data["trend"] == "stable"
    assert flat_data["change_percent"] == 0.0


def test_opportunity_scan_raises_spike_and_opportunity(client, outbox):
    token, org, store = _setup(client, outbox, "op1")
    db = _db()
    product = _seed_product(db, org["id"], "op1")
    _seed_daily_orders(db, org["id"], store["id"], product.id, lambda day: 3 if day < 7 else 1, days=30)
    db.close()
    result = _post(client, token, org, "advanced/alerts/scan", {})
    kinds = {row["kind"] for row in result["raised"]}
    assert "demand_spike" in kinds, result
    assert "opportunity" in kinds, result
    alerts = _get(client, token, org, "advanced/alerts&status=open")
    assert any(a["kind"] == "opportunity" for a in alerts)
    # A second scan reuses the open alerts instead of duplicating them.
    again = _post(client, token, org, "advanced/alerts/scan", {})
    assert again["raised"] == []


def test_sentiment_lexicon_scores_stored_reviews(client, outbox):
    token, org, store = _setup(client, outbox, "se1")
    db = _db()
    product = _seed_product(db, org["id"], "se1")
    now = datetime.now(timezone.utc)
    db.add(
        ProductReview(
            organization_id=uuid.UUID(org["id"]),
            product_id=product.id,
            source="csv",
            rating=5,
            title="Great product",
            body="Excellent quality, fast delivery, I love it.",
            reviewed_at=now,
        )
    )
    db.add(
        ProductReview(
            organization_id=uuid.UUID(org["id"]),
            product_id=product.id,
            source="csv",
            rating=1,
            title="Terrible",
            body="Broken and late, very disappointed.",
            reviewed_at=now,
        )
    )
    db.commit()
    db.close()
    data = _get(client, token, org, f"advanced/sentiment&product_id={product.id}")
    assert data["available"] is True, data
    assert data["method"] == "lexicon"
    # Positive words: great, excellent, quality, fast, love (5).
    # Negative words: terrible, broken, late, disappointed (4).
    assert data["score"] == round((5 - 4) / 9, 2)
    assert data["label"] == "neutral"
    assert data["counts"]["scored"] == 2


def test_sentiment_with_no_text_is_unavailable(client, outbox):
    token, org, store = _setup(client, outbox, "se2")
    data = _get(client, token, org, "advanced/sentiment")
    assert data["available"] is False
    assert data["label"] is None


def test_return_pattern_flagged_above_threshold(client, outbox):
    token, org, store = _setup(client, outbox, "rt1")
    db = _db()
    product = _seed_product(db, org["id"], "rt1")
    _seed_daily_orders(db, org["id"], store["id"], product.id, 2, days=10)
    now = datetime.now(timezone.utc)
    db.add(
        InventoryMovement(
            organization_id=uuid.UUID(org["id"]),
            store_id=uuid.UUID(store["id"]),
            product_id=product.id,
            quantity_change=5,
            reason="return",
            created_at=now,
        )
    )
    db.commit()
    db.close()
    data = _get(client, token, org, "advanced/returns")
    assert data["available"] is True, data
    flagged = [row for row in data["products"] if row["flagged"]]
    assert len(flagged) == 1
    assert flagged[0]["units_sold"] == 20
    assert flagged[0]["units_returned"] == 5
    assert flagged[0]["return_rate"] == 0.25


def test_supplier_risk_high_from_recorded_history(client, outbox):
    token, org, store = _setup(client, outbox, "rk1")
    db = _db()
    supplier = _seed_supplier(db, org["id"], "Risky Supplier")
    now = datetime.now(timezone.utc)
    # 6 availability records, only 1 in stock, so reliability is low.
    for i in range(6):
        db.add(
            SupplierAvailability(
                organization_id=uuid.UUID(org["id"]),
                supplier_id=supplier.id,
                supplier_product_id="sp-risk-1",
                in_stock=(i == 0),
                recorded_at=now - timedelta(days=i),
            )
        )
    # 6 price records with 5 increases.
    for i, price in enumerate([100, 110, 120, 130, 140, 150]):
        db.add(
            SupplierPrice(
                organization_id=uuid.UUID(org["id"]),
                supplier_id=supplier.id,
                supplier_product_id="sp-risk-1",
                price_minor=price,
                recorded_at=now - timedelta(days=5 - i),
            )
        )
    for i in range(2):
        db.add(
            SupplierAlert(
                organization_id=uuid.UUID(org["id"]),
                supplier_id=supplier.id,
                supplier_product_id="sp-risk-1",
                alert_type="stock_out",
                detail="Stock out recorded for testing.",
                created_at=now - timedelta(days=i),
            )
        )
    db.commit()
    db.close()
    data = _get(client, token, org, f"advanced/supplier-risk&supplier_id={supplier.id}")
    assert data["available"] is True, data
    assert data["risk_level"] == "high"
    assert data["risk_score"] == 75
    assert data["inputs"]["price_increases"] == 5
    assert data["inputs"]["stock_outs"] == 2
    assert any("Reliability score" in reason for reason in data["reasons"])


def test_supplier_risk_insufficient_data_is_unknown(client, outbox):
    token, org, store = _setup(client, outbox, "rk2")
    db = _db()
    supplier = _seed_supplier(db, org["id"], "New Supplier")
    db.close()
    data = _get(client, token, org, f"advanced/supplier-risk&supplier_id={supplier.id}")
    assert data["available"] is False
    assert data["risk_level"] is None
    assert "insufficient_data" in data["reason"] or "records" in data["reason"]


def test_competitor_position_below_our_price(client, outbox):
    token, org, store = _setup(client, outbox, "cp1")
    db = _db()
    product = _seed_product(db, org["id"], "cp1")
    _seed_listing(db, org["id"], store["id"], product.id, "cp1", price_minor=10000)
    now = datetime.now(timezone.utc)
    tracking = CompetitorTracking(
        organization_id=uuid.UUID(org["id"]),
        product_id=product.id,
        provider="shopify",
        provider_listing_id="comp-1",
        enabled=True,
    )
    db.add(tracking)
    db.flush()
    db.add(
        CompetitorSnapshot(
            organization_id=uuid.UUID(org["id"]),
            tracking_id=tracking.id,
            price_minor=10000,
            quantity=5,
            status="active",
            captured_at=now - timedelta(days=2),
        )
    )
    db.add(
        CompetitorSnapshot(
            organization_id=uuid.UUID(org["id"]),
            tracking_id=tracking.id,
            price_minor=9500,
            quantity=5,
            status="active",
            captured_at=now,
        )
    )
    db.commit()
    db.close()
    data = _get(client, token, org, f"advanced/competitor&tracking_id={tracking.id}")
    assert data["available"] is True, data
    assert data["latest_price_minor"] == 9500
    assert data["price_change_percent"] == -5.0
    assert data["our_price_minor"] == 10000
    assert data["position"] == "competitor_below"


def test_cross_marketplace_aggregates_stored_orders(client, outbox):
    token, org, store = _setup(client, outbox, "cm1")
    db = _db()
    product = _seed_product(db, org["id"], "cm1")
    _seed_daily_orders(db, org["id"], store["id"], product.id, 2, days=5)
    _seed_listing(db, org["id"], store["id"], product.id, "cm1", price_minor=10000)
    db.close()
    data = _get(client, token, org, "advanced/cross-marketplace&days=30")
    assert data["available"] is True, data
    assert len(data["stores"]) == 1
    assert data["stores"][0]["orders"] == 5
    assert data["stores"][0]["revenue_minor"] == 100000
    assert len(data["products"]) == 1
    assert data["products"][0]["units_sold"] == 10
    assert data["products"][0]["revenue_minor"] == 100000


def test_agent_performance_from_stored_runs(client, outbox):
    from app.models import AgentRun

    token, org, store = _setup(client, outbox, "pf1")
    db = _db()
    now = datetime.now(timezone.utc)
    for i in range(2):
        db.add(
            AgentRun(
                organization_id=uuid.UUID(org["id"]),
                agent_id="product_research",
                trigger="manual",
                status="completed",
                tokens_used=300,
                started_at=now - timedelta(seconds=10),
                finished_at=now,
            )
        )
    db.add(
        AgentRun(
            organization_id=uuid.UUID(org["id"]),
            agent_id="product_research",
            trigger="manual",
            status="failed",
            tokens_used=300,
            error_code="stub_error",
            error_message="Stub failure for testing.",
            started_at=now - timedelta(seconds=10),
            finished_at=now,
        )
    )
    db.commit()
    db.close()
    data = _get(client, token, org, "advanced/performance")
    assert data["available"] is True, data
    assert data["tokens_source"] == "stub"
    agent = data["agents"][0]
    assert agent["agent"] == "product_research"
    assert agent["runs"] == 3
    assert agent["success_rate"] == round(2 / 3, 4)
    assert agent["tokens_used"] == 900
    assert agent["average_duration_seconds"] == 10.0
    assert data["totals"]["runs"] == 3


def test_workflow_optimization_flags_failing_workflow(client, outbox):
    from app.models import AutomationRule, WorkflowRun

    token, org, store = _setup(client, outbox, "wo1")
    db = _db()
    now = datetime.now(timezone.utc)
    for i in range(4):
        db.add(
            WorkflowRun(
                organization_id=uuid.UUID(org["id"]),
                workflow_name="inventory_reorder",
                trigger="schedule",
                status="failed" if i < 3 else "completed",
                correlation_id=f"corr-{i}",
                started_at=now - timedelta(hours=i),
                finished_at=now - timedelta(hours=i),
            )
        )
    db.add(
        AutomationRule(
            organization_id=uuid.UUID(org["id"]),
            name="Never fires",
            trigger_type="schedule",
            enabled=True,
            priority=50,
            condition_json={},
            action_json={"workflow": "supplier_price_increase"},
        )
    )
    db.commit()
    db.close()
    data = _get(client, token, org, "advanced/workflow-optimization")
    assert data["available"] is True, data
    assert data["workflows"][0]["failure_rate"] == 0.75
    areas = {row["area"] for row in data["suggestions"]}
    assert "workflow" in areas
    assert "rule" in areas
    listed = _get(client, token, org, "advanced/optimization-suggestions&status=open")
    assert len(listed) >= 2


def test_plan_validation_rejects_cycle_and_unknown_workflow(client, outbox):
    token, org, store = _setup(client, outbox, "pl1")
    _post(
        client,
        token,
        org,
        "advanced/plans",
        {
            "name": "Cycle",
            "steps": [
                {"name": "a", "workflow": "inventory_reorder", "depends_on": ["b"]},
                {"name": "b", "workflow": "listing_optimization", "depends_on": ["a"]},
            ],
        },
        expect=400,
    )
    _post(
        client,
        token,
        org,
        "advanced/plans",
        {"name": "Unknown", "steps": [{"name": "a", "workflow": "teleport"}]},
        expect=400,
    )


def test_plan_execute_runs_steps_in_dependency_order(client, outbox):
    token, org, store = _setup(client, outbox, "pl2")
    db = _db()
    product = _seed_product(db, org["id"], "pl2")
    listing = _seed_listing(db, org["id"], store["id"], product.id, "pl2", price_minor=10000)
    supplier_a = _seed_supplier(db, org["id"], "Supplier A")
    supplier_b = _seed_supplier(db, org["id"], "Supplier B")
    _seed_supplier_product(db, org["id"], supplier_a.id, "sp-a-1", 4000)
    _seed_supplier_product(db, org["id"], supplier_b.id, "sp-b-1", 4200)
    _seed_mapping(db, org["id"], product.id, supplier_a.id, "sp-a-1")
    _seed_mapping(db, org["id"], product.id, supplier_b.id, "sp-b-1")
    _seed_level(db, org["id"], store["id"], product.id, 10, 10)
    _seed_daily_orders(db, org["id"], store["id"], product.id, 2)
    db.add(
        CompetitorTracking(
            organization_id=uuid.UUID(org["id"]),
            product_id=product.id,
            provider="shopify",
            provider_listing_id=listing.provider_listing_id,
            enabled=True,
        )
    )
    db.commit()
    db.close()
    plan = _post(
        client,
        token,
        org,
        "advanced/plans",
        {
            "name": "Price rise response",
            "steps": [
                {
                    "name": "respond",
                    "workflow": "supplier_price_increase",
                    "inputs": {
                        "supplier_id": str(supplier_a.id),
                        "supplier_ids": [str(supplier_a.id)],
                        "product_id": str(product.id),
                        "store_id": str(store["id"]),
                        "old_price_minor": 4000,
                        "new_price_minor": 5000,
                        "price_change_pct": 25,
                    },
                },
                {
                    "name": "reorder_check",
                    "workflow": "inventory_reorder",
                    "depends_on": ["respond"],
                    "inputs": {"product_id": str(product.id), "store_id": str(store["id"])},
                },
            ],
        },
    )
    assert plan["status"] == "ready"
    executed = _post(client, token, org, f"advanced/plans/{plan['id']}/execute", {})
    # The price step completes with a keep decision. The reorder step
    # prepares a purchase order (10 available at 2 a day is below the
    # 7-day lead threshold), so it stops waiting for human approval,
    # and the plan stops with it, exactly like the workflow itself.
    assert executed["status"] == "waiting_approval", executed
    assert [step["name"] for step in executed["steps"]] == ["respond", "reorder_check"]
    assert executed["steps"][0]["status"] == "completed"
    assert executed["steps"][1]["status"] == "waiting_approval"
    assert executed["plan"]["status"] == "waiting_approval"


def test_advanced_report_combines_stored_sections(client, outbox):
    token, org, store = _setup(client, outbox, "rp1")
    data = _get(client, token, org, "advanced/report")
    assert data["source"] == "stored_data_only"
    assert "agent_performance" in data["sections"]
    assert "workflow_optimization" in data["sections"]
    assert "sentiment" in data["sections"]
    assert "cross_marketplace" in data["sections"]
    assert "trends" in data["sections"]
    assert "decisions" in data["sections"]


def test_advanced_endpoints_are_tenant_isolated(client, outbox):
    token_a, org_a, store_a = _setup(client, outbox, "iso-a")
    token_b, org_b, store_b = _setup(client, outbox, "iso-b")
    db = _db()
    product = _seed_product(db, org_a["id"], "iso-a")
    db.close()
    response = client.get(
        f"/api/v1/advanced/forecasts/demand?organization_id={org_b['id']}&product_id={product.id}",
        headers=auth_headers(token_b),
    )
    assert response.status_code == 404, response.text


# ---------------------------------------------------------------------------
# v1.4.1 dropshipping intelligence
# ---------------------------------------------------------------------------


def _seed_dropshipping(client, outbox, suffix, alt_price=4200):
    token, org, store = _setup(client, outbox, suffix)
    db = _db()
    product = _seed_product(db, org["id"], suffix)
    listing = _seed_listing(db, org["id"], store["id"], product.id, suffix, price_minor=10000)
    supplier_a = _seed_supplier(db, org["id"], "Supplier A")
    supplier_b = _seed_supplier(db, org["id"], "Supplier B")
    _seed_supplier_product(db, org["id"], supplier_a.id, "sp-a-1", 4000, stock=10, shipping=7, gtin="4006381333931")
    _seed_supplier_product(
        db, org["id"], supplier_b.id, "sp-b-1", alt_price, stock=20, shipping=5, gtin="4006381333931"
    )
    _seed_mapping(db, org["id"], product.id, supplier_a.id, "sp-a-1")
    db.commit()
    db.close()
    return token, org, store, product, listing, supplier_a, supplier_b


def test_dropshipping_matches_by_gtin(client, outbox):
    token, org, store, product, listing, supplier_a, supplier_b = _seed_dropshipping(client, outbox, "ds1")
    data = _get(client, token, org, f"dropshipping/products/{product.id}/matches")
    assert data["available"] is True, data
    assert len(data["matches"]) == 2
    assert data["matches"][0]["match_type"] == "gtin"
    assert data["matches"][0]["match_confidence"] == 1.0


def test_dropshipping_monitoring_from_stored_history(client, outbox):
    token, org, store, product, listing, supplier_a, supplier_b = _seed_dropshipping(client, outbox, "ds2")
    db = _db()
    db.add(
        SupplierAvailability(
            organization_id=uuid.UUID(org["id"]),
            supplier_id=supplier_a.id,
            supplier_product_id="sp-a-1",
            in_stock=True,
            quantity=10,
            recorded_at=datetime.now(timezone.utc),
        )
    )
    db.add(
        SupplierPrice(
            organization_id=uuid.UUID(org["id"]),
            supplier_id=supplier_a.id,
            supplier_product_id="sp-a-1",
            price_minor=3800,
            recorded_at=datetime.now(timezone.utc) - timedelta(days=1),
        )
    )
    db.commit()
    db.close()
    data = _get(client, token, org, f"dropshipping/products/{product.id}/monitoring")
    assert data["available"] is True, data
    row = data["suppliers"][0]
    assert row["in_stock"] is True
    assert row["stock_quantity"] == 10
    assert row["price_minor"] == 4000
    assert row["previous_price_minor"] == 3800
    assert row["price_change_percent"] == 5.3
    assert row["shipping_estimate_days"] == 7


def test_dropshipping_fulfillment_rate_and_at_risk(client, outbox):
    token, org, store, product, listing, supplier_a, supplier_b = _seed_dropshipping(client, outbox, "ds3")
    db = _db()
    now = datetime.now(timezone.utc)
    fulfilled = Order(
        organization_id=uuid.UUID(org["id"]),
        store_id=uuid.UUID(store["id"]),
        provider_order_id="fulfilled-1",
        status="fulfilled",
        total_minor=10000,
        ordered_at=now - timedelta(days=5),
        fulfilled_at=now - timedelta(days=3),
    )
    db.add(fulfilled)
    db.add(
        Order(
            organization_id=uuid.UUID(org["id"]),
            store_id=uuid.UUID(store["id"]),
            provider_order_id="late-1",
            status="paid",
            total_minor=10000,
            ordered_at=now - timedelta(days=5),
        )
    )
    db.commit()
    db.close()
    data = _get(client, token, org, "dropshipping/fulfillment")
    assert data["available"] is True, data
    assert data["orders"] == 2
    assert data["fulfilled"] == 1
    assert data["fulfillment_rate"] == 0.5
    assert data["average_fulfillment_days"] == 2.0
    assert data["at_risk_count"] == 1


def test_dropshipping_alternatives_exclude_mapped(client, outbox):
    token, org, store, product, listing, supplier_a, supplier_b = _seed_dropshipping(client, outbox, "ds4")
    data = _get(client, token, org, f"dropshipping/products/{product.id}/alternatives")
    assert data["available"] is True, data
    assert len(data["alternatives"]) == 1
    assert data["alternatives"][0]["supplier_id"] == str(supplier_b.id)
    assert data["alternatives"][0]["price_minor"] == 4200


def test_dropshipping_profit_impact_is_deterministic(client, outbox):
    token, org, store, product, listing, supplier_a, supplier_b = _seed_dropshipping(client, outbox, "ds5")
    data = _get(client, token, org, f"dropshipping/products/{product.id}/profit-impact")
    assert data["available"] is True, data
    assert data["selling_price_minor"] == 10000
    by_supplier = {row["supplier_id"]: row for row in data["suppliers"]}
    assert by_supplier[str(supplier_a.id)]["net_minor"] == 6000
    assert by_supplier[str(supplier_b.id)]["net_minor"] == 5800
    assert data["suppliers"][0]["supplier_id"] == str(supplier_a.id)


def test_supplier_failure_alert_and_idempotent_check(client, outbox):
    token, org, store, product, listing, supplier_a, supplier_b = _seed_dropshipping(client, outbox, "ds6")
    db = _db()
    now = datetime.now(timezone.utc)
    # 6 availability records, only 1 in stock, and the latest one
    # (today) is out of stock, so the failure check fires.
    for i in range(6):
        db.add(
            SupplierAvailability(
                organization_id=uuid.UUID(org["id"]),
                supplier_id=supplier_a.id,
                supplier_product_id="sp-a-1",
                in_stock=(i == 5),
                recorded_at=now - timedelta(days=i),
            )
        )
    for i, price in enumerate([100, 110, 120, 130, 140, 150]):
        db.add(
            SupplierPrice(
                organization_id=uuid.UUID(org["id"]),
                supplier_id=supplier_a.id,
                supplier_product_id="sp-a-1",
                price_minor=price,
                recorded_at=now - timedelta(days=5 - i),
            )
        )
    db.commit()
    db.close()
    first = _post(client, token, org, "dropshipping/supplier-failure-check", {})
    assert first["count"] == 1, first
    assert first["raised"][0]["reused"] is False
    second = _post(client, token, org, "dropshipping/supplier-failure-check", {})
    assert second["raised"][0]["reused"] is True
    alerts = _get(client, token, org, "advanced/alerts&kind=supplier_failure")
    assert len(alerts) == 1
    assert alerts[0]["severity"] == "critical"


def test_supplier_switch_approve_replaces_mapping(client, outbox):
    token, org, store, product, listing, supplier_a, supplier_b = _seed_dropshipping(client, outbox, "ds7")
    request = _post(
        client,
        token,
        org,
        "dropshipping/switch-requests",
        {
            "product_id": str(product.id),
            "to_supplier_id": str(supplier_b.id),
            "to_supplier_product_id": "sp-b-1",
            "reason": "Supplier A is out of stock too often.",
        },
    )
    assert request["status"] == "pending"
    assert request["from_supplier_id"] == str(supplier_a.id)
    # Supplier switching needs Execute permission, like the Phase 5
    # switch path: grant it to the supplier intelligence agent first.
    granted = client.patch(
        f"/api/v1/agents/supplier_intelligence/config?organization_id={org['id']}",
        json={"permission_level": "execute"},
        headers=auth_headers(token),
    )
    assert granted.status_code == 200, granted.text
    decided = _post(client, token, org, f"dropshipping/switch-requests/{request['id']}/approve", {"reason": "Agreed."})
    assert decided["status"] == "executed", decided
    assert decided["execution"]["executed"] is True
    db = _db()
    mappings = (
        db.query(ProductSupplierMapping).filter_by(organization_id=uuid.UUID(org["id"]), product_id=product.id).all()
    )
    assert len(mappings) == 1
    assert str(mappings[0].supplier_id) == str(supplier_b.id)
    assert mappings[0].supplier_product_id == "sp-b-1"
    db.close()


def test_supplier_switch_reject_leaves_mapping(client, outbox):
    token, org, store, product, listing, supplier_a, supplier_b = _seed_dropshipping(client, outbox, "ds8")
    request = _post(
        client,
        token,
        org,
        "dropshipping/switch-requests",
        {
            "product_id": str(product.id),
            "to_supplier_id": str(supplier_b.id),
            "to_supplier_product_id": "sp-b-1",
            "reason": "Trying a switch.",
        },
    )
    decided = _post(client, token, org, f"dropshipping/switch-requests/{request['id']}/reject", {"reason": "Not yet."})
    assert decided["status"] == "rejected"
    db = _db()
    mappings = (
        db.query(ProductSupplierMapping).filter_by(organization_id=uuid.UUID(org["id"]), product_id=product.id).all()
    )
    assert len(mappings) == 1
    assert str(mappings[0].supplier_id) == str(supplier_a.id)
    db.close()


def test_supplier_switch_second_pending_request_rejected(client, outbox):
    token, org, store, product, listing, supplier_a, supplier_b = _seed_dropshipping(client, outbox, "ds9")
    payload = {
        "product_id": str(product.id),
        "to_supplier_id": str(supplier_b.id),
        "to_supplier_product_id": "sp-b-1",
        "reason": "First request.",
    }
    _post(client, token, org, "dropshipping/switch-requests", payload)
    _post(client, token, org, "dropshipping/switch-requests", payload, expect=400)
