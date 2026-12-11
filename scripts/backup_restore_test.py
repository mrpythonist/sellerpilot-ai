"""Local backup and restore test for SellerPilot AI (v1.5).

Creates a fresh SQLite database from the models, seeds one
organization with a store, a product, an order, and an invoice, takes
a backup by copying the database file, simulates loss by deleting
the live file, restores from the backup copy, and verifies the row
counts match. When a live PostgreSQL server and pg_dump are
available, the same flow runs against PostgreSQL with pg_dump and
psql restore; otherwise that part is recorded as skipped, not
claimed.

Usage (from apps/api):
    .venv/bin/python ../../scripts/backup_restore_test.py [--out results.json]

A live production backup does not exist. This test proves the
procedure works locally only.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "api"))

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.database import Base  # noqa: E402
from app.models import Invoice, Order, Organization, Product, Store, User  # noqa: E402


def _seed_counts(engine) -> dict:
    session = sessionmaker(bind=engine)()
    user = User(email="backup@example.com", password_hash="x", full_name="Backup Tester")
    session.add(user)
    session.flush()
    org = Organization(name="Backup Org", slug=f"backup-org-{uuid.uuid4().hex[:8]}", owner_user_id=user.id)
    session.add(org)
    session.flush()
    store = Store(
        organization_id=org.id,
        provider="shopify",
        provider_store_id="backup-store-1",
        name="Backup Shop",
        status="disconnected",
    )
    session.add(store)
    session.flush()
    product = Product(organization_id=org.id, name="Backup Widget", sku="BACKUP-1", status="active")
    session.add(product)
    order = Order(
        organization_id=org.id, store_id=store.id, provider_order_id="BK-PROV-1", order_number="BK-1", status="pending"
    )
    session.add(order)
    invoice = Invoice(
        organization_id=org.id,
        number="INV-BK-1",
        status="paid",
        amount_due_minor=0,
        amount_paid_minor=0,
        provider_mode="stub",
    )
    session.add(invoice)
    session.commit()
    counts = {
        "organizations": session.query(Organization).count(),
        "stores": session.query(Store).count(),
        "products": session.query(Product).count(),
        "orders": session.query(Order).count(),
        "invoices": session.query(Invoice).count(),
    }
    session.close()
    return counts


def _read_counts(engine) -> dict:
    session = sessionmaker(bind=engine)()
    counts = {
        "organizations": session.query(Organization).count(),
        "stores": session.query(Store).count(),
        "products": session.query(Product).count(),
        "orders": session.query(Order).count(),
        "invoices": session.query(Invoice).count(),
    }
    session.close()
    return counts


def _sqlite_flow(tmpdir: Path) -> dict:
    live = tmpdir / "live.db"
    backup = tmpdir / "live-backup.db"
    engine = create_engine(f"sqlite:///{live}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    before = _seed_counts(engine)
    engine.dispose()
    shutil.copyfile(live, backup)
    # Simulate loss: the live file is gone.
    live.unlink()
    assert not live.exists()
    # Restore: copy the backup back and verify.
    shutil.copyfile(backup, live)
    engine = create_engine(f"sqlite:///{live}", connect_args={"check_same_thread": False})
    after = _read_counts(engine)
    engine.dispose()
    return {
        "database": "sqlite",
        "counts_before_backup": before,
        "counts_after_restore": after,
        "match": before == after,
        "backup_file_bytes": backup.stat().st_size,
    }


def _postgres_flow() -> dict:
    if shutil.which("pg_dump") is None or shutil.which("psql") is None:
        return {"database": "postgresql", "status": "skipped", "reason": "pg_dump or psql is not installed on this VM."}
    # Connect as the current OS user over the local socket (peer
    # auth). That user needs a matching superuser role in PostgreSQL;
    # on this VM the root role was created for the test. Without it
    # the flow is skipped with the psql error as the reason.
    import getpass

    db_user = getpass.getuser()
    url = f"postgresql+psycopg://{db_user}@/sellerpilot_backup_test?host=/var/run/postgresql"
    try:
        subprocess.run(
            ["psql", "postgres", "-c", "DROP DATABASE IF EXISTS sellerpilot_backup_test"],
            check=True,
            capture_output=True,
            timeout=30,
        )
        subprocess.run(
            ["psql", "postgres", "-c", "CREATE DATABASE sellerpilot_backup_test"],
            check=True,
            capture_output=True,
            timeout=30,
        )
    except Exception as exc:
        return {"database": "postgresql", "status": "skipped", "reason": f"Could not create the test database: {exc}"}
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    before = _seed_counts(engine)
    engine.dispose()
    dump_path = Path(tempfile.mkdtemp(prefix="sellerpilot-pg-")) / "backup.sql"
    dumped = subprocess.run(
        ["pg_dump", "-d", "sellerpilot_backup_test", "-f", str(dump_path)],
        capture_output=True,
        timeout=120,
    )
    if dumped.returncode != 0:
        return {"database": "postgresql", "status": "failed", "reason": dumped.stderr.decode()[-500:]}
    subprocess.run(
        ["psql", "postgres", "-c", "DROP DATABASE sellerpilot_backup_test"],
        check=True,
        capture_output=True,
        timeout=30,
    )
    subprocess.run(
        ["psql", "postgres", "-c", "CREATE DATABASE sellerpilot_backup_test"],
        check=True,
        capture_output=True,
        timeout=30,
    )
    restored = subprocess.run(
        ["psql", "-d", "sellerpilot_backup_test", "-f", str(dump_path)],
        capture_output=True,
        timeout=120,
    )
    if restored.returncode != 0:
        return {"database": "postgresql", "status": "failed", "reason": restored.stderr.decode()[-500:]}
    engine = create_engine(url)
    after = _read_counts(engine)
    engine.dispose()
    dump_bytes = dump_path.stat().st_size
    # Clean up the scratch database: the test must not leave a
    # database behind on the server it ran against.
    subprocess.run(
        ["psql", "postgres", "-c", "DROP DATABASE IF EXISTS sellerpilot_backup_test"],
        check=True, capture_output=True, timeout=30,
    )
    shutil.rmtree(dump_path.parent, ignore_errors=True)
    return {
        "database": "postgresql",
        "status": "restored",
        "counts_before_backup": before,
        "counts_after_restore": after,
        "match": before == after,
        "backup_file_bytes": dump_bytes,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=None)
    args = parser.parse_args()
    tmpdir = Path(tempfile.mkdtemp(prefix="sellerpilot-backup-"))
    try:
        results = {"sqlite": _sqlite_flow(tmpdir), "postgresql": _postgres_flow()}
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    print(json.dumps(results, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=2))
        print(f"Results written to {args.out}")


if __name__ == "__main__":
    main()
