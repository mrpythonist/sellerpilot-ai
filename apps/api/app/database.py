"""Database setup.

PostgreSQL is the system of record. Tests use SQLite by overriding
DATABASE_URL. Every business query must include organization_id; the
helpers in app/deps.py enforce that, and the application checks are the
primary tenant isolation control. PostgreSQL row level security is an
additional defence in depth layer, enabled in the initial migration for
the tenant scoped tables, using the app.organization_id session setting
(see app/rls.py). It is not relied on alone.
"""

import uuid
from contextvars import ContextVar
from datetime import datetime, timezone

from sqlalchemy import DateTime, create_engine
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.types import CHAR, TypeDecorator

from .config import settings

# Current organization id for the request being served, used to set the
# PostgreSQL session variable for row level security. Empty means no
# organization context (system operations such as registration).
request_org_id_var: ContextVar[str] = ContextVar("request_org_id", default="")


class GUID(TypeDecorator):
    """UUID that works on PostgreSQL and on SQLite (tests)."""

    impl = CHAR
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_UUID(as_uuid=True))
        return dialect.type_descriptor(CHAR(36))

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if dialect.name == "postgresql":
            return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
        return str(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


def new_uuid() -> uuid.UUID:
    return uuid.uuid4()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_aware(value: datetime | None) -> datetime | None:
    """Return a timezone aware datetime.

    SQLite stores datetimes without timezone information, so values read
    back from a SQLite test database are naive. PostgreSQL returns aware
    values. Normalise here so expiry comparisons work on both.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


class Base(DeclarativeBase):
    pass


def _connect_args():
    if settings.database_url.startswith("sqlite"):
        return {"check_same_thread": False}
    return {}


engine = create_engine(settings.database_url, connect_args=_connect_args(), pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        # Default RLS context is 'system' (system operations such as
        # registration). Organization scoped dependencies override this
        # with the organization id for the rest of the request.
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            from sqlalchemy import text

            db.execute(text("SELECT set_config('app.organization_id', 'system', true)"))
        yield db
    finally:
        db.close()


def utc_datetime():
    return DateTime(timezone=True)
