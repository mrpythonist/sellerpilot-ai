"""Organization and membership endpoints.

The creator of an organization becomes its owner. Roles are owner,
admin, manager, operator, viewer, in that order of privilege. Only
owner and admin can change members and roles. The last owner cannot be
removed or demoted. Every membership change is audit logged.
"""

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..audit import write_audit
from ..database import get_db
from ..deps import client_ip, get_current_user, get_membership, get_organization, require_min_role
from ..models import Organization, OrganizationMembership, User
from ..schemas import MemberInviteIn, MemberOut, MemberRoleIn, OrganizationIn, OrganizationOut, OrganizationUpdateIn

router = APIRouter(prefix="/api/v1/organizations", tags=["organizations"])

ROLE_VALUES = ("owner", "admin", "manager", "operator", "viewer")


def _slug(name: str, organization_id: uuid.UUID) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "organization"
    return f"{base}-{str(organization_id)[:8]}"


def _org_out(org: Organization, role: str | None = None) -> OrganizationOut:
    return OrganizationOut(
        id=org.id,
        name=org.name,
        slug=org.slug,
        timezone=org.timezone,
        currency_code=org.currency_code,
        role=role,
        created_at=org.created_at,
    )


@router.post("", status_code=201)
def create_organization(
    payload: OrganizationIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = Organization(
        name=payload.name,
        timezone=payload.timezone,
        currency_code=payload.currency_code.upper(),
        owner_user_id=user.id,
        slug="pending",
    )
    db.add(org)
    db.flush()
    org.slug = _slug(payload.name, org.id)
    membership = OrganizationMembership(
        organization_id=org.id, user_id=user.id, role="owner", invited_by_user_id=user.id
    )
    db.add(membership)
    write_audit(
        db,
        action="organization_created",
        resource_type="organization",
        resource_id=str(org.id),
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
    )
    db.commit()
    return {"data": _org_out(org, role="owner")}


@router.get("")
def list_organizations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Organization, OrganizationMembership)
        .join(OrganizationMembership, OrganizationMembership.organization_id == Organization.id)
        .filter(OrganizationMembership.user_id == user.id, Organization.deleted_at.is_(None))
        .order_by(Organization.created_at)
        .all()
    )
    return {"data": [_org_out(org, role=membership.role) for org, membership in rows]}


@router.get("/{organization_id}")
def get_one_organization(
    org: Organization = Depends(get_organization), membership: OrganizationMembership = Depends(get_membership)
):
    return {"data": _org_out(org, role=membership.role)}


@router.patch("/{organization_id}")
def update_organization(
    payload: OrganizationUpdateIn,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    db: Session = Depends(get_db),
):
    if payload.name is not None:
        org.name = payload.name
    if payload.timezone is not None:
        org.timezone = payload.timezone
    if payload.currency_code is not None:
        org.currency_code = payload.currency_code.upper()
    write_audit(
        db,
        action="organization_updated",
        resource_type="organization",
        resource_id=str(org.id),
        result="success",
        organization_id=org.id,
        user_id=membership.user_id,
        ip_address=client_ip(request),
    )
    db.commit()
    return {"data": _org_out(org, role=membership.role)}


@router.get("/{organization_id}/members")
def list_members(org: Organization = Depends(get_organization), db: Session = Depends(get_db)):
    rows = (
        db.query(OrganizationMembership, User)
        .join(User, User.id == OrganizationMembership.user_id)
        .filter(OrganizationMembership.organization_id == org.id)
        .order_by(User.email)
        .all()
    )
    return {
        "data": [
            MemberOut(
                user_id=user.id,
                email=user.email,
                full_name=user.full_name,
                role=membership.role,
                joined_at=membership.joined_at,
            )
            for membership, user in rows
        ]
    }


@router.post("/{organization_id}/members", status_code=201)
def invite_member(
    payload: MemberInviteIn,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    db: Session = Depends(get_db),
):
    if payload.role not in ROLE_VALUES:
        raise HTTPException(status_code=400, detail="Role is not valid.")
    invited = db.query(User).filter_by(email=payload.email.lower()).first()
    if invited is None:
        raise HTTPException(status_code=404, detail="No user exists with that email address.")
    existing = db.query(OrganizationMembership).filter_by(organization_id=org.id, user_id=invited.id).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="That user is already a member of this organization.")
    new_membership = OrganizationMembership(
        organization_id=org.id, user_id=invited.id, role=payload.role, invited_by_user_id=membership.user_id
    )
    db.add(new_membership)
    write_audit(
        db,
        action="member_invited",
        resource_type="organization_membership",
        resource_id=str(invited.id),
        result="success",
        organization_id=org.id,
        user_id=membership.user_id,
        details={"invited_email": invited.email, "role": payload.role},
        ip_address=client_ip(request),
    )
    db.commit()
    return {
        "data": MemberOut(
            user_id=invited.id,
            email=invited.email,
            full_name=invited.full_name,
            role=payload.role,
            joined_at=new_membership.joined_at,
        )
    }


def _is_last_owner(db: Session, organization_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    owners = db.query(OrganizationMembership).filter_by(organization_id=organization_id, role="owner").all()
    return len(owners) == 1 and owners[0].user_id == user_id


@router.patch("/{organization_id}/members/{user_id}")
def change_member_role(
    user_id: uuid.UUID,
    payload: MemberRoleIn,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    db: Session = Depends(get_db),
):
    if payload.role not in ROLE_VALUES:
        raise HTTPException(status_code=400, detail="Role is not valid.")
    target = db.query(OrganizationMembership).filter_by(organization_id=org.id, user_id=user_id).first()
    if target is None:
        raise HTTPException(status_code=404, detail="Member not found.")
    if target.role == "owner" and payload.role != "owner" and _is_last_owner(db, org.id, user_id):
        raise HTTPException(status_code=400, detail="The last owner cannot be demoted.")
    if target.user_id == membership.user_id and payload.role != target.role and target.role == "owner":
        raise HTTPException(status_code=400, detail="An owner cannot demote themselves.")
    target.role = payload.role
    write_audit(
        db,
        action="member_role_changed",
        resource_type="organization_membership",
        resource_id=str(user_id),
        result="success",
        organization_id=org.id,
        user_id=membership.user_id,
        details={"role": payload.role},
        ip_address=client_ip(request),
    )
    db.commit()
    return {"data": {"user_id": str(user_id), "role": payload.role}}


@router.delete("/{organization_id}/members/{user_id}")
def remove_member(
    user_id: uuid.UUID,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    db: Session = Depends(get_db),
):
    target = db.query(OrganizationMembership).filter_by(organization_id=org.id, user_id=user_id).first()
    if target is None:
        raise HTTPException(status_code=404, detail="Member not found.")
    if target.role == "owner" and _is_last_owner(db, org.id, user_id):
        raise HTTPException(status_code=400, detail="The last owner cannot be removed.")
    db.delete(target)
    write_audit(
        db,
        action="member_removed",
        resource_type="organization_membership",
        resource_id=str(user_id),
        result="success",
        organization_id=org.id,
        user_id=membership.user_id,
        ip_address=client_ip(request),
    )
    db.commit()
    return {"data": {"removed": True}}
