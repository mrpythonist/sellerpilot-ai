"""Test setup.

Tests run against a fresh SQLite file database per test session, created
from the SQLAlchemy models. The Alembic migration is tested separately
against SQLite in test_migrations.py. No real Postgres, Redis, mail or
marketplace service is used in the unit and API tests; the dev outbox
file is used to retrieve verification and reset tokens.
"""

import json
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ["DATABASE_URL"] = "sqlite:///./test.db"
os.environ["REDIS_URL"] = ""
os.environ["EMAIL_PROVIDER"] = "dev"
os.environ["SECRET_KEY"] = "test-secret-key-for-tests-only"
os.environ["TOKEN_ENCRYPTION_KEY"] = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh4="

# Capability seed, loaded from migration 0002 so tests see the same
# registry the database would have after migrating.
import importlib.util as _importlib_util

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Agent, IntegrationCapability, Plan  # noqa: E402

_MIGRATION_PATH = Path(__file__).resolve().parent.parent / "alembic" / "versions" / "0002_integrations.py"
_migration_spec = _importlib_util.spec_from_file_location("migration_0002", _MIGRATION_PATH)
_migration_module = _importlib_util.module_from_spec(_migration_spec)
_migration_spec.loader.exec_module(_migration_module)
CAPABILITIES_SEED = _migration_module.CAPABILITIES

# Agent seed, loaded from migration 0004 so tests see the same
# registry the database would have after migrating.
_MIGRATION_0004_PATH = Path(__file__).resolve().parent.parent / "alembic" / "versions" / "0004_agents.py"
_migration_0004_spec = _importlib_util.spec_from_file_location("migration_0004", _MIGRATION_0004_PATH)
_migration_0004_module = _importlib_util.module_from_spec(_migration_0004_spec)
_migration_0004_spec.loader.exec_module(_migration_0004_module)
AGENTS_SEED = _migration_0004_module.AGENT_SEED
AGENTS_DEFAULT_PERMISSIONS = _migration_0004_module.DEFAULT_PERMISSIONS

TEST_DB = Path(__file__).resolve().parent.parent / "test.db"
OUTBOX = Path(__file__).resolve().parent.parent / ".dev-outbox.jsonl"

PLANS = {
    "starter": {"stores": 1, "agent_executions_per_month": 100},
    "growth": {"stores": 3, "agent_executions_per_month": 1000},
    "professional": {"stores": 10, "agent_executions_per_month": 5000},
    "enterprise": {"stores": -1, "agent_executions_per_month": -1},
}


@pytest.fixture(scope="session", autouse=True)
def _setup_db():
    if TEST_DB.exists():
        TEST_DB.unlink()
    engine = create_engine("sqlite:///./test.db", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    for name, limits in PLANS.items():
        session.add(Plan(name=name, description=f"{name} plan", limits_json=limits))
    for provider, version, operation, status, notes in CAPABILITIES_SEED:
        session.add(
            IntegrationCapability(
                provider=provider,
                provider_version=version,
                operation=operation,
                support_status=status,
                notes=notes,
            )
        )
    for name, description in AGENTS_SEED:
        session.add(
            Agent(
                name=name,
                version="1.0.0",
                description=description,
                default_permission=AGENTS_DEFAULT_PERMISSIONS[name],
                config_schema_json={
                    "enabled": True,
                    "permission_level": AGENTS_DEFAULT_PERMISSIONS[name],
                    "schedule": None,
                    "model": "stub",
                    "token_budget": 10000,
                    "timeout_seconds": 300,
                    "retry_limit": 2,
                },
            )
        )
    session.commit()
    session.close()
    yield
    if TEST_DB.exists():
        TEST_DB.unlink()


@pytest.fixture()
def client():
    engine = create_engine("sqlite:///./test.db", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def outbox():
    if OUTBOX.exists():
        OUTBOX.unlink()
    yield OUTBOX
    if OUTBOX.exists():
        OUTBOX.unlink()


def last_token(outbox_path: Path, to_email: str) -> str:
    records = [json.loads(line) for line in outbox_path.read_text().splitlines() if line.strip()]
    matches = [r for r in records if r["to"] == to_email]
    assert matches, f"no mail found for {to_email}"
    return matches[-1]["token"]


def register_user(
    client, outbox_path, email="seller@example.com", password="a-strong-password-123", full_name="Example Seller"
):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": full_name},
    )
    assert response.status_code == 201, response.text
    token = last_token(outbox_path, email)
    verify = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert verify.status_code == 200, verify.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    data = login.json()["data"]
    return data["user"], data["access_token"], data["refresh_token"]


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def make_org(client, token: str, name="Acme Store"):
    response = client.post("/api/v1/organizations", json={"name": name}, headers=auth_headers(token))
    assert response.status_code == 201, response.text
    return response.json()["data"]
