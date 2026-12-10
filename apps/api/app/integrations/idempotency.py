"""Idempotency keys for outbound actions and sync runs.

A retry with the same key and the same request returns the stored
result instead of repeating the action. A retry with the same key
and a different request is a conflict (409). Keys are scoped to the
organization and expire after 24 hours.
"""

import hashlib
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ..database import utcnow
from ..models import IdempotencyKey


def request_hash(payload: dict) -> str:
    """Stable hash of a request payload, for same-key comparisons."""
    canonical = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def find_existing(db: Session, organization_id, key: str, payload: dict) -> tuple[str, dict | int | None]:
    """Return ("hit", stored response), ("conflict", None), or ("miss", None)."""
    record = db.query(IdempotencyKey).filter_by(organization_id=organization_id, key=key).first()
    if record is None:
        return "miss", None
    if record.expires_at and record.expires_at.replace(tzinfo=timezone.utc) < utcnow():
        db.delete(record)
        db.commit()
        return "miss", None
    if record.request_hash != request_hash(payload):
        return "conflict", None
    return "hit", {"response": record.response_json, "status_code": record.status_code}


def store_result(
    db: Session, organization_id, key: str, endpoint: str, payload: dict, response: dict, status_code: int
) -> IdempotencyKey:
    record = IdempotencyKey(
        organization_id=organization_id,
        key=key,
        endpoint=endpoint,
        request_hash=request_hash(payload),
        response_json=response,
        status_code=status_code,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
    )
    db.add(record)
    db.commit()
    return record


def new_idempotency_key() -> str:
    import secrets

    return secrets.token_urlsafe(24)
