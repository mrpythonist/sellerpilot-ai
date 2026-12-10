"""Integration framework tests (Phase 2, v0.4-v0.6).

Adapters are tested against a fake transport that returns fixture
payloads, never against a real marketplace. A test that passes here
proves the sync logic, normalisation, error handling, retries, and
idempotency. It does not prove a live connection, and no test here
claims one.
"""

import base64
import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from conftest import auth_headers, make_org, register_user
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.integrations.amazon import AmazonAdapter, sign_sp_api_request
from app.integrations.base import TokenSet, money_to_minor
from app.integrations.crypto import decrypt_token, encrypt_token
from app.integrations.csv_import import parse_csv_text, validate_rows
from app.integrations.ebay import EbayAdapter
from app.integrations.idempotency import find_existing, store_result
from app.integrations.oauth import create_oauth_state, verify_oauth_state
from app.integrations.rate_limit import TokenBucket
from app.integrations.retry import ProviderError, call_with_retry
from app.integrations.shopify import WEBHOOK_TOPICS, ShopifyAdapter
from app.integrations.suppliers import match_supplier_product
from app.integrations.sync import run_sync, save_tokens
from app.integrations.transport import TransportResponse
from app.models import Store, StoreCredential, Supplier, SupplierProduct


def _db():
    engine = create_engine("sqlite:///./test.db", connect_args={"check_same_thread": False})
    return sessionmaker(bind=engine)()


class FakeTransport:
    """A transport that answers from a dict of URL substring to payload."""

    def __init__(self, routes: dict[str, tuple[int, dict]]):
        self.routes = routes
        self.calls: list[tuple[str, str]] = []

    def request(self, method, url, *, headers=None, params=None, json_body=None, data=None, timeout_seconds=30.0):
        self.calls.append((method, url))
        for substring, (status, payload) in self.routes.items():
            if substring in url:
                return TransportResponse(status, payload, {}, json.dumps(payload))
        raise AssertionError(f"FakeTransport has no route for {method} {url}")


SHOPIFY_PRODUCTS = {
    "products": [
        {
            "id": 111,
            "title": "Test Widget",
            "status": "active",
            "body_html": "A widget",
            "image": {"src": "https://example.com/img.jpg"},
            "variants": [
                {"id": 1, "sku": "WID-001", "barcode": "1234567890123", "price": "19.99", "inventory_quantity": 5}
            ],
        },
        {
            "id": 112,
            "title": "Second Widget",
            "status": "active",
            "body_html": "",
            "image": None,
            "variants": [{"id": 2, "sku": "WID-002", "barcode": None, "price": "9.50", "inventory_quantity": 0}],
        },
    ]
}
SHOPIFY_ORDERS = {
    "orders": [
        {
            "id": 222,
            "order_number": 1001,
            "financial_status": "paid",
            "total_price": "39.98",
            "currency": "USD",
            "created_at": "2026-12-10T10:00:00Z",
            "line_items": [{"product_id": 111, "sku": "WID-001", "quantity": 2, "price": "19.99"}],
        }
    ]
}

EBAY_ITEMS = {
    "inventoryItems": [
        {
            "sku": "EB-1",
            "product": {"title": "eBay Gadget", "description": "A gadget", "gtin": "9876543210987"},
            "availability": {"shipToLocationAvailability": {"quantity": 3}},
        }
    ]
}
EBAY_ORDERS = {
    "orders": [
        {
            "orderId": "EB-ORD-1",
            "orderFulfillmentStatus": "FULFILLED",
            "pricingSummary": {"total": {"value": "29.99", "currency": "USD"}},
            "creationDate": "2026-12-09T08:00:00Z",
            "buyer": {"username": "buyer1"},
            "lineItems": [
                {
                    "legacyItemId": "123",
                    "sku": "EB-1",
                    "quantity": 1,
                    "lineItemCost": {"value": "29.99", "currency": "USD"},
                }
            ],
        }
    ]
}
EBAY_BROWSE = {
    "itemSummaries": [
        {
            "itemId": "v1|123",
            "title": "eBay Gadget",
            "price": {"value": "29.99", "currency": "USD"},
            "image": {"imageUrl": "https://example.com/e.jpg"},
        }
    ]
}

