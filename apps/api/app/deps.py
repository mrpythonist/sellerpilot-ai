"""Request dependencies: authentication, membership and role checks.

The organization is always taken from the authenticated session and
membership, never from a client supplied id as the authority. A user can
only act inside organizations they belong to. Every tenant scoped query
in the routers goes through get_membership, which also sets the
PostgreSQL row level security context for the request.
"""

import uuid

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from .database import get_db
from .models import Organization, OrganizationMembership, User
from .rls import set_org_context
from .security import decode_access_token

ROLE_ORDER = {"viewer": 1, "operator": 2, "manager": 3, "admin": 4, "owner": 5}


def _unauthorized(detail: str = "Missing or invalid token.") -> HTTPException:
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def get_current_user(
    request: Request,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise _unauthorized()
    payload = decode_access_token(authorization[7:])
    if payload is None:
        raise _unauthorized()
    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError):
        raise _unauthorized()
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized()
    request.state.user_id = str(user.id)
    return user


def get_membership(
    organization_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrganizationMembership:
    """Load the caller's membership for an organization, or deny access.

    A missing membership returns 404, not 403, so the response does not
    reveal whether the organization exists to someone outside it.
    """
    membership = db.query(OrganizationMembership).filter_by(organization_id=organization_id, user_id=user.id).first()
    if membership is None:
        raise HTTPException(status_code=404, detail="Organization not found.")
    set_org_context(db, str(organization_id))
    return membership


def require_role(*roles: str):
    def checker(membership: OrganizationMembership = Depends(get_membership)) -> OrganizationMembership:
        if membership.role not in roles:
            raise HTTPException(status_code=403, detail="This role cannot do that.")
        return membership

    return checker


def require_min_role(min_role: str):
    def checker(membership: OrganizationMembership = Depends(get_membership)) -> OrganizationMembership:
        if ROLE_ORDER.get(membership.role, 0) < ROLE_ORDER.get(min_role, 99):
            raise HTTPException(status_code=403, detail="This role cannot do that.")
        return membership

    return checker


def get_organization(
    organization_id: uuid.UUID,
    membership: OrganizationMembership = Depends(get_membership),
    db: Session = Depends(get_db),
) -> Organization:
    org = db.get(Organization, organization_id)
    if org is None or org.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Organization not found.")
    return org


def client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None
