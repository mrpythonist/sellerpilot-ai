from conftest import auth_headers, make_org, register_user


def test_create_and_list_organizations(client, outbox):
    _, token, _ = register_user(client, outbox, email="org-owner@example.com")
    org = make_org(client, token, "Acme Store")
    assert org["role"] == "owner"
    assert org["slug"].startswith("acme-store-")
    listed = client.get("/api/v1/organizations", headers=auth_headers(token))
    assert listed.status_code == 200
    assert len(listed.json()["data"]) == 1
    assert listed.json()["data"][0]["id"] == org["id"]


def test_update_organization_requires_admin(client, outbox):
    _, owner_token, _ = register_user(client, outbox, email="org-admin-owner@example.com")
    _, viewer_token, _ = register_user(client, outbox, email="org-viewer@example.com")
    org = make_org(client, owner_token, "Admin Test Org")
    # Invite the second user as viewer.
    invite = client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"email": "org-viewer@example.com", "role": "viewer"},
        headers=auth_headers(owner_token),
    )
    assert invite.status_code == 201, invite.text
    denied = client.patch(
        f"/api/v1/organizations/{org['id']}",
        json={"name": "Renamed"},
        headers=auth_headers(viewer_token),
    )
    assert denied.status_code == 403
    allowed = client.patch(
        f"/api/v1/organizations/{org['id']}",
        json={"name": "Renamed Org"},
        headers=auth_headers(owner_token),
    )
    assert allowed.status_code == 200
    assert allowed.json()["data"]["name"] == "Renamed Org"


def test_invite_change_role_and_remove_member(client, outbox):
    _, owner_token, _ = register_user(client, outbox, email="member-owner@example.com")
    _, member_token, _ = register_user(client, outbox, email="member-user@example.com")
    org = make_org(client, owner_token, "Member Org")
    member_user = client.get("/api/v1/auth/me", headers=auth_headers(member_token)).json()["data"]
    invite = client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"email": "member-user@example.com", "role": "operator"},
        headers=auth_headers(owner_token),
    )
    assert invite.status_code == 201
    members = client.get(f"/api/v1/organizations/{org['id']}/members", headers=auth_headers(owner_token))
    assert members.status_code == 200
    assert len(members.json()["data"]) == 2
    changed = client.patch(
        f"/api/v1/organizations/{org['id']}/members/{member_user['id']}",
        json={"role": "manager"},
        headers=auth_headers(owner_token),
    )
    assert changed.status_code == 200
    assert changed.json()["data"]["role"] == "manager"
    removed = client.delete(
        f"/api/v1/organizations/{org['id']}/members/{member_user['id']}",
        headers=auth_headers(owner_token),
    )
    assert removed.status_code == 200
    members_after = client.get(f"/api/v1/organizations/{org['id']}/members", headers=auth_headers(owner_token))
    assert len(members_after.json()["data"]) == 1


def test_invite_unknown_user_is_not_found(client, outbox):
    _, owner_token, _ = register_user(client, outbox, email="invite-owner@example.com")
    org = make_org(client, owner_token, "Invite Org")
    response = client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"email": "ghost@example.com", "role": "viewer"},
        headers=auth_headers(owner_token),
    )
    assert response.status_code == 404


def test_invite_invalid_role_is_rejected(client, outbox):
    _, owner_token, _ = register_user(client, outbox, email="role-owner@example.com")
    _, other_token, _ = register_user(client, outbox, email="role-other@example.com")
    org = make_org(client, owner_token, "Role Org")
    response = client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"email": "role-other@example.com", "role": "superuser"},
        headers=auth_headers(owner_token),
    )
    assert response.status_code == 400


def test_last_owner_cannot_be_removed_or_demoted(client, outbox):
    _, owner_token, _ = register_user(client, outbox, email="last-owner@example.com")
    org = make_org(client, owner_token, "Last Owner Org")
    owner = client.get("/api/v1/auth/me", headers=auth_headers(owner_token)).json()["data"]
    removed = client.delete(
        f"/api/v1/organizations/{org['id']}/members/{owner['id']}",
        headers=auth_headers(owner_token),
    )
    assert removed.status_code == 400
    demoted = client.patch(
        f"/api/v1/organizations/{org['id']}/members/{owner['id']}",
        json={"role": "viewer"},
        headers=auth_headers(owner_token),
    )
    assert demoted.status_code == 400


def test_non_member_cannot_read_organization(client, outbox):
    _, owner_token, _ = register_user(client, outbox, email="private-owner@example.com")
    _, outsider_token, _ = register_user(client, outbox, email="outsider@example.com")
    org = make_org(client, owner_token, "Private Org")
    response = client.get(f"/api/v1/organizations/{org['id']}", headers=auth_headers(outsider_token))
    assert response.status_code == 404
    members = client.get(f"/api/v1/organizations/{org['id']}/members", headers=auth_headers(outsider_token))
    assert members.status_code == 404
    listed = client.get("/api/v1/organizations", headers=auth_headers(outsider_token))
    assert listed.json()["data"] == []