AMAZON_LISTINGS = {
    "items": [
        {
            "sku": "AMZ-1",
            "asin": "B000TEST1",
            "summaries": [
                {
                    "itemName": "Amazon Thing",
                    "status": "ACTIVE",
                    "price": {"value": "24.50", "currency": "USD"},
                    "fulfillableQuantity": 7,
                }
            ],
        }
    ]
}
AMAZON_INVENTORY = {
    "payload": {"inventorySummaries": [{"asin": "B000TEST1", "sellerSku": "AMZ-1", "totalQuantity": 7}]}
}
AMAZON_ORDERS = {
    "payload": {
        "Orders": [
            {
                "AmazonOrderId": "111-222",
                "OrderStatus": "Shipped",
                "OrderTotal": {"Amount": "24.50", "CurrencyCode": "USD"},
                "PurchaseDate": "2026-12-08T12:00:00Z",
            }
        ]
    }
}
AMAZON_FINANCES = {"payload": {"FinancialEvents": {"ShipmentEventList": [{"AmazonOrderId": "111-222"}]}}}


def _make_store_with_credentials(client, outbox, provider, provider_store_id):
    suffix = uuid.uuid4().hex[:8]
    _user, token, _refresh = register_user(client, outbox, email=f"int-{suffix}@example.com")
    org = make_org(client, token, "Integration Org")
    created = client.post(
        f"/api/v1/stores?organization_id={org['id']}",
        json={"provider": provider, "provider_store_id": provider_store_id, "name": f"{provider} store"},
        headers=auth_headers(token),
    )
    assert created.status_code == 201, created.text
    store_id = created.json()["data"]["id"]
    db = _db()
    store = db.get(Store, uuid.UUID(store_id))
    save_tokens(
        db, store.id, TokenSet(access_token="fake-access-token", refresh_token="fake-refresh-token", expires_at=None)
    )
    db.close()
    return token, org, store_id


def _store_row(store_id):
    db = _db()
    store = db.get(Store, uuid.UUID(store_id))
    db.expunge(store)
    db.close()
    return store


# --- crypto ---


def test_token_encryption_roundtrip():
    encrypted = encrypt_token("secret-token-value")
    assert encrypted != "secret-token-value"
    assert decrypt_token(encrypted) == "secret-token-value"


def test_token_encryption_rejects_bad_key(monkeypatch):
    from app import config as config_module

    monkeypatch.setattr(config_module.settings, "token_encryption_key", "not-base64!!")
    with pytest.raises(ValueError):
        encrypt_token("x")


# --- money ---


def test_money_to_minor():
    assert money_to_minor("19.99", "USD") == (1999, "USD")
    assert money_to_minor("9.5", "USD") == (950, "USD")
    assert money_to_minor(None, "USD") == (None, "USD")
    assert money_to_minor("not-a-number", "USD") == (None, "USD")


# --- rate limiting and retries ---


def test_token_bucket_blocks_when_empty():
    bucket = TokenBucket(capacity=2, refill_per_second=0.0, now=1000.0)
    assert bucket.consume(now=1000.0)
    assert bucket.consume(now=1000.0)
    assert not bucket.consume(now=1000.0)
    assert bucket.retry_after_seconds(now=1000.0) > 0


def test_call_with_retry_retries_transient_then_succeeds():
    attempts = {"count": 0}

    def flaky():
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise ProviderError("boom", status_code=503)
        return "ok"

    assert call_with_retry(flaky, sleep=lambda seconds: None) == "ok"
    assert attempts["count"] == 3


def test_call_with_retry_does_not_retry_permanent():
    attempts = {"count": 0}

    def bad():
        attempts["count"] += 1
        raise ProviderError("not found", status_code=404)

    with pytest.raises(ProviderError):
        call_with_retry(bad, sleep=lambda seconds: None)
    assert attempts["count"] == 1


# --- idempotency ---


def test_idempotency_hit_and_conflict(client, outbox):
    suffix = uuid.uuid4().hex[:8]
    _user, token, _refresh = register_user(client, outbox, email=f"idem-{suffix}@example.com")
    org = make_org(client, token, "Idempotency Org")
    db = _db()
    outcome, _stored = find_existing(db, uuid.UUID(org["id"]), "key-1", {"a": 1})
    assert outcome == "miss"
    store_result(db, uuid.UUID(org["id"]), "key-1", "POST /test", {"a": 1}, {"data": {"ok": True}}, 200)
    outcome, stored = find_existing(db, uuid.UUID(org["id"]), "key-1", {"a": 1})
    assert outcome == "hit"
    assert stored["response"] == {"data": {"ok": True}}
    outcome, _stored = find_existing(db, uuid.UUID(org["id"]), "key-1", {"a": 2})
    assert outcome == "conflict"
    db.close()


