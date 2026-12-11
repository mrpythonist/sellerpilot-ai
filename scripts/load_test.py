"""Local load and stress test for SellerPilot AI (v1.5).

Runs against the FastAPI app in-process through TestClient with a
fresh SQLite database, using real HTTP requests through the stack
(middleware, auth, database). It is a local single-node measurement,
not a production capacity claim: the VM is small, the database is
SQLite, and no production host, load balancer, or managed database
exists. The numbers it prints are the numbers it measured, with the
scale tested stated next to them.

Usage (from apps/api):
    .venv/bin/python ../../scripts/load_test.py [--out results.json]

The script registers one user, creates one organization, then hammers
GET /health, GET /health/ready, GET /api/v1/organizations, and
GET /api/v1/launch/metrics at increasing concurrency. The stress
phase raises concurrency until the error rate passes 5 percent or
p95 latency passes 2 seconds, then stops and reports the breaking
point.
"""

import argparse
import json
import os
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite:///./loadtest.db"
os.environ["REDIS_URL"] = ""
os.environ["EMAIL_PROVIDER"] = "dev"
os.environ["SECRET_KEY"] = "load-test-secret-key-for-tests-only"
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


def _setup(tmpdir: Path):
    db_path = tmpdir / "loadtest.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    for name, limits in PLANS.items():
        session.add(Plan(name=name, description=f"{name} plan", limits_json=limits))
    session.commit()
    session.close()
    return engine


def _percentile(values, pct):
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(len(ordered) * pct / 100))
    return round(ordered[index] * 1000, 1)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class _LiveServer:
    """A uvicorn server started as a subprocess on a scratch SQLite DB.

    The server process gets DATABASE_URL pointing at the same tmpdir
    database the setup step created, so no other database file is
    touched. The process is terminated when the context exits.
    """

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.port = _free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.proc = None

    def __enter__(self):
        api_dir = Path(__file__).resolve().parent.parent / "apps" / "api"
        env = dict(os.environ)
        env["DATABASE_URL"] = f"sqlite:///{self.db_path}"
        env["REDIS_URL"] = ""
        env["EMAIL_PROVIDER"] = "dev"
        env["SECRET_KEY"] = "load-test-secret-key-for-tests-only"
        env["TOKEN_ENCRYPTION_KEY"] = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh4="
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app",
             "--host", "127.0.0.1", "--port", str(self.port), "--workers", "1"],
            cwd=str(api_dir),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        import httpx

        # trust_env=False: loopback traffic must never go through the
        # egress proxy, and this VM's NO_PROXY list contains a bracketed
        # IPv6 entry that httpx fails to parse (InvalidURL on '[::1]').
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                response = httpx.get(f"{self.base_url}/health", timeout=2, trust_env=False)
                if response.status_code == 200:
                    return self
            except Exception:
                pass
            if self.proc.poll() is not None:
                raise RuntimeError(f"uvicorn exited early with code {self.proc.returncode}")
            time.sleep(0.5)
        raise RuntimeError("uvicorn did not become healthy within 60 seconds")

    def __exit__(self, *exc):
        if self.proc is not None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=15)
        return False


