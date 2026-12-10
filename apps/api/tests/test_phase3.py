"""Phase 3 tests: product intelligence (v0.7), profit (v0.8),
inventory and supplier intelligence (v0.9).

Profit examples are hand computed in the test comments; the
expected figures are the check, not the code under test.
"""

import io
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from conftest import auth_headers, make_org, register_user
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.intelligence.identification import gtin_check_digit_ok, normalize_sku
from app.intelligence.profit import ProfitInputs, calculate_profit, convert_currency
from app.intelligence.similarity import average_hash, hamming_distance, image_similarity, text_similarity
from app.models import (
    InventoryLevel,
    Order,
    OrderItem,
)

TEST_DB = Path(__file__).resolve().parent.parent / "test.db"


def db_session():
    engine = create_engine(f"sqlite:///{TEST_DB}", connect_args={"check_same_thread": False})
    return sessionmaker(bind=engine)()


def make_png(color=(0, 0, 0), size=(16, 16), square=None):
    image = Image.new("RGB", size, color)
    if square is not None:
        pixels = image.load()
        for x in range(square[0], square[1]):
            for y in range(square[2], square[3]):
                pixels[x, y] = (255, 255, 255)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def setup_org(client, outbox, tag):
    user, token, _refresh = register_user(client, outbox, email=f"phase3-{tag}@example.com")
    org = make_org(client, token, name=f"Phase3 {tag}")
    return token, org