# --- OAuth state ---


def test_oauth_state_roundtrip_and_tamper():
    state = create_oauth_state(provider="shopify", organization_id="org-1", store_id="store-1")
    payload = verify_oauth_state(state, provider="shopify")
    assert payload is not None
    assert payload["organization_id"] == "org-1"
    assert verify_oauth_state(state, provider="ebay") is None
    assert verify_oauth_state(state + "x", provider="shopify") is None
    assert verify_oauth_state("garbage", provider="shopify") is None


# --- Shopify sync ---


def test_shopify_full_sync_creates_products_listings_inventory_orders(client, outbox):
    _token, _org, store_id = _make_store_with_credentials(client, outbox, "shopify", "test-shop.myshopify.com")
    transport = FakeTransport(
        {
            "products.json": (200, SHOPIFY_PRODUCTS),
            "orders.json": (200, SHOPIFY_ORDERS),
        }
    )
    db = _db()
    store = db.get(Store, uuid.UUID(store_id))
    run = run_sync(db, store, "full", transport=transport)
    assert run.status == "completed", run.error_message
    assert run.records_processed == 7  # 2 products + 2 listings + 2 inventory + 1 order
    assert run.records_created == 7  # 2 products, 2 listings, 2 inventory levels, 1 order
    assert store.status == "connected"
    assert store.last_synced_at is not None
    db.close()

    # A second identical sync updates instead of duplicating.
    db = _db()
    store = db.get(Store, uuid.UUID(store_id))
    run2 = run_sync(db, store, "full", transport=transport)
    assert run2.status == "completed"
    assert run2.records_created == 0
    db.close()


def test_shopify_subscribe_webhooks_creates_all_topics():
    transport = FakeTransport({"webhooks.json": (201, {"webhook": {"id": 1}})})
    adapter = ShopifyAdapter(transport=transport)
    subscribed = adapter.subscribe_webhooks(
        access_token="tok",
        webhook_url="http://localhost:8000/api/v1/webhooks/shopify",
        shop="test-shop.myshopify.com",
    )
    assert subscribed == WEBHOOK_TOPICS
    assert len(transport.calls) == len(WEBHOOK_TOPICS)
    assert all(method == "POST" for method, _url in transport.calls)


def test_shopify_callback_subscribes_webhooks(client, outbox, monkeypatch):
    from app.routers import integrations as integrations_router

    token, org, store_id = _make_store_with_credentials(client, outbox, "shopify", "cb-shop.myshopify.com")
    transport = FakeTransport(
        {
            "oauth/access_token": (200, {"access_token": "tok", "scope": "read_products"}),
            "webhooks.json": (201, {"webhook": {"id": 1}}),
        }
    )
    monkeypatch.setattr(integrations_router, "get_adapter", lambda provider: ShopifyAdapter(transport=transport))
    state = create_oauth_state(provider="shopify", organization_id=org["id"], store_id=store_id)
    response = client.get(f"/api/v1/stores/callback/shopify?code=abc&state={state}", follow_redirects=False)
    assert response.status_code == 302
    assert "connected=" in response.headers["location"]
    assert len([call for call in transport.calls if "webhooks.json" in call[1]]) == len(WEBHOOK_TOPICS)
    db = _db()
    from app.models import IntegrationLog

    log = db.query(IntegrationLog).filter_by(store_id=uuid.UUID(store_id), operation="webhook_subscribe").first()
    assert log is not None
    assert log.status == "success"
    db.close()


def test_shopify_sync_with_idempotency_key_returns_same_run(client, outbox):
    _token, _org, store_id = _make_store_with_credentials(client, outbox, "shopify", "idem-shop.myshopify.com")
    transport = FakeTransport({"products.json": (200, SHOPIFY_PRODUCTS), "orders.json": (200, SHOPIFY_ORDERS)})
    db = _db()
    store = db.get(Store, uuid.UUID(store_id))
    run1 = run_sync(db, store, "products", transport=transport, idempotency_key="sync-key-1")
    run2 = run_sync(db, store, "products", transport=transport, idempotency_key="sync-key-1")
    assert run1.id == run2.id
    db.close()


def test_shopify_sync_fails_cleanly_on_provider_error(client, outbox):
    _token, _org, store_id = _make_store_with_credentials(client, outbox, "shopify", "bad-shop.myshopify.com")
    transport = FakeTransport({"products.json": (500, {"error": "boom"}), "orders.json": (200, SHOPIFY_ORDERS)})
    db = _db()
    store = db.get(Store, uuid.UUID(store_id))
    run = run_sync(db, store, "products", transport=transport)
    assert run.status == "failed"
    assert run.error_code == "sync_failed"
    assert store.status == "error"
    db.close()