def _run_phase(get_ok, endpoints, concurrency, requests_per_endpoint):
    """One load phase: each endpoint is hit requests_per_endpoint
    times at the given concurrency. Returns timings and errors."""
    latencies = []
    errors = 0
    total = 0
    lock = threading.Lock()

    def hit(endpoint):
        nonlocal errors, total
        start = time.monotonic()
        try:
            ok = get_ok(endpoint)
        except Exception:
            ok = False
        elapsed = time.monotonic() - start
        with lock:
            latencies.append(elapsed)
            total += 1
            if not ok:
                errors += 1

    jobs = [endpoint for endpoint in endpoints for _ in range(requests_per_endpoint)]
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        list(pool.map(hit, jobs))
    wall = time.monotonic() - started
    return {
        "concurrency": concurrency,
        "requests": total,
        "errors": errors,
        "error_rate": round(errors / total, 4) if total else None,
        "wall_seconds": round(wall, 2),
        "requests_per_second": round(total / wall, 1) if wall else None,
        "latency_ms": {
            "mean": round(statistics.mean(latencies) * 1000, 1) if latencies else None,
            "p50": _percentile(latencies, 50),
            "p95": _percentile(latencies, 95),
            "p99": _percentile(latencies, 99),
            "max": round(max(latencies) * 1000, 1) if latencies else None,
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=None)
    parser.add_argument("--live", action="store_true",
                        help="Start uvicorn on a scratch SQLite database and "
                             "drive it over real HTTP instead of TestClient.")
    args = parser.parse_args()

    tmpdir = Path(tempfile.mkdtemp(prefix="sellerpilot-load-"))
    db_path = tmpdir / "loadtest.db"
    engine = _setup(tmpdir)
    outbox = Path(__file__).resolve().parent.parent / "apps" / "api" / ".dev-outbox.jsonl"
    if outbox.exists():
        outbox.unlink()
    base_endpoints = ["/health", "/health/ready", "/api/v1/organizations"]
    try:
        if args.live:
            import httpx

            with _LiveServer(db_path) as server:
                setup = httpx.Client(base_url=server.base_url, timeout=30, trust_env=False)
                local = threading.local()

                def live_get_ok(endpoint):
                    client = getattr(local, "client", None)
                    if client is None:
                        client = httpx.Client(
                            base_url=server.base_url, timeout=30, trust_env=False,
                            headers={"Authorization": setup.headers.get("Authorization", "")},
                        )
                        local.client = client
                    return client.get(endpoint).status_code < 500

                # Register flow first, then attach the token to the
                # per-thread clients through the shared setup client.
                results = _drive_with_auth(setup, live_get_ok, base_endpoints,
                                           "local single-node VM, live uvicorn (1 worker), "
                                           "fresh SQLite database, real HTTP over loopback")
                setup.close()
        else:
            testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

            def override_get_db():
                db = testing_session()
                try:
                    yield db
                finally:
                    db.close()

            app.dependency_overrides[get_db] = override_get_db
            try:
                with TestClient(app) as client:
                    def test_get_ok(endpoint):
                        return client.get(endpoint).status_code < 500

                    results = _drive_with_auth(client, test_get_ok, base_endpoints,
                                               "local single-node VM, in-process TestClient, "
                                               "fresh SQLite database")
            finally:
                app.dependency_overrides.clear()
    finally:
        engine.dispose()
        if outbox.exists():
            outbox.unlink()
        shutil.rmtree(tmpdir, ignore_errors=True)
    print(json.dumps(results, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=2))
        print(f"Results written to {args.out}")


def _drive_with_auth(client, get_ok, base_endpoints, env_label):
    """Run the register/login/org setup, then hand the auth token to
    the load-phase getter before driving the phases."""
    import json as _json

    outbox = Path(__file__).resolve().parent.parent / "apps" / "api" / ".dev-outbox.jsonl"
    register = client.post(
        "/api/v1/auth/register",
        json={"email": "load@example.com", "password": "a-strong-password-123", "full_name": "Load Tester"},
    )
    assert register.status_code == 201, register.text
    records = [_json.loads(line) for line in outbox.read_text().splitlines() if line.strip()]
    token = records[-1]["token"]
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "load@example.com", "password": "a-strong-password-123"},
    )
    assert login.status_code == 200, login.text
    access = login.json()["data"]["access_token"]
    org = client.post(
        "/api/v1/organizations",
        json={"name": "Load Org"},
        headers={"Authorization": f"Bearer {access}"},
    )
    assert org.status_code == 201, org.text
    org_id = org.json()["data"]["id"]

    client.headers["Authorization"] = f"Bearer {access}"
    endpoints = base_endpoints + [f"/api/v1/launch/organizations/{org_id}/metrics"]
    results = {
        "environment": env_label,
        "endpoints": endpoints,
        "phases": [],
        "stress": None,
    }
    for concurrency in (1, 5, 10, 20):
        phase = _run_phase(get_ok, endpoints, concurrency, 25)
        results["phases"].append(phase)
        print(f"concurrency {concurrency}: {phase['requests']} requests, "
              f"{phase['errors']} errors, p95 {phase['latency_ms']['p95']} ms, "
              f"{phase['requests_per_second']} req/s")
    breaking = None
    for concurrency in (30, 50, 80):
        phase = _run_phase(get_ok, endpoints, concurrency, 25)
        results["phases"].append(phase)
        print(f"stress concurrency {concurrency}: {phase['requests']} requests, "
              f"{phase['errors']} errors, p95 {phase['latency_ms']['p95']} ms, "
              f"{phase['requests_per_second']} req/s")
        p95 = phase["latency_ms"]["p95"] or 0
        if phase["error_rate"] > 0.05 or p95 > 2000:
            breaking = {
                "concurrency": concurrency,
                "error_rate": phase["error_rate"],
                "p95_ms": p95,
                "note": "First concurrency level where the error rate passed 5 percent or p95 passed 2000 ms.",
            }
            break
    results["stress"] = breaking or {
        "concurrency": None,
        "note": "No breaking point found up to concurrency 80 with 25 requests per endpoint. This is a local SQLite result, not a production capacity claim.",
    }
    return results


if __name__ == "__main__":
    main()