def create_store(client, token, org_id, provider="shopify"):
    response = client.post(
        f"/api/v1/stores?organization_id={org_id}",
        json={"provider": provider, "provider_store_id": f"store-{uuid.uuid4().hex[:8]}", "name": "Test Store"},
        headers=auth_headers(token),
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def create_product(client, token, org_id, **overrides):
    payload = {"name": "Test Widget", "sku": f"SKU-{uuid.uuid4().hex[:8]}", "brand": "Acme", "category": "Widgets"}
    payload.update(overrides)
    response = client.post(f"/api/v1/products?organization_id={org_id}", json=payload, headers=auth_headers(token))
    assert response.status_code == 201, response.text
    return response.json()["data"]


def seed_order(db, org_id, store_id, product_id, quantity, days_ago):
    order = Order(
        organization_id=org_id,
        store_id=store_id,
        provider_order_id=f"order-{uuid.uuid4().hex[:8]}",
        status="paid",
        total_minor=10000,
        currency_code="USD",
        ordered_at=datetime.now(timezone.utc) - timedelta(days=days_ago),
    )
    db.add(order)
    db.flush()
    db.add(
        OrderItem(
            order_id=order.id,
            product_id=product_id,
            sku="SKU",
            quantity=quantity,
            price_minor=10000,
            currency_code="USD",
        )
    )
    db.commit()


# --- Identification and similarity (pure functions) ---


def test_gtin_check_digit():
    assert gtin_check_digit_ok("4006381333931") is True
    assert gtin_check_digit_ok("4006381333932") is False
    assert gtin_check_digit_ok("9780201379624") is True
    assert gtin_check_digit_ok("123") is False
    assert gtin_check_digit_ok(None) is False


def test_normalize_sku():
    assert normalize_sku("  abc-123 ") == "ABC-123"
    assert normalize_sku("   ") is None
    assert normalize_sku(None) is None


def test_text_similarity():
    assert text_similarity("Red Widget Pro", "Red Widget Pro") == 1.0
    assert text_similarity("Red Widget", "Blue Gadget") == 0.0
    assert text_similarity("Red Widget Pro", "Red Widget") == pytest.approx(2 / 3)
    assert text_similarity(None, "Red Widget") == 0.0


def test_average_hash_similarity():
    black = make_png(color=(0, 0, 0))
    black_again = make_png(color=(0, 0, 0))
    white_square = make_png(color=(0, 0, 0), square=(0, 8, 0, 8))
    hash_black = average_hash(black)
    assert hash_black == average_hash(black_again)
    assert hamming_distance(hash_black, hash_black) == 0
    assert image_similarity(hash_black, hash_black) == 1.0
    other_hash = average_hash(white_square)
    assert other_hash is not None and other_hash != hash_black
    assert image_similarity(hash_black, other_hash) is not None
    assert average_hash(b"not an image") is None


# --- Profit: hand computed examples ---


def test_profit_flat_fees_example():
    # P=10000, C=4000, M=1000, Y=300, S=500, F=200, K=100,
    # T=0, A=500, R=200.
    # Gross = 10000-4000-1000-300-500-200-100 = 3900.
    # Net = 3900-0-500-200 = 3200. Margin 32%, ROI 80%.
    # Break-even = 4000+1000+300+500+200+100+0+500+200 = 6800.
    result = calculate_profit(
        ProfitInputs(
            selling_price_minor=10000,
            product_cost_minor=4000,
            marketplace_fee_minor=1000,
            payment_fee_minor=300,
            shipping_minor=500,
            fulfilment_minor=200,
            packaging_minor=100,
            tax_minor=0,
            advertising_minor=500,
            return_allowance_minor=200,
        )
    )
    assert result.gross_profit_minor == 3900
    assert result.net_contribution_minor == 3200
    assert result.total_cost_minor == 6800
    assert result.margin_bps == 3200
    assert result.roi_bps == 8000
    assert result.break_even_price_minor == 6800
    assert result.minimum_selling_price_minor == 6800
    assert result.formula_version == "1"


def test_profit_percentage_fees_example():
    # P=20000, C=8000, M=13%+30, Y=2.9%+30, S=1000, K=100, T=1000.
    # M=2630, Y=610. Gross = 20000-8000-2630-610-1000-100 = 7660.
    # Net = 7660-1000 = 6660. Margin 33.3%, ROI 83.25%.
    # Break-even = 10160 / 0.841 = 12080.99, rounded up to 12081,
    # where net is exactly 0.
    result = calculate_profit(
        ProfitInputs(
            selling_price_minor=20000,
            product_cost_minor=8000,
            marketplace_fee_percent_bps=1300,
            marketplace_fee_flat_minor=30,
            payment_fee_percent_bps=290,
            payment_fee_flat_minor=30,
            shipping_minor=1000,
            packaging_minor=100,
            tax_minor=1000,
        )
    )
    assert result.marketplace_fee_minor == 2630
    assert result.payment_fee_minor == 610
    assert result.gross_profit_minor == 7660
    assert result.net_contribution_minor == 6660
    assert result.margin_bps == 3330
    assert result.roi_bps == 8325
    assert result.break_even_price_minor == 12081


def test_profit_loss_example():
    # P=5000, C=6000, no other costs. Net = -1000, margin -20%,
    # ROI -16.67%, break-even 6000.
    result = calculate_profit(ProfitInputs(selling_price_minor=5000, product_cost_minor=6000))
    assert result.net_contribution_minor == -1000
    assert result.margin_bps == -2000
    assert result.roi_bps == -1667
    assert result.break_even_price_minor == 6000


def test_profit_break_even_unavailable_when_fees_eat_price():
    result = calculate_profit(
        ProfitInputs(
            selling_price_minor=10000,
            product_cost_minor=1000,
            marketplace_fee_percent_bps=6000,
            payment_fee_percent_bps=5000,
        )
    )
    assert result.break_even_price_minor is None


def test_profit_validation():
    with pytest.raises(ValueError):
        calculate_profit(ProfitInputs(selling_price_minor=100, product_cost_minor=-1))
    with pytest.raises(ValueError):
        calculate_profit(ProfitInputs(selling_price_minor=100, marketplace_fee_percent_bps=10001))


def test_currency_conversion():
    assert convert_currency(10000, Decimal("0.85")) == 8500
    assert convert_currency(10001, Decimal("0.5")) == 5001
    with pytest.raises(ValueError):
        convert_currency(100, Decimal("0"))


# --- Products API ---


def test_create_product_and_invalid_gtin(client, outbox):
    token, org = setup_org(client, outbox, "create")
    product = create_product(client, token, org["id"], gtin="4006381333931")
    assert product["sku"].startswith("SKU-")
    assert product["gtin"] == "4006381333931"
    response = client.post(
        f"/api/v1/products?organization_id={org['id']}",
        json={"name": "Bad GTIN", "gtin": "4006381333932"},
        headers=auth_headers(token),
    )
    assert response.status_code == 400
    response = client.post(
        f"/api/v1/products?organization_id={org['id']}",
        json={"name": "Same SKU", "sku": product["sku"]},
        headers=auth_headers(token),
    )
    assert response.status_code == 409


def test_product_update_records_history(client, outbox):
    token, org = setup_org(client, outbox, "history")
    product = create_product(client, token, org["id"])
    response = client.patch(
        f"/api/v1/products/{product['id']}?organization_id={org['id']}",
        json={"name": "Renamed Widget", "category": "Gadgets"},
        headers=auth_headers(token),
    )
    assert response.status_code == 200, response.text
    detail = client.get(
        f"/api/v1/products/{product['id']}?organization_id={org['id']}", headers=auth_headers(token)
    ).json()["data"]
    fields = {row["field_name"] for row in detail["history"]}
    assert "name" in fields
    assert "category" in fields
    assert detail["name"] == "Renamed Widget"


def test_product_search_and_filters(client, outbox):
    token, org = setup_org(client, outbox, "search")
    create_product(client, token, org["id"], name="Red Widget", category="Widgets", brand="Acme")
    create_product(client, token, org["id"], name="Blue Gadget", category="Gadgets", brand="Other")
    rows = client.get(f"/api/v1/products?organization_id={org['id']}&search=Red", headers=auth_headers(token)).json()
    assert rows["total"] == 1
    rows = client.get(
        f"/api/v1/products?organization_id={org['id']}&category=Gadgets", headers=auth_headers(token)
    ).json()
    assert rows["total"] == 1
    rows = client.get(f"/api/v1/products?organization_id={org['id']}&brand=Acme", headers=auth_headers(token)).json()
    assert rows["total"] == 1


def test_product_cross_tenant_isolated(client, outbox):
    token, org = setup_org(client, outbox, "tenant-a")
    product = create_product(client, token, org["id"])
    other_token, _other_org = setup_org(client, outbox, "tenant-b")
    response = client.get(
        f"/api/v1/products/{product['id']}?organization_id={org['id']}", headers=auth_headers(other_token)
    )
    assert response.status_code == 404


def test_product_duplicates_and_merge(client, outbox):
    token, org = setup_org(client, outbox, "merge")
    first = create_product(client, token, org["id"], name="Red Widget Pro", brand="Acme", category="Widgets")
    second = create_product(
        client, token, org["id"], name="Red Widget Pro", brand="Acme", category="Widgets", sku="OTHER-1"
    )
    duplicates = client.get(
        f"/api/v1/products/{second['id']}/duplicates?organization_id={org['id']}", headers=auth_headers(token)
    ).json()["data"]
    assert len(duplicates) == 1
    assert duplicates[0]["reason"] == "similar_title"
    response = client.post(
        f"/api/v1/products/{first['id']}/merge?organization_id={org['id']}",
        json={"duplicate_product_id": second["id"]},
        headers=auth_headers(token),
    )
    assert response.status_code == 200, response.text
    gone = client.get(f"/api/v1/products/{second['id']}?organization_id={org['id']}", headers=auth_headers(token))
    assert gone.status_code == 404


def test_product_variants_and_images(client, outbox):
    token, org = setup_org(client, outbox, "variants")
    product = create_product(client, token, org["id"])
    variant = client.post(
        f"/api/v1/products/{product['id']}/variants?organization_id={org['id']}",
        json={"name": "Large Red", "sku": "VAR-1", "attributes": {"size": "L", "color": "red"}, "price_minor": 1999},
        headers=auth_headers(token),
    )
    assert variant.status_code == 201, variant.text
    image = client.post(
        f"/api/v1/products/{product['id']}/images?organization_id={org['id']}",
        json={"url": "https://example.com/image.png", "is_primary": True},
        headers=auth_headers(token),
    )
    assert image.status_code == 201, image.text
    uploaded = client.post(
        f"/api/v1/products/{product['id']}/images/upload?organization_id={org['id']}",
        files={"file": ("widget.png", make_png(), "image/png")},
        headers=auth_headers(token),
    )
    assert uploaded.status_code == 201, uploaded.text
    assert uploaded.json()["data"]["hashable"] is True
    assert uploaded.json()["data"]["average_hash"] is not None
    detail = client.get(
        f"/api/v1/products/{product['id']}?organization_id={org['id']}", headers=auth_headers(token)
    ).json()["data"]
    assert len(detail["variants"]) == 1
    assert len(detail["images"]) == 2


def test_product_csv_imports(client, outbox):
    token, org = setup_org(client, outbox, "csv")
    store = create_store(client, token, org["id"])
    products_csv = (
        "name,sku,brand,gtin,category\n"
        "CSV Widget,CSV-1,Acme,4006381333931,Widgets\n"
        "Bad Widget,BAD-1,Acme,4006381333932,Widgets\n"
    )
    response = client.post(
        f"/api/v1/products/import?organization_id={org['id']}",
        data={"import_type": "products"},
        files={"file": ("products.csv", products_csv, "text/csv")},
        headers=auth_headers(token),
    )
    assert response.status_code == 201, response.text
    data = response.json()["data"]
    assert data["rows_succeeded"] == 1
    assert data["rows_failed"] == 1
    inventory_csv = "sku,quantity_on_hand\nCSV-1,25\n"
    response = client.post(
        f"/api/v1/products/import?organization_id={org['id']}",
        data={"import_type": "inventory", "store_id": str(store["id"])},
        files={"file": ("inventory.csv", inventory_csv, "text/csv")},
        headers=auth_headers(token),
    )
    assert response.status_code == 201, response.text
    assert response.json()["data"]["rows_succeeded"] == 1
    reviews_csv = "sku,rating,source,title\nCSV-1,5,csv,Great widget\nCSV-1,4,csv,Good value\n"
    response = client.post(
        f"/api/v1/products/import?organization_id={org['id']}",
        data={"import_type": "reviews"},
        files={"file": ("reviews.csv", reviews_csv, "text/csv")},
        headers=auth_headers(token),
    )
    assert response.status_code == 201, response.text
    assert response.json()["data"]["rows_succeeded"] == 2


def test_watchlist(client, outbox):
    token, org = setup_org(client, outbox, "watch")
    product = create_product(client, token, org["id"])
    response = client.post(
        f"/api/v1/products/{product['id']}/watchlist?organization_id={org['id']}",
        headers=auth_headers(token),
    )
    assert response.status_code == 201
    rows = client.get(
        f"/api/v1/products?organization_id={org['id']}&watchlisted=true", headers=auth_headers(token)
    ).json()
    assert rows["total"] == 1
    response = client.delete(
        f"/api/v1/products/{product['id']}/watchlist?organization_id={org['id']}",
        headers=auth_headers(token),
    )
    assert response.status_code == 200


# --- Research ---


def test_research_run_with_stored_orders(client, outbox):
    token, org = setup_org(client, outbox, "research")
    store = create_store(client, token, org["id"], provider="ebay")
    product = create_product(client, token, org["id"], category="Widgets")
    db = db_session()
    seed_order(db, org["id"], store["id"], product["id"], quantity=10, days_ago=2)
    seed_order(db, org["id"], store["id"], product["id"], quantity=4, days_ago=10)
    db.close()
    run = client.post(
        f"/api/v1/research/runs?organization_id={org['id']}",
        json={},
        headers=auth_headers(token),
    )
    assert run.status_code == 201, run.text
    assert run.json()["data"]["results_count"] == 1
    results = client.get(f"/api/v1/research/results?organization_id={org['id']}", headers=auth_headers(token)).json()[
        "data"
    ]
    assert len(results) == 1
    result = results[0]
    assert result["total_score"] is not None
    assert result["dimension_scores"]["demand"] == 70.0
    assert result["dimension_scores"]["sales_velocity"] is not None
    assert result["evidence"]["units_sold_30d"] == 14
    assert result["evidence"]["units_sold_7d"] == 10
    assert "No imported reviews" in " ".join(result["missing_data"])
    rankings = client.get(f"/api/v1/research/rankings?organization_id={org['id']}", headers=auth_headers(token)).json()[
        "data"
    ]
    assert len(rankings) == 1
    assert rankings[0]["rank"] == 1
    assert rankings[0]["dimension_scores"] == result["dimension_scores"]


def test_research_run_with_no_data_has_no_total(client, outbox):
    token, org = setup_org(client, outbox, "research-empty")
    create_product(client, token, org["id"], category="Widgets")
    run = client.post(f"/api/v1/research/runs?organization_id={org['id']}", json={}, headers=auth_headers(token))
    assert run.status_code == 201, run.text
    results = client.get(f"/api/v1/research/results?organization_id={org['id']}", headers=auth_headers(token)).json()[
        "data"
    ]
    assert len(results) == 1
    assert results[0]["total_score"] == 50.0
    assert results[0]["confidence_score"] < 0.5
    assert results[0]["dimension_scores"]["demand"] is None
    assert len(results[0]["missing_data"]) >= 3


def test_research_trends_from_stored_data(client, outbox):
    token, org = setup_org(client, outbox, "trends")
    store = create_store(client, token, org["id"], provider="ebay")
    product = create_product(client, token, org["id"], category="Widgets")
    db = db_session()
    seed_order(db, org["id"], store["id"], product["id"], quantity=6, days_ago=1)
    db.close()
    trends = client.get(
        f"/api/v1/research/trends?organization_id={org['id']}&provider=ebay",
        headers=auth_headers(token),
    ).json()
    assert trends["data"][0]["category"] == "Widgets"
    assert trends["data"][0]["units_sold_30d"] == 6
    assert "not a live marketplace trend feed" in trends["note"]


# --- Profit API ---


def test_profit_calculate_and_history(client, outbox):
    token, org = setup_org(client, outbox, "profit")
    product = create_product(client, token, org["id"])
    response = client.post(
        f"/api/v1/profit/calculate?organization_id={org['id']}",
        json={
            "product_id": product["id"],
            "selling_price_minor": 10000,
            "product_cost_minor": 4000,
            "marketplace_fee_minor": 1000,
            "payment_fee_minor": 300,
            "shipping_minor": 500,
            "fulfilment_minor": 200,
            "packaging_minor": 100,
            "tax_minor": 0,
            "advertising_minor": 500,
            "return_allowance_minor": 200,
        },
        headers=auth_headers(token),
    )
    assert response.status_code == 201, response.text
    calc = response.json()["data"]
    assert calc["gross_profit_minor"] == 3900
    assert calc["net_contribution_minor"] == 3200
    assert calc["margin_bps"] == 3200
    assert calc["break_even_price_minor"] == 6800
    fetched = client.get(
        f"/api/v1/profit/calculations/{calc['id']}?organization_id={org['id']}",
        headers=auth_headers(token),
    ).json()["data"]
    assert fetched["inputs"]["selling_price_minor"] == 10000
    assert fetched["formula_version"] == "1"
    history = client.get(
        f"/api/v1/profit/history?organization_id={org['id']}&product_id={product['id']}",
        headers=auth_headers(token),
    ).json()
    assert history["total"] == 1


def test_profit_fee_rule_and_tax_config(client, outbox):
    token, org = setup_org(client, outbox, "fees")
    product = create_product(client, token, org["id"])
    rule = client.post(
        f"/api/v1/profit/fee-rules?organization_id={org['id']}",
        json={
            "provider": "ebay",
            "fee_type": "marketplace",
            "name": "eBay final value",
            "percent_bps": 1300,
            "flat_minor": 30,
        },
        headers=auth_headers(token),
    )
    assert rule.status_code == 201, rule.text
    tax = client.put(
        f"/api/v1/profit/tax-config?organization_id={org['id']}",
        json={"rate_bps": 500},
        headers=auth_headers(token),
    )
    assert tax.status_code == 200
    response = client.post(
        f"/api/v1/profit/calculate?organization_id={org['id']}",
        json={
            "product_id": product["id"],
            "selling_price_minor": 20000,
            "product_cost_minor": 8000,
            "provider": "ebay",
            "shipping_minor": 1000,
            "packaging_minor": 100,
        },
        headers=auth_headers(token),
    )
    assert response.status_code == 201, response.text
    calc = response.json()["data"]
    assert calc["inputs"]["marketplace_fee_minor"] is None
    # Marketplace fee 2630 and tax 1000 are applied from the rule and config.
    assert calc["gross_profit_minor"] == 20000 - 8000 - 2630 - 0 - 1000 - 100
    assert calc["net_contribution_minor"] == calc["gross_profit_minor"] - 1000


def test_profit_simulate_and_compare(client, outbox):
    token, org = setup_org(client, outbox, "simulate")
    product = create_product(client, token, org["id"])
    supplier = client.post(
        f"/api/v1/suppliers?organization_id={org['id']}",
        json={"name": "Supplier A"},
        headers=auth_headers(token),
    ).json()["data"]
    catalog = (
        "supplier_product_id,name,sku,gtin,price,currency_code,stock_quantity,shipping_estimate_days\n"
        "SUP-1,Test Widget,SKU-1,,40.00,USD,10,5\n"
        "SUP-2,Test Widget,SKU-1,,35.00,USD,8,7\n"
    )
    imported = client.post(
        f"/api/v1/suppliers/{supplier['id']}/import?organization_id={org['id']}",
        data={"import_type": "supplier_catalog"},
        files={"file": ("catalog.csv", catalog, "text/csv")},
        headers=auth_headers(token),
    )
    assert imported.status_code == 201, imported.text
    mapped = client.post(
        f"/api/v1/suppliers/{supplier['id']}/map?organization_id={org['id']}",
        json={"product_id": product["id"], "supplier_product_id": "SUP-1", "match_type": "manual"},
        headers=auth_headers(token),
    )
    assert mapped.status_code == 201, mapped.text
    mapped2 = client.post(
        f"/api/v1/suppliers/{supplier['id']}/map?organization_id={org['id']}",
        json={"product_id": product["id"], "supplier_product_id": "SUP-2", "match_type": "manual"},
        headers=auth_headers(token),
    )
    assert mapped2.status_code == 201, mapped2.text
    base = {
        "product_id": product["id"],
        "selling_price_minor": 10000,
        "product_cost_minor": 4000,
        "marketplace_fee_minor": 1000,
    }
    simulated = client.post(
        f"/api/v1/profit/simulate?organization_id={org['id']}",
        json={
            "product_id": product["id"],
            "base": base,
            "scenarios": [{"name": "price up", "selling_price_minor": 12000}],
        },
        headers=auth_headers(token),
    )
    assert simulated.status_code == 201, simulated.text
    scenarios = simulated.json()["data"]["scenarios"]
    assert len(scenarios) == 1
    assert scenarios[0]["result"]["net_contribution_minor"] == 12000 - 4000 - 1000
    compared = client.get(
        f"/api/v1/profit/compare?organization_id={org['id']}&product_id={product['id']}&selling_price_minor=10000",
        headers=auth_headers(token),
    ).json()["data"]
    assert len(compared) == 2
    assert compared[0]["product_cost_minor"] == 3500
    assert compared[0]["result"]["net_contribution_minor"] > compared[1]["result"]["net_contribution_minor"]


def test_profit_currency_rates(client, outbox):
    token, org = setup_org(client, outbox, "fx")
    rate = client.post(
        f"/api/v1/profit/currency-rates?organization_id={org['id']}",
        json={"from_currency": "EUR", "to_currency": "USD", "rate": "1.08"},
        headers=auth_headers(token),
    )
    assert rate.status_code == 201, rate.text
    converted = client.post(
        f"/api/v1/profit/convert?organization_id={org['id']}&amount_minor=10000&from_currency=EUR&to_currency=USD",
        headers=auth_headers(token),
    ).json()["data"]
    assert converted["amount_minor"] == 10800
    missing = client.post(
        f"/api/v1/profit/convert?organization_id={org['id']}&amount_minor=10000&from_currency=GBP&to_currency=USD",
        headers=auth_headers(token),
    )
    assert missing.status_code == 404


def test_profit_cross_tenant_isolated(client, outbox):
    token, org = setup_org(client, outbox, "profit-tenant")
    product = create_product(client, token, org["id"])
    other_token, _other_org = setup_org(client, outbox, "profit-tenant-b")
    response = client.post(
        f"/api/v1/profit/calculate?organization_id={org['id']}",
        json={"product_id": product["id"], "selling_price_minor": 1000},
        headers=auth_headers(other_token),
    )
    assert response.status_code == 404


# --- Inventory ---


def test_inventory_dashboard_adjust_and_alerts(client, outbox):
    token, org = setup_org(client, outbox, "inventory")
    store = create_store(client, token, org["id"])
    product = create_product(client, token, org["id"])
    inventory_csv = f"sku,quantity_on_hand\n{product['sku']},0\n"
    imported = client.post(
        f"/api/v1/products/import?organization_id={org['id']}",
        data={"import_type": "inventory", "store_id": str(store["id"])},
        files={"file": ("inventory.csv", inventory_csv, "text/csv")},
        headers=auth_headers(token),
    )
    assert imported.status_code == 201, imported.text
    dashboard = client.get(f"/api/v1/inventory?organization_id={org['id']}", headers=auth_headers(token)).json()["data"]
    assert dashboard["totals"]["stockouts"] == 1
    assert dashboard["levels"][0]["days_of_inventory"] is None
    recomputed = client.post(
        f"/api/v1/inventory/recompute?organization_id={org['id']}", headers=auth_headers(token)
    ).json()["data"]
    assert recomputed["alerts_created"] >= 1
    alerts = client.get(f"/api/v1/inventory/alerts?organization_id={org['id']}", headers=auth_headers(token)).json()[
        "data"
    ]
    assert any(alert["alert_type"] == "stockout" for alert in alerts)
    adjusted = client.post(
        f"/api/v1/inventory/{product['id']}/adjust?organization_id={org['id']}",
        json={"store_id": store["id"], "quantity_on_hand": 50, "reason": "adjustment"},
        headers=auth_headers(token),
    )
    assert adjusted.status_code == 201, adjusted.text
    assert adjusted.json()["data"]["quantity_available"] == 50
    detail = client.get(
        f"/api/v1/inventory/{product['id']}?organization_id={org['id']}", headers=auth_headers(token)
    ).json()["data"]
    assert detail["velocity_per_day"] is None
    # The import set stock to 0, which is no change and records no
    # movement; the manual adjustment is the one movement recorded.
    assert len(detail["movements"]) == 1
    assert detail["movements"][0]["quantity_change"] == 50
    assert detail["movements"][0]["reason"] == "adjustment"


def test_inventory_velocity_and_reorder(client, outbox):
    token, org = setup_org(client, outbox, "velocity")
    store = create_store(client, token, org["id"])
    product = create_product(client, token, org["id"])
    db = db_session()
    db.add(
        InventoryLevel(
            organization_id=uuid.UUID(org["id"]),
            store_id=uuid.UUID(store["id"]),
            product_id=uuid.UUID(product["id"]),
            quantity_on_hand=10,
            quantity_available=10,
        )
    )
    db.commit()
    seed_order(db, org["id"], store["id"], product["id"], quantity=30, days_ago=2)
    db.close()
    detail = client.get(
        f"/api/v1/inventory/{product['id']}?organization_id={org['id']}", headers=auth_headers(token)
    ).json()["data"]
    assert detail["velocity_per_day"] == 1.0
    assert detail["levels"][0]["days_of_inventory"] == 10.0
    reorder = client.post(
        f"/api/v1/inventory/reorder-recommendations?organization_id={org['id']}",
        headers=auth_headers(token),
    ).json()["data"]
    assert len(reorder) == 1
    # Target is ceil(1.0 * (7 + 7)) = 14, available 10, so 4 units.
    assert reorder[0]["recommended_quantity"] == 4


# --- Supplier intelligence ---


def _import_supplier_csv(client, token, org_id, supplier_id, import_type, text):
    return client.post(
        f"/api/v1/suppliers/{supplier_id}/import?organization_id={org_id}",
        data={"import_type": import_type},
        files={"file": ("import.csv", text, "text/csv")},
        headers=auth_headers(token),
    )


def test_supplier_price_change_alert(client, outbox):
    token, org = setup_org(client, outbox, "supplier-alert")
    supplier = client.post(
        f"/api/v1/suppliers?organization_id={org['id']}",
        json={"name": "Supplier A"},
        headers=auth_headers(token),
    ).json()["data"]
    catalog = "supplier_product_id,name,price,currency_code,stock_quantity\nSUP-1,Widget,40.00,USD,10\n"
    assert (
        _import_supplier_csv(client, token, org["id"], supplier["id"], "supplier_catalog", catalog).status_code == 201
    )
    prices = "supplier_product_id,price\nSUP-1,45.00\n"
    assert _import_supplier_csv(client, token, org["id"], supplier["id"], "supplier_prices", prices).status_code == 201
    alerts = client.get(
        f"/api/v1/suppliers/{supplier['id']}/alerts?organization_id={org['id']}",
        headers=auth_headers(token),
    ).json()["data"]
    assert len(alerts) == 1
    assert alerts[0]["alert_type"] == "price_increase"
    assert alerts[0]["old_value"] == "4000"
    assert alerts[0]["new_value"] == "4500"
    availability = "supplier_product_id,in_stock,quantity\nSUP-1,false,0\n"
    assert (
        _import_supplier_csv(
            client, token, org["id"], supplier["id"], "supplier_availability", availability
        ).status_code
        == 201
    )
    alerts = client.get(
        f"/api/v1/suppliers/{supplier['id']}/alerts?organization_id={org['id']}",
        headers=auth_headers(token),
    ).json()["data"]
    assert any(alert["alert_type"] == "stock_out" for alert in alerts)


def test_supplier_reliability_needs_history(client, outbox):
    token, org = setup_org(client, outbox, "reliability-empty")
    supplier = client.post(
        f"/api/v1/suppliers?organization_id={org['id']}",
        json={"name": "New Supplier"},
        headers=auth_headers(token),
    ).json()["data"]
    reliability = client.get(
        f"/api/v1/suppliers/{supplier['id']}/reliability?organization_id={org['id']}",
        headers=auth_headers(token),
    ).json()["data"]
    assert reliability["score"] is None
    assert reliability["reason"] == "insufficient_data"


def test_supplier_reliability_with_history(client, outbox):
    token, org = setup_org(client, outbox, "reliability")
    supplier = client.post(
        f"/api/v1/suppliers?organization_id={org['id']}",
        json={"name": "Supplier A"},
        headers=auth_headers(token),
    ).json()["data"]
    catalog = "supplier_product_id,name,price,currency_code,stock_quantity\nSUP-1,Widget,40.00,USD,10\n"
    assert (
        _import_supplier_csv(client, token, org["id"], supplier["id"], "supplier_catalog", catalog).status_code == 201
    )
    for _ in range(3):
        availability = "supplier_product_id,in_stock,quantity\nSUP-1,true,10\n"
        assert (
            _import_supplier_csv(
                client, token, org["id"], supplier["id"], "supplier_availability", availability
            ).status_code
            == 201
        )
    prices = "supplier_product_id,price\nSUP-1,41.00\n"
    assert _import_supplier_csv(client, token, org["id"], supplier["id"], "supplier_prices", prices).status_code == 201
    refreshed = client.post(
        f"/api/v1/suppliers/{supplier['id']}/reliability?organization_id={org['id']}",
        headers=auth_headers(token),
    )
    assert refreshed.status_code == 201, refreshed.text
    data = refreshed.json()["data"]
    assert data["score"] is not None
    assert 0 <= data["score"] <= 100
    assert data["components"]["availability_rate"] == 100.0
    assert data["components"]["price_increases"] == 1
    history = client.get(
        f"/api/v1/suppliers/{supplier['id']}/price-history?organization_id={org['id']}",
        headers=auth_headers(token),
    ).json()["data"]
    assert len(history) == 2
