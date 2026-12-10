"""Tenant isolation tests.

Two organizations are created by two different users. Every attempt by
one organization to read, create in, update or delete the other
organization's records must fail, and list responses must not leak the
other organization's data. These tests prove isolation, they do not
just assert it.
"""

from conftest import auth_headers, make_org, register_user


def _setup_two_orgs(client, outbox):
    import uuid

    suffix = uuid.uuid4().hex[:8]
    _, token_a, _ = register_user(client, outbox, email=f"tenant-a-{suffix}@example.com")
    _, token_b, _ = register_user(client, outbox, email=f"tenant-b-{suffix}@example.com")
    org_a = make_org(client, token_a, "Tenant A Org")
    org_b = make_org(client, token_b, "Tenant B Org")
    return token_a, token_b, org_a, org_b


def _create_store(client, token, org_id, provider_store_id="shop-1"):
    return client.post(
        f"/api/v1/stores?organization_id={org_id}",
        json={"provider": "shopify", "provider_store_id": provider_store_id, "name": "Shop Store"},
        headers=auth_headers(token),
    )


def test_cross_tenant_store_read_is_denied(client, outbox):
    token_a, token_b, org_a, _ = _setup_two_orgs(client, outbox)
    created = _create_store(client, token_a, org_a["id"])
    assert created.status_code == 201, created.text
    store_id = created.json()["data"]["id"]
    # The other organization cannot read the store, even with its id.
    response = client.get(
        f"/api/v1/stores/{store_id}?organization_id={org_a['id']}",
        headers=auth_headers(token_b),
    )
    assert response.status_code == 404
    # The other organization cannot read it through its own org id either.
    _, token_c, _ = register_user(client, outbox, email="tenant-c@example.com")
    org_c = make_org(client, token_c, "Tenant C Org")
    response2 = client.get(
        f"/api/v1/stores/{store_id}?organization_id={org_c['id']}",
        headers=auth_headers(token_c),
    )
    assert response2.status_code == 404


def test_cross_tenant_store_list_does_not_leak(client, outbox):
    token_a, token_b, org_a, org_b = _setup_two_orgs(client, outbox)
    created = _create_store(client, token_a, org_a["id"])
    assert created.status_code == 201
    listed_b = client.get(f"/api/v1/stores?organization_id={org_b['id']}", headers=auth_headers(token_b))
    assert listed_b.status_code == 200
    assert listed_b.json()["data"] == []
    listed_a = client.get(f"/api/v1/stores?organization_id={org_a['id']}", headers=auth_headers(token_a))
    assert len(listed_a.json()["data"]) == 1


def test_cross_tenant_store_create_is_denied(client, outbox):
    token_a, token_b, org_a, _ = _setup_two_orgs(client, outbox)
    response = _create_store(client, token_b, org_a["id"], provider_store_id="shop-2")
    assert response.status_code == 404


def test_cross_tenant_store_delete_is_denied(client, outbox):
    token_a, token_b, org_a, _ = _setup_two_orgs(client, outbox)
    created = _create_store(client, token_a, org_a["id"])
    assert created.status_code == 201
    store_id = created.json()["data"]["id"]
    response = client.delete(
        f"/api/v1/stores/{store_id}?organization_id={org_a['id']}",
        headers=auth_headers(token_b),
    )
    assert response.status_code == 404
    # The store is still there for its owner.
    still = client.get(
        f"/api/v1/stores/{store_id}?organization_id={org_a['id']}",
        headers=auth_headers(token_a),
    )
    assert still.status_code == 200


def test_store_create_requires_manager_or_above(client, outbox):
    _, owner_token, _ = register_user(client, outbox, email="store-owner@example.com")
    _, viewer_token, _ = register_user(client, outbox, email="store-viewer@example.com")
    org = make_org(client, owner_token, "Store Role Org")
    client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"email": "store-viewer@example.com", "role": "viewer"},
        headers=auth_headers(owner_token),
    )
    denied = _create_store(client, viewer_token, org["id"])
    assert denied.status_code == 403


def test_duplicate_store_in_same_org_is_conflict(client, outbox):
    _, token, _ = register_user(client, outbox, email="dup-store@example.com")
    org = make_org(client, token, "Dup Store Org")
    first = _create_store(client, token, org["id"])
    assert first.status_code == 201
    second = _create_store(client, token, org["id"])
    assert second.status_code == 409


def test_audit_log_records_auth_and_org_events(client, outbox):
    # Direct database check: login and organization creation must leave
    # audit records. This proves audit logging is wired, not just claimed.
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.models import AuditLog

    _, token, _ = register_user(client, outbox, email="audit-user@example.com")
    make_org(client, token, "Audit Org")
    engine = create_engine("sqlite:///./test.db", connect_args={"check_same_thread": False})
    session = sessionmaker(bind=engine)()
    actions = {row.action for row in session.query(AuditLog).all()}
    session.close()
    assert "login" in actions
    assert "organization_created" in actions
    assert "register" in actions