# --- eBay sync ---


def test_ebay_sync_creates_listings_inventory_orders_and_product_lookup(client, outbox):
    _token, _org, store_id = _make_store_with_credentials(client, outbox, "ebay", "ebay-seller-1")
    transport = FakeTransport(
        {
            "inventory_item": (200, EBAY_ITEMS),
            "fulfillment/v1/order": (200, EBAY_ORDERS),
            "item_summary/search": (200, EBAY_BROWSE),
        }
    )
    db = _db()
    store = db.get(Store, uuid.UUID(store_id))
    run = run_sync(db, store, "full", transport=transport)
    assert run.status == "completed", run.error_message
    assert run.records_processed == 4  # 1 product + 1 listing + 1 inventory + 1 order
    db.close()
    adapter = EbayAdapter(transport)
    product = adapter.get_product(access_token="fake-access-token", provider_product_id="eBay Gadget")
    assert product is not None
    assert product.name == "eBay Gadget"
    assert product.price_minor == 2999


def test_ebay_token_refresh_saves_new_token(client, outbox):
    _token, _org, store_id = _make_store_with_credentials(client, outbox, "ebay", "ebay-seller-2")
    db = _db()
    store = db.get(Store, uuid.UUID(store_id))
    credential = db.query(StoreCredential).filter_by(store_id=store.id).first()
    credential.token_expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db.commit()
    transport = FakeTransport(
        {
            "oauth2/token": (200, {"access_token": "new-token", "refresh_token": "new-refresh", "expires_in": 7200}),
            "inventory_item": (200, EBAY_ITEMS),
        }
    )
    run = run_sync(db, store, "products", transport=transport)
    assert run.status == "completed", run.error_message
    credential = db.query(StoreCredential).filter_by(store_id=store.id).first()
    from app.integrations.crypto import decrypt_token as _decrypt

    assert _decrypt(credential.access_token_encrypted) == "new-token"
    db.close()


# --- Amazon sync ---


def test_amazon_sync_creates_products_listings_inventory_orders(client, outbox):
    _token, _org, store_id = _make_store_with_credentials(client, outbox, "amazon", "amazon-seller-1")
    transport = FakeTransport(
        {
            "listings/2021-08-01": (200, AMAZON_LISTINGS),
            "inventory/v1/summaries": (200, AMAZON_INVENTORY),
            "orders/v0/orders": (200, AMAZON_ORDERS),
        }
    )
    db = _db()
    store = db.get(Store, uuid.UUID(store_id))
    run = run_sync(db, store, "full", transport=transport)
    assert run.status == "completed", run.error_message
    assert run.records_processed == 4  # 1 product + 1 listing + 1 inventory + 1 order
    db.close()


def test_amazon_financial_data_is_partial_and_counts_events(client, outbox):
    transport = FakeTransport({"financialEvents": (200, AMAZON_FINANCES)})
    adapter = AmazonAdapter(transport)
    result = adapter.sync_financial_data(access_token="fake-access-token")
    assert result.processed == 1


def test_sigv4_signing_is_deterministic_and_tamper_sensitive():
    headers = sign_sp_api_request(
        method="GET",
        url="https://sellingpartnerapi-na.amazon.com/orders/v0/orders?MarketplaceIds=ATVPDKIKX0DER",
        headers={"x-amz-access-token": "token"},
        body=b"",
        access_key="AKIDEXAMPLE",
        secret_key="wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY",
        region="us-east-1",
        timestamp=datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc),
    )
    again = sign_sp_api_request(
        method="GET",
        url="https://sellingpartnerapi-na.amazon.com/orders/v0/orders?MarketplaceIds=ATVPDKIKX0DER",
        headers={"x-amz-access-token": "token"},
        body=b"",
        access_key="AKIDEXAMPLE",
        secret_key="wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY",
        region="us-east-1",
        timestamp=datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc),
    )
    assert headers["Authorization"] == again["Authorization"]
    assert "X-Amz-Date" in headers
    changed = sign_sp_api_request(
        method="GET",
        url="https://sellingpartnerapi-na.amazon.com/orders/v0/orders?MarketplaceIds=OTHER",
        headers={"x-amz-access-token": "token"},
        body=b"",
        access_key="AKIDEXAMPLE",
        secret_key="wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY",
        region="us-east-1",
        timestamp=datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc),
    )
    assert changed["Authorization"] != headers["Authorization"]


