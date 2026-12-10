"""PostgreSQL row level security helpers.

Row level security is defence in depth only. The application level
organization filter in every query is the primary control. These helpers
set the PostgreSQL session variable app.organization_id so the RLS
policies created in the initial migration can filter tenant scoped rows
when the database is PostgreSQL. On SQLite the statements are a no-op
because the function is only called when the dialect is PostgreSQL.
"""

from sqlalchemy import text
from sqlalchemy.orm import Session

SYSTEM_ORG = "system"


def set_org_context(db: Session, organization_id: str) -> None:
    """Set the RLS session variable for this transaction, Postgres only."""
    if db.bind is None:
        return
    dialect = db.bind.dialect.name
    if dialect != "postgresql":
        return
    db.execute(
        text("SELECT set_config('app.organization_id', :org_id, true)"),
        {"org_id": organization_id},
    )


def set_system_context(db: Session) -> None:
    set_org_context(db, SYSTEM_ORG)
