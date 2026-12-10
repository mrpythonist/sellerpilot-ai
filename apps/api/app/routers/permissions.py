"""Permission and Policy Engine endpoints (v1.0).

Permissions are per agent, store, and action, with the most
restrictive setting applying. The emergency stop blocks every
agent action for the organization until it is released. Plan
limits and usage quotas are not enforced here; billing and usage
metering are v1.2 work.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..agents.registry import get_agent
from ..database import get_db, utcnow
from ..deps import get_current_user, get_organization, require_min_role
from ..models import EmergencyStop, Organization, OrganizationMembership, Permission, User
from ..schemas import EmergencyStopIn, PermissionUpdateIn

router = APIRouter(prefix="/api/v1", tags=["permissions"])

PERMISSION_LEVELS = ("observe", "recommend", "draft", "approve", "execute")
ACTION_TYPES = (
    "listing_publish",
    "message_send",
    "refund",
    "cancellation",
    "purchase",
    "price_change",
    "supplier_switch",
    "listing_draft",
    "message_draft",
    "recommend",
    "observe",
    "other",
)


def _permission_out(permission: Permission) -> dict:
    return {
        "id": str(permission.id),
        "agent_id": permission.agent_id,
        "store_id": str(permission.store_id) if permission.store_id else None,
        "action_type": permission.action_type,
        "permission_level": permission.permission_level,
        "requires_approval": permission.requires_approval,
        "spending_limit_minor": permission.spending_limit_minor,
        "created_at": permission.created_at.isoformat(),
        "updated_at": permission.updated_at.isoformat(),
    }


@router.get("/permissions")
def list_permissions(
    organization_id: uuid.UUID,
    agent_id: str | None = None,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    query = db.query(Permission).filter_by(organization_id=org.id)
    if agent_id:
        query = query.filter_by(agent_id=agent_id)
    rows = query.order_by(Permission.agent_id, Permission.action_type).all()
    return {"data": [_permission_out(row) for row in rows]}


@router.patch("/permissions")
def upsert_permission(
    payload: PermissionUpdateIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    if get_agent(payload.agent_id) is None:
        raise HTTPException(status_code=404, detail="Agent not found.")
    if payload.action_type not in ACTION_TYPES:
        raise HTTPException(status_code=400, detail="Action type is not valid.")
    if payload.permission_level not in PERMISSION_LEVELS:
        raise HTTPException(status_code=400, detail="Permission level is not valid.")
    permission = (
        db.query(Permission)
        .filter_by(
            organization_id=org.id,
            agent_id=payload.agent_id,
            store_id=payload.store_id,
            action_type=payload.action_type,
        )
        .first()
    )
    if permission is None:
        permission = Permission(
            organization_id=org.id,
            agent_id=payload.agent_id,
            store_id=payload.store_id,
            action_type=payload.action_type,
            permission_level=payload.permission_level,
            requires_approval=payload.requires_approval,
            spending_limit_minor=payload.spending_limit_minor,
        )
        db.add(permission)
    else:
        permission.permission_level = payload.permission_level
        permission.requires_approval = payload.requires_approval
        permission.spending_limit_minor = payload.spending_limit_minor
    db.commit()
    db.refresh(permission)
    return {"data": _permission_out(permission)}


@router.get("/permissions/emergency-stop")
def get_emergency_stop(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    row = (
        db.query(EmergencyStop)
        .filter_by(organization_id=org.id, active=True)
        .order_by(EmergencyStop.activated_at.desc())
        .first()
    )
    return {
        "data": {
            "active": row is not None,
            "reason": row.reason if row else None,
            "activated_by_user_id": str(row.activated_by_user_id) if row and row.activated_by_user_id else None,
            "activated_at": row.activated_at.isoformat() if row else None,
        }
    }


@router.post("/permissions/emergency-stop", status_code=201)
def activate_emergency_stop(
    payload: EmergencyStopIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing = (
        db.query(EmergencyStop)
        .filter_by(organization_id=org.id, active=True)
        .order_by(EmergencyStop.activated_at.desc())
        .first()
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="Emergency stop is already active.")
    row = EmergencyStop(
        organization_id=org.id,
        active=True,
        reason=payload.reason,
        activated_by_user_id=user.id,
        activated_at=utcnow(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "data": {
            "active": True,
            "reason": row.reason,
            "activated_by_user_id": str(row.activated_by_user_id),
            "activated_at": row.activated_at.isoformat(),
        }
    }


@router.post("/permissions/emergency-stop/release")
def release_emergency_stop(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    row = (
        db.query(EmergencyStop)
        .filter_by(organization_id=org.id, active=True)
        .order_by(EmergencyStop.activated_at.desc())
        .first()
    )
    if row is None:
        raise HTTPException(status_code=409, detail="Emergency stop is not active.")
    row.active = False
    db.commit()
    return {"data": {"active": False}}
