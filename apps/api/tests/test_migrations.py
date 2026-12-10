"""Migration test: the Alembic initial migration applies cleanly to a
fresh SQLite database and downgrades cleanly. This does not prove a
live Postgres migration; that is recorded as unverified in
PROJECT_STATUS.md because no Postgres server is available on this VM.
"""

import os
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

from alembic import command
from alembic.config import Config


def test_migration_upgrade_and_downgrade(tmp_path):
    db_path = tmp_path / "migration-test.db"
    url = f"sqlite:///{db_path}"
    os.environ["DATABASE_URL"] = url
    alembic_cfg = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(alembic_cfg, "head")
    engine = create_engine(url)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    for expected in (
        "users",
        "organizations",
        "organization_memberships",
        "email_verification_tokens",
        "password_reset_tokens",
        "refresh_tokens",
        "stores",
        "plans",
        "audit_logs",
    ):
        assert expected in tables, f"missing table {expected}"
    with engine.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM plans")).scalar_one()
        assert count == 4
        names = {row[0] for row in conn.execute(text("SELECT name FROM plans"))}
        assert names == {"starter", "growth", "professional", "enterprise"}
    command.downgrade(alembic_cfg, "base")
    inspector = inspect(engine)
    assert "users" not in set(inspector.get_table_names())
