"""Audit logging.

Audit records are append only and are never edited or deleted through
the API. Every record carries organization id where relevant, user id,
action, resource type and id, result, and IP address.
"""

from sqlalchemy.orm import Session

from .logging_config import get_logger
from .models import AuditLog

logger = get_logger(__name__)


def write_audit(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None,
    result: str,
    organization_id=None,
    user_id=None,
    details: dict | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    record = AuditLog(
        organization_id=organization_id,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        result=result,
        details_json=details or {},
        ip_address=ip_address,
    )
    db.add(record)
    logger.info("audit", extra={"action": action, "result": result})
    return record
