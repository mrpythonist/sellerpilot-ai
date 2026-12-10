from conftest import auth_headers, last_token, register_user


def test_register_requires_verification_before_login(client, outbox):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "new@example.com", "password": "a-strong-password-123", "full_name": "New Seller"},
    )
    assert response.status_code == 201
    assert response.json()["data"]["email_verified"] is False
    login = client.post("/api/v1/auth/login", json={"email": "new@example.com", "password": "a-strong-password-123"})
    assert login.status_code == 403
    assert "verify" in login.json()["error"]["message"].lower()


def test_register_rejects_short_password(client, outbox):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "short@example.com", "password": "short", "full_name": "Short"},
    )
    assert response.status_code in (400, 422)


def test_register_rejects_common_password(client, outbox):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "common@example.com", "password": "password1234", "full_name": "Common"},
    )
    assert response.status_code == 400


def test_register_rejects_duplicate_email(client, outbox):
    register_user(client, outbox, email="dup@example.com")
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "dup@example.com", "password": "a-strong-password-123", "full_name": "Dup"},
    )
    assert response.status_code == 409


def test_verify_email_token_is_single_use(client, outbox):
    client.post(
        "/api/v1/auth/register",
        json={"email": "once@example.com", "password": "a-strong-password-123", "full_name": "Once"},
    )
    token = last_token(outbox, "once@example.com")
    first = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert first.status_code == 200
    second = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert second.status_code == 400


def test_login_wrong_password_is_unauthorized(client, outbox):
    register_user(client, outbox, email="wrong@example.com")
    response = client.post("/api/v1/auth/login", json={"email": "wrong@example.com", "password": "wrong-password-123"})
    assert response.status_code == 401


def test_login_rate_limit_after_repeated_failures(client, outbox):
    register_user(client, outbox, email="ratelimit@example.com")
    for _ in range(5):
        client.post("/api/v1/auth/login", json={"email": "ratelimit@example.com", "password": "wrong-password-123"})
    response = client.post(
        "/api/v1/auth/login", json={"email": "ratelimit@example.com", "password": "wrong-password-123"}
    )
    assert response.status_code == 429


def test_refresh_rotates_and_old_token_is_revoked(client, outbox):
    _, _, refresh = register_user(client, outbox, email="rotate@example.com")
    first = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert first.status_code == 200
    new_refresh = first.json()["data"]["refresh_token"]
    assert new_refresh != refresh
    reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert reuse.status_code == 401
    second = client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
    assert second.status_code == 200


def test_logout_revokes_refresh_token(client, outbox):
    _, _, refresh = register_user(client, outbox, email="logout@example.com")
    response = client.post("/api/v1/auth/logout", json={"refresh_token": refresh})
    assert response.status_code == 200
    reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert reuse.status_code == 401


def test_me_requires_token(client):
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401


def test_me_and_profile_update(client, outbox):
    user, token, _ = register_user(client, outbox, email="me@example.com")
    response = client.get("/api/v1/auth/me", headers=auth_headers(token))
    assert response.status_code == 200
    assert response.json()["data"]["email"] == "me@example.com"
    updated = client.patch("/api/v1/auth/me", json={"full_name": "Renamed Seller"}, headers=auth_headers(token))
    assert updated.status_code == 200
    assert updated.json()["data"]["full_name"] == "Renamed Seller"


def test_password_reset_flow_and_old_password_stops_working(client, outbox):
    register_user(client, outbox, email="reset@example.com", password="a-strong-password-123")
    response = client.post("/api/v1/auth/request-password-reset", json={"email": "reset@example.com"})
    assert response.status_code == 200
    token = last_token(outbox, "reset@example.com")
    reset = client.post(
        "/api/v1/auth/reset-password", json={"token": token, "new_password": "a-new-strong-password-456"}
    )
    assert reset.status_code == 200
    old_login = client.post(
        "/api/v1/auth/login", json={"email": "reset@example.com", "password": "a-strong-password-123"}
    )
    assert old_login.status_code == 401
    new_login = client.post(
        "/api/v1/auth/login", json={"email": "reset@example.com", "password": "a-new-strong-password-456"}
    )
    assert new_login.status_code == 200
    reuse = client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "another-strong-pass-789"})
    assert reuse.status_code == 400


def test_password_reset_does_not_reveal_unknown_email(client, outbox):
    response = client.post("/api/v1/auth/request-password-reset", json={"email": "nobody@example.com"})
    assert response.status_code == 200
    assert "If an account exists" in response.json()["data"]["message"]


def test_invalid_verification_token_is_rejected(client, outbox):
    response = client.post("/api/v1/auth/verify-email", json={"token": "not-a-real-token"})
    assert response.status_code == 400
