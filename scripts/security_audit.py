"""Security self-audit for SellerPilot AI (v1.5).

This is a SELF-AUDIT in code and tests. It is not a penetration
test, and it must never be described as one. It checks the controls
that can be checked without a live environment:

- Security headers on responses.
- Authentication required (401 without a token, 401 with a bad token).
- Cross-tenant access returns 404, not data.
- Login rate limiting (5 failures, then 429).
- OAuth state: valid, tampered, wrong provider, expired, garbage.
- Token encryption key configured.
- No live secret key committed in the repository (grep for known
  live-key prefixes in tracked source files).
- Tenant isolation on the new enterprise tables (covered by the
  pytest suite; this script checks the endpoint behaviour live).

Usage (from apps/api):
    .venv/bin/python ../../scripts/security_audit.py [--out results.json]

Findings are listed with severity. A finding is a fact to record,
not a pass or fail on its own; the audit document states what was
checked, what was found, and what remains open.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite:///./securityaudit.db"
os.environ["REDIS_URL"] = ""
os.environ["EMAIL_PROVIDER"] = "dev"
os.environ["SECRET_KEY"] = "security-audit-secret-key-for-tests-only"
os.environ["TOKEN_ENCRYPTION_KEY"] = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh4="

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "api"))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Plan  # noqa: E402

PLANS = {
    "starter": {"stores": 1, "agent_executions_per_month": 100},
    "growth": {"stores": 3, "agent_executions_per_month": 1000},
    "professional": {"stores": 10, "agent_executions_per_month": 5000},
    "enterprise": {"stores": -1, "agent_executions_per_month": -1},
}

LIVE_KEY_PATTERNS = (
    re.compile(r"sk_live_[A-Za-z0-9]{10,}"),
    re.compile(r"rk_live_[A-Za-z0-9]{10,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"xoxb-[0-9A-Za-z-]{10,}"),
)


def _check(name, passed, detail=""):
    return {"check": name, "passed": bool(passed), "detail": detail}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=None)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parent.parent
    tmpdir = Path(tempfile.mkdtemp(prefix="sellerpilot-audit-"))
    db_path = tmpdir / "securityaudit.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    for name, limits in PLANS.items():
        session.add(Plan(name=name, description=f"{name} plan", limits_json=limits))
    session.commit()
    session.close()
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    def override_get_db():
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    outbox = repo / "apps" / "api" / ".dev-outbox.jsonl"
    if outbox.exists():
        outbox.unlink()
    findings = []
    checks = []
    with TestClient(app) as client:
        # Security headers.
        response = client.get("/")
        checks.append(
            _check(
                "security_headers",
                response.headers.get("x-content-type-options") == "nosniff"
                and response.headers.get("x-frame-options") == "DENY",
                f"content-type-options={response.headers.get('x-content-type-options')}, "
                f"frame-options={response.headers.get('x-frame-options')}, "
                f"response-time-ms={response.headers.get('x-response-time-ms')}",
            )
        )
        # Auth required.
        no_token = client.get("/api/v1/organizations")
        checks.append(_check("auth_required_no_token", no_token.status_code == 401, f"status={no_token.status_code}"))
        bad_token = client.get("/api/v1/organizations", headers={"Authorization": "Bearer nope"})
        checks.append(
            _check("auth_required_bad_token", bad_token.status_code == 401, f"status={bad_token.status_code}")
        )

        def register(email):
            import json as _json

            created = client.post(
                "/api/v1/auth/register",
                json={"email": email, "password": "a-strong-password-123", "full_name": "Audit User"},
            )
            assert created.status_code == 201, created.text
            records = [_json.loads(line) for line in outbox.read_text().splitlines() if line.strip()]
            token = [r for r in records if r["to"] == email][-1]["token"]
            assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
            login = client.post("/api/v1/auth/login", json={"email": email, "password": "a-strong-password-123"})
            assert login.status_code == 200, login.text
            return login.json()["data"]["access_token"]

        token_a = register("audit-a@example.com")
        token_b = register("audit-b@example.com")
        org_a = client.post(
            "/api/v1/organizations",
            json={"name": "Audit Org A"},
            headers={"Authorization": f"Bearer {token_a}"},
        ).json()["data"]
        # Cross-tenant access returns 404.
        cross = client.get(
            f"/api/v1/organizations/{org_a['id']}/teams",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        checks.append(
            _check("tenant_isolation_enterprise_teams", cross.status_code == 404, f"status={cross.status_code}")
        )
        cross2 = client.get(
            f"/api/v1/organizations/{org_a['id']}/readiness",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        checks.append(_check("tenant_isolation_readiness", cross2.status_code == 404, f"status={cross2.status_code}"))
        # Login rate limiting: 5 bad attempts, then 429.
        statuses = []
        for _ in range(7):
            attempt = client.post(
                "/api/v1/auth/login",
                json={"email": "audit-a@example.com", "password": "wrong-password-123"},
            )
            statuses.append(attempt.status_code)
        checks.append(
            _check(
                "login_rate_limiting",
                429 in statuses,
                f"attempt statuses={statuses}",
            )
        )
        # Oversized body rejected.
        big = client.post(
            "/api/v1/auth/register", content="x" * 1_000_001, headers={"Content-Type": "application/json"}
        )
        checks.append(_check("oversized_body_rejected", big.status_code == 413, f"status={big.status_code}"))

    # OAuth state checks (unit level, no HTTP).
    from app.integrations.oauth import create_oauth_state, verify_oauth_state  # noqa: E402
    import base64 as _b64  # noqa: E402
    import hashlib as _hashlib  # noqa: E402
    import hmac as _hmac  # noqa: E402
    import json as _json2  # noqa: E402
    import time as _time  # noqa: E402

    from app.integrations.oauth import _sign  # noqa: E402

    org_id = str(uuid.uuid4())
    state = create_oauth_state(provider="shopify", organization_id=org_id, store_id="s1")
    checks.append(_check("oauth_state_valid", verify_oauth_state(state, provider="shopify") is not None))
    checks.append(_check("oauth_state_tampered", verify_oauth_state(state[:-2] + "00", provider="shopify") is None))
    checks.append(_check("oauth_state_wrong_provider", verify_oauth_state(state, provider="ebay") is None))
    raw = _json2.dumps(
        {
            "provider": "shopify",
            "organization_id": org_id,
            "store_id": "s1",
            "nonce": "n",
            "exp": int(_time.time()) - 60,
        },
        sort_keys=True,
    ).encode()
    expired = f"{_b64.urlsafe_b64encode(raw).decode().rstrip('=')}.{_sign(raw)}"
    checks.append(_check("oauth_state_expired", verify_oauth_state(expired, provider="shopify") is None))
    checks.append(_check("oauth_state_garbage", verify_oauth_state("garbage", provider="shopify") is None))

    # Token encryption key configured.
    from app.config import settings  # noqa: E402

    checks.append(
        _check(
            "token_encryption_key_configured",
            bool(settings.token_encryption_key),
            "Key is set in the environment for this run; no value is printed.",
        )
    )
    # No live keys in tracked source.
    tracked = (
        subprocess.run(["git", "-C", str(repo), "ls-files"], capture_output=True, text=True).stdout.splitlines()
        if (repo / ".git").exists()
        else []
    )
    hits = []
    if tracked:
        for rel in tracked:
            path = repo / rel
            if path.is_file() and path.suffix in (".py", ".ts", ".tsx", ".js", ".md", ".yml", ".yaml", ".json"):
                try:
                    text = path.read_text(errors="ignore")
                except OSError:
                    continue
                for pattern in LIVE_KEY_PATTERNS:
                    if pattern.search(text):
                        hits.append(rel)
                        break
    else:
        # No git checkout in the working copy: scan the source tree.
        for path in list((repo / "apps").rglob("*.py")) + list((repo / "apps").rglob("*.ts")):
            if ".venv" in str(path):
                continue
            try:
                text = path.read_text(errors="ignore")
            except OSError:
                continue
            for pattern in LIVE_KEY_PATTERNS:
                if pattern.search(text):
                    hits.append(str(path.relative_to(repo)))
                    break
    checks.append(_check("no_live_keys_in_source", not hits, f"files with live-key patterns: {hits or 'none'}"))
    if hits:
        findings.append({"severity": "critical", "finding": f"Live-key patterns found in source: {hits}"})
    # Known open items that no code check can close.
    findings.extend(
        [
            {
                "severity": "info",
                "finding": "This is a self-audit, not a penetration test. No external tester has reviewed the code.",
            },
            {
                "severity": "info",
                "finding": "In-memory LangGraph checkpointer and in-memory rate limiting remain; a restart loses checkpoints and rate-limit state.",
            },
            {
                "severity": "info",
                "finding": "Tokens are stored in localStorage on the frontend (pre-existing, all phases).",
            },
            {
                "severity": "info",
                "finding": "The test secret key used in this run is short; production requires a long random SECRET_KEY.",
            },
        ]
    )
    app.dependency_overrides.clear()
    if outbox.exists():
        outbox.unlink()
    passed = sum(1 for c in checks if c["passed"])
    results = {
        "audit": "SellerPilot AI v1.5 security self-audit (not a penetration test)",
        "checks_run": len(checks),
        "checks_passed": passed,
        "checks_failed": len(checks) - passed,
        "checks": checks,
        "findings": findings,
    }
    print(json.dumps(results, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=2))
        print(f"Results written to {args.out}")


if __name__ == "__main__":
    main()
