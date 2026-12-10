def test_health_liveness(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_readiness_reports_database(client):
    response = client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["database"] == "ok"
    assert body["status"] == "ready"
    # Redis is not configured in tests, so the field must say so honestly.
    assert body["redis"] == "not_configured"


def test_root_reports_version(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["data"]["name"] == "SellerPilot AI"