# --- OAuth connect endpoint ---


def test_connect_unconfigured_provider_returns_409(client, outbox):
    token, org, store_id = _make_store_with_credentials(client, outbox, "shopify", "noconfig.myshopify.com")
    response = client.post(
        f"/api/v1/stores/connect/shopify?organization_id={org['id']}",
        json={"store_id": store_id},
        headers=auth_headers(token),
    )
    assert response.status_code == 409, response.text
    assert "not configured" in response.json()["error"]["message"]


def test_connect_configured_provider_returns_authorization_url(client, outbox, monkeypatch):
    from app import config as config_module

    monkeypatch.setattr(config_module.settings, "shopify_api_key", "test-key")
    monkeypatch.setattr(config_module.settings, "shopify_api_secret", "test-secret")
    token, org, store_id = _make_store_with_credentials(client, outbox, "shopify", "cfg-shop.myshopify.com")
    response = client.post(
        f"/api/v1/stores/connect/shopify?organization_id={org['id']}",
        json={"store_id": store_id},
        headers=auth_headers(token),
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert "cfg-shop.myshopify.com/admin/oauth/authorize" in data["authorization_url"]
    assert "test-key" in data["authorization_url"]


def test_connect_wrong_provider_for_store_returns_400(client, outbox):
    token, org, store_id = _make_store_with_credentials(client, outbox, "shopify", "wrong.myshopify.com")
    response = client.post(
        f"/api/v1/stores/connect/ebay?organization_id={org['id']}",
        json={"store_id": store_id},
        headers=auth_headers(token),
    )
    assert response.status_code == 400


def test_oauth_callback_with_bad_state_redirects_with_error(client, outbox):
    response = client.get("/api/v1/stores/callback/shopify?code=abc&state=garbage", follow_redirects=False)
    assert response.status_code == 302
    assert "error=invalid_state" in response.headers["location"]


# --- diagnostics and capabilities ---


def test_diagnostics_after_sync_shows_real_stored_data(client, outbox):
    token, org, store_id = _make_store_with_credentials(client, outbox, "shopify", "diag-shop.myshopify.com")
    transport = FakeTransport({"products.json": (200, SHOPIFY_PRODUCTS), "orders.json": (200, SHOPIFY_ORDERS)})
    db = _db()
    store = db.get(Store, uuid.UUID(store_id))
    run_sync(db, store, "products", transport=transport)
    db.close()
    response = client.get(
        f"/api/v1/stores/{store_id}/diagnostics?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["provider"] == "shopify"
    assert data["status"] == "connected"
    assert data["has_credentials"] is True
    assert data["last_synced_at"] is not None
    assert data["last_sync"]["status"] == "completed"
    assert data["last_sync"]["records_processed"] == 2
    assert len(data["capabilities"]) == 7
    assert all(cap["support_status"] == "unverified" for cap in data["capabilities"])


def test_capabilities_endpoint_lists_registry(client, outbox):
    token, org, _store_id = _make_store_with_credentials(client, outbox, "shopify", "cap-shop.myshopify.com")
    response = client.get(f"/api/v1/integrations/capabilities?organization_id={org['id']}", headers=auth_headers(token))
    assert response.status_code == 200
    rows = response.json()["data"]
    assert len(rows) == 31
    live = [
        row for row in rows if row["provider"] in ("shopify", "ebay", "amazon") and row["support_status"] == "supported"
    ]
    assert live == []
    aliexpress = [row for row in rows if row["provider"] == "aliexpress"][0]
    assert aliexpress["support_status"] == "not_supported"


def test_diagnostics_cross_tenant_is_denied(client, outbox):
    token_a, org_a, store_id = _make_store_with_credentials(client, outbox, "shopify", "x-shop.myshopify.com")
    suffix = uuid.uuid4().hex[:8]
    _user, token_b, _refresh = register_user(client, outbox, email=f"other-{suffix}@example.com")
    response = client.get(
        f"/api/v1/stores/{store_id}/diagnostics?organization_id={org_a['id']}", headers=auth_headers(token_b)
    )
    assert response.status_code == 404


# --- sync endpoint and sync runs ---


def test_sync_endpoint_queues_run_and_lists_runs(client, outbox):
    token, org, store_id = _make_store_with_credentials(client, outbox, "shopify", "queue-shop.myshopify.com")
    response = client.post(
        f"/api/v1/stores/{store_id}/sync?organization_id={org['id']}&sync_type=products",
        headers={**auth_headers(token), "Idempotency-Key": "sync-endpoint-key-1"},
    )
    assert response.status_code == 202, response.text
    run_id = response.json()["data"]["sync_run_id"]
    runs = client.get(f"/api/v1/stores/{store_id}/sync-runs?organization_id={org['id']}", headers=auth_headers(token))
    assert runs.status_code == 200
    assert any(row["id"] == run_id for row in runs.json()["data"])
    # Same idempotency key with the same request returns the stored result.
    again = client.post(
        f"/api/v1/stores/{store_id}/sync?organization_id={org['id']}&sync_type=products",
        headers={**auth_headers(token), "Idempotency-Key": "sync-endpoint-key-1"},
    )
    assert again.status_code == 202
    assert again.json()["data"]["sync_run_id"] == run_id
    # Same key with a different request is a conflict.
    conflict = client.post(
        f"/api/v1/stores/{store_id}/sync?organization_id={org['id']}&sync_type=orders",
        headers={**auth_headers(token), "Idempotency-Key": "sync-endpoint-key-1"},
    )
    assert conflict.status_code == 409


def test_disconnect_deletes_credentials(client, outbox):
    token, org, store_id = _make_store_with_credentials(client, outbox, "shopify", "disc-shop.myshopify.com")
    response = client.post(
        f"/api/v1/stores/{store_id}/disconnect?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert response.status_code == 200, response.text
    db = _db()
    assert db.query(StoreCredential).filter_by(store_id=uuid.UUID(store_id)).first() is None
    store = db.get(Store, uuid.UUID(store_id))
    assert store.status == "disconnected"
    assert store.deleted_at is not None
    db.close()


# --- webhooks ---


def _shopify_signature(raw: bytes, secret: str = "test-secret") -> str:
    digest = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).digest()
    return base64.b64encode(digest).decode("ascii")


def test_shopify_webhook_verified_stored_and_deduplicated(client, outbox, monkeypatch):
    from app import config as config_module

    monkeypatch.setattr(config_module.settings, "shopify_api_secret", "test-secret")
    token, org, store_id = _make_store_with_credentials(client, outbox, "shopify", "hook-shop.myshopify.com")
    raw = json.dumps({"id": 111, "title": "Test Widget"}).encode("utf-8")
    headers = {
        **auth_headers(token),
        "X-Shopify-Hmac-Sha256": _shopify_signature(raw),
        "X-Shopify-Topic": "products/update",
        "X-Shopify-Webhook-Id": "wh-1",
        "X-Shopify-Shop-Domain": "hook-shop.myshopify.com",
    }
    first = client.post(
        "/api/v1/webhooks/shopify", content=raw, headers={**headers, "Content-Type": "application/json"}
    )
    assert first.status_code == 200, first.text
    assert first.json()["data"]["duplicate"] is False
    second = client.post(
        "/api/v1/webhooks/shopify", content=raw, headers={**headers, "Content-Type": "application/json"}
    )
    assert second.status_code == 200
    assert second.json()["data"]["duplicate"] is True


def test_shopify_webhook_bad_signature_rejected(client, outbox, monkeypatch):
    from app import config as config_module

    monkeypatch.setattr(config_module.settings, "shopify_api_secret", "test-secret")
    _token, _org, _store_id = _make_store_with_credentials(client, outbox, "shopify", "badhook.myshopify.com")
    raw = b'{"id": 1}'
    response = client.post(
        "/api/v1/webhooks/shopify",
        content=raw,
        headers={
            "X-Shopify-Hmac-Sha256": "bad",
            "X-Shopify-Topic": "products/update",
            "X-Shopify-Webhook-Id": "wh-9",
            "Content-Type": "application/json",
        },
    )
    assert response.status_code == 401


def test_amazon_webhook_returns_404(client):
    response = client.post("/api/v1/webhooks/amazon", content=b"{}", headers={"Content-Type": "application/json"})
    assert response.status_code == 404


def test_ebay_challenge_response(client, monkeypatch):
    from app import config as config_module

    monkeypatch.setattr(config_module.settings, "ebay_webhook_verification_token", "verify-token")
    response = client.get("/api/v1/webhooks/ebay?challenge_code=abc123")
    assert response.status_code == 200
    expected = hashlib.sha256(b"abc123verify-token").hexdigest()
    assert response.json()["challengeResponse"] == expected


# --- CSV import and suppliers ---


def _supplier_setup(client, outbox):
    suffix = uuid.uuid4().hex[:8]
    _user, token, _refresh = register_user(client, outbox, email=f"sup-{suffix}@example.com")
    org = make_org(client, token, "Supplier Org")
    created = client.post(
        f"/api/v1/suppliers?organization_id={org['id']}",
        json={"name": "Acme Wholesale", "website": "https://acme.example.com"},
        headers=auth_headers(token),
    )
    assert created.status_code == 201, created.text
    return token, org, created.json()["data"]["id"]


def test_supplier_csv_import_partial_with_bad_row(client, outbox):
    token, org, supplier_id = _supplier_setup(client, outbox)
    csv_text = (
        "supplier_product_id,name,sku,gtin,price,currency_code,stock_quantity,shipping_estimate_days\n"
        "SUP-1,Widget A,WID-001,1234567890123,12.50,USD,10,3\n"
        "SUP-2,Widget B,WID-002,,9.99,USD,0,5\n"
        "SUP-3,Widget C,,,not-a-price,USD,4,2\n"
    )
    response = client.post(
        f"/api/v1/suppliers/{supplier_id}/import?organization_id={org['id']}",
        data={"import_type": "supplier_catalog"},
        files={"file": ("catalog.csv", csv_text.encode("utf-8"), "text/csv")},
        headers=auth_headers(token),
    )
    assert response.status_code == 201, response.text
    data = response.json()["data"]
    assert data["rows_total"] == 3
    assert data["rows_succeeded"] == 2
    assert data["rows_failed"] == 1
    assert data["status"] == "partial"
    products = client.get(
        f"/api/v1/suppliers/{supplier_id}/products?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert products.status_code == 200
    assert len(products.json()["data"]) == 2
    first = [row for row in products.json()["data"] if row["supplier_product_id"] == "SUP-1"][0]
    assert first["price_minor"] == 1250
    assert first["stock_quantity"] == 10


def test_supplier_price_and_availability_imports(client, outbox):
    token, org, supplier_id = _supplier_setup(client, outbox)
    catalog = "supplier_product_id,name,sku,price,currency_code,stock_quantity\nSUP-1,Widget A,WID-001,12.50,USD,10\n"
    client.post(
        f"/api/v1/suppliers/{supplier_id}/import?organization_id={org['id']}",
        data={"import_type": "supplier_catalog"},
        files={"file": ("catalog.csv", catalog.encode("utf-8"), "text/csv")},
        headers=auth_headers(token),
    )
    prices = "supplier_product_id,price,currency_code\nSUP-1,11.00,USD\n"
    response = client.post(
        f"/api/v1/suppliers/{supplier_id}/import?organization_id={org['id']}",
        data={"import_type": "supplier_prices"},
        files={"file": ("prices.csv", prices.encode("utf-8"), "text/csv")},
        headers=auth_headers(token),
    )
    assert response.status_code == 201
    assert response.json()["data"]["rows_succeeded"] == 1
    products = client.get(
        f"/api/v1/suppliers/{supplier_id}/products?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert products.json()["data"][0]["price_minor"] == 1100
    availability = "supplier_product_id,in_stock,quantity\nSUP-1,false,0\n"
    response = client.post(
        f"/api/v1/suppliers/{supplier_id}/import?organization_id={org['id']}",
        data={"import_type": "supplier_availability"},
        files={"file": ("availability.csv", availability.encode("utf-8"), "text/csv")},
        headers=auth_headers(token),
    )
    assert response.status_code == 201
    products = client.get(
        f"/api/v1/suppliers/{supplier_id}/products?organization_id={org['id']}", headers=auth_headers(token)
    )
    assert products.json()["data"][0]["stock_quantity"] == 0


def test_csv_validation_rejects_bad_rows():
    rows = parse_csv_text("supplier_product_id,name,price\nSUP-1,Widget,abc\nSUP-2,,10.00\n")
    errors = validate_rows("supplier_catalog", rows)
    assert len(errors) == 2
    assert "Row 2" in errors[0]
    assert "Row 3" in errors[1]


def test_supplier_matching_rules():
    assert match_supplier_product(
        product_gtin="123",
        product_sku="A",
        product_name="Widget",
        supplier_gtin="123",
        supplier_sku="B",
        supplier_name="Other",
    ) == ("gtin", 1.0)
    assert match_supplier_product(
        product_gtin=None,
        product_sku="A",
        product_name="Widget",
        supplier_gtin=None,
        supplier_sku="a",
        supplier_name="Other",
    ) == ("sku", 0.9)
    assert match_supplier_product(
        product_gtin=None,
        product_sku=None,
        product_name="Red Widget!",
        supplier_gtin=None,
        supplier_sku=None,
        supplier_name="red widget",
    ) == ("title", 0.7)
    assert (
        match_supplier_product(
            product_gtin=None,
            product_sku=None,
            product_name="Red Widget",
            supplier_gtin=None,
            supplier_sku=None,
            supplier_name="Blue Widget",
        )
        is None
    )


def test_supplier_compare_sorted_by_price(client, outbox):
    token, org, supplier_id = _supplier_setup(client, outbox)
    # Create a product through a Shopify sync, then map two suppliers to it.
    _t, _o, store_id = _make_store_with_credentials(client, outbox, "shopify", "cmp-shop.myshopify.com")
    transport = FakeTransport({"products.json": (200, SHOPIFY_PRODUCTS), "orders.json": (200, SHOPIFY_ORDERS)})
    db = _db()
    store = db.get(Store, uuid.UUID(store_id))
    run_sync(db, store, "products", transport=transport)
    from app.models import Product

    product = db.query(Product).filter_by(organization_id=store.organization_id).first()
    product_id = str(product.id)
    org_id = str(store.organization_id)
    db.close()
    # The supplier belongs to a different org in _supplier_setup, so
    # mapping across orgs must not work. Create the supplier in the
    # sync org instead, through the API with the sync org token.
    # (The first supplier is used only to prove cross org isolation.)
    other_org_products = client.get(f"/api/v1/suppliers?organization_id={org_id}", headers=auth_headers(_t))
    assert other_org_products.status_code == 200
    assert other_org_products.json()["data"] == []
    db = _db()
    supplier = Supplier(organization_id=uuid.UUID(org_id), name="Sync Org Supplier", status="active")
    db.add(supplier)
    db.commit()
    supplier_id2 = str(supplier.id)
    db.add(
        SupplierProduct(
            organization_id=uuid.UUID(org_id),
            supplier_id=supplier.id,
            supplier_product_id="SUP-A",
            name="Test Widget",
            sku="WID-001",
            gtin="1234567890123",
            price_minor=1500,
            currency_code="USD",
            stock_quantity=5,
        )
    )
    db.add(
        SupplierProduct(
            organization_id=uuid.UUID(org_id),
            supplier_id=supplier.id,
            supplier_product_id="SUP-B",
            name="Test Widget",
            sku="WID-001",
            gtin="1234567890123",
            price_minor=1200,
            currency_code="USD",
            stock_quantity=5,
        )
    )
    db.commit()
    db.close()
    for supplier_product_id in ("SUP-A", "SUP-B"):
        response = client.post(
            f"/api/v1/suppliers/{supplier_id2}/map?organization_id={org_id}",
            json={"product_id": product_id, "supplier_product_id": supplier_product_id, "match_type": "manual"},
            headers=auth_headers(_t),
        )
        assert response.status_code == 201, response.text
    compared = client.get(
        f"/api/v1/suppliers/compare?organization_id={org_id}&product_id={product_id}", headers=auth_headers(_t)
    )
    assert compared.status_code == 200
    rows = compared.json()["data"]
    assert len(rows) == 2
    assert rows[0]["supplier_product_id"] == "SUP-B"
    assert rows[0]["price_minor"] == 1200
    assert rows[1]["supplier_product_id"] == "SUP-A"


def test_products_endpoint_shows_synced_data(client, outbox):
    token, org, store_id = _make_store_with_credentials(client, outbox, "shopify", "prod-shop.myshopify.com")
    transport = FakeTransport({"products.json": (200, SHOPIFY_PRODUCTS), "orders.json": (200, SHOPIFY_ORDERS)})
    db = _db()
    store = db.get(Store, uuid.UUID(store_id))
    run_sync(db, store, "products", transport=transport)
    db.close()
    response = client.get(f"/api/v1/products?organization_id={org['id']}", headers=auth_headers(token))
    assert response.status_code == 200
    names = [row["name"] for row in response.json()["data"]]
    assert "Test Widget" in names
    assert "Second Widget" in names
    listings = client.get(f"/api/v1/listings?organization_id={org['id']}", headers=auth_headers(token))
    assert listings.status_code == 200
    assert listings.json()["data"] == []
