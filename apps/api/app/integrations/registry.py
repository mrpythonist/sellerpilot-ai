"""Integration capability registry (v0.4).

The registry is stored in the integration_capabilities table, seeded
by migration 0002. These helpers read it. A capability is marked
supported only when verified by a local test that needs no external
account, or by a live test account. Stub tests alone do not earn
supported; live marketplace operations stay unverified until a real
test account confirms them.
"""

from sqlalchemy.orm import Session

from ..models import IntegrationCapability

SUPPORT_STATUSES = ("supported", "partial", "not_supported", "unverified")


def list_capabilities(db: Session, provider: str | None = None) -> list[IntegrationCapability]:
    query = db.query(IntegrationCapability).order_by(IntegrationCapability.provider, IntegrationCapability.operation)
    if provider:
        query = query.filter_by(provider=provider)
    return query.all()


def capability_status(db: Session, provider: str, operation: str) -> str:
    record = db.query(IntegrationCapability).filter_by(provider=provider, operation=operation).first()
    if record is None:
        return "unverified"
    return record.support_status


def mark_verified(db: Session, provider: str, operation: str, *, verified_by: str) -> IntegrationCapability | None:
    """Mark one capability as supported after live verification.

    This is called only when a real test account has confirmed the
    operation. It is never called from a stub test.
    """
    from ..database import utcnow

    record = db.query(IntegrationCapability).filter_by(provider=provider, operation=operation).first()
    if record is None:
        return None
    record.support_status = "supported"
    record.verified_at = utcnow()
    record.verified_by = verified_by
    db.commit()
    return record
