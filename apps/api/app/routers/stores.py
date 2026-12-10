"""Store ownership endpoints for v0.3.

A store record belongs to exactly one organization, and every operation
checks membership and store ownership. OAuth connection, token storage
and synchronisation are v0.4 and v0.5 work, so a store created here has
status disconnected until it is connected through the integration flow
in a later version. Creating a store record is not a connection.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..audit import write_audit
from ..billing.service import PlanLimitExceeded, enforce_limit, record_usage
from ..database import get_db
from ..deps import client_ip, get_organization, require_min_role
from ..models import STORE_PROVIDERS, Organization, OrganizationMembership, Store
from ..schemas import StoreIn, StoreOut

router = APIRouter(prefix="/api/v1/stores", tags=["stores"])


def _store_out(store: Store) -> StoreOut:
    return StoreOut(
        id=store.id,
        organization_id=store.organization_id,
        provider=store.provider,
        provider_store_id=store.provider_store_id,
        name=store.name,
        url=store.url,
        currency_code=store.currency_code,
        status=store.status,
        last_synced_at=store.last_synced_at,
        created_at=store.created_at,
    )


def _get_store_scoped(store_id: uuid.UUID, org: Organization, db: Session) -> Store:
    store = db.query(Store).filter_by(id=store_id, organization_id=org.id, deleted_at=None).first()
    if store is None:
        raise HTTPException(status_code=404, detail="Store not found.")
    return store


@router.get("")
def list_stores(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    stores = db.query(Store).filter_by(organization_id=org.id, deleted_at=None).order_by(Store.created_at).all()
    return {"data": [_store_out(store) for store in stores]}


@router.post("", status_code=201)
def create_store(
    payload: StoreIn,
    request: Request,
    organization_id: uuid.UUID | None = None,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    if payload.provider not in STORE_PROVIDERS:
        raise HTTPException(status_code=400, detail="Provider is not valid.")
    existing = (
        db.query(Store)
        .filter_by(
            organization_id=org.id,
            provider=payload.provider,
            provider_store_id=payload.provider_store_id,
            deleted_at=None,
        )
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=409, detail="A store with that provider id already exists in this organization."
        )
    try:
        enforce_limit(db, org, "stores")
    except PlanLimitExceeded as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    store = Store(
        organization_id=org.id,
        provider=payload.provider,
        provider_store_id=payload.provider_store_id,
        name=payload.name,
        url=payload.url,
        currency_code=payload.currency_code.upper(),
        status="disconnected",
    )
    db.add(store)
    record_usage(db, org, "stores", 1)
    write_audit(
        db,
        action="store_created",
        resource_type="store",
        resource_id=str(store.id),
        result="success",
        organization_id=org.id,
        user_id=membership.user_id,
        ip_address=client_ip(request),
    )
    db.commit()
    return {"data": _store_out(store)}


@router.get("/{store_id}")
def get_store(
    store_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    store = _get_store_scoped(store_id, org, db)
    return {"data": _store_out(store)}


@router.delete("/{store_id}")
def disconnect_store(
    store_id: uuid.UUID,
    organization_id: uuid.UUID,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    db: Session = Depends(get_db),
):
    from datetime import datetime, timezone

    from ..models import StoreCredential

    store = _get_store_scoped(store_id, org, db)
    # Disconnecting a store deletes its stored OAuth tokens. The
    # provider revoke call is best effort in the disconnect flow in
    # v0.5; local credential deletion is the guarantee.
    db.query(StoreCredential).filter_by(store_id=store.id).delete()
    store.deleted_at = datetime.now(timezone.utc)
    store.status = "disconnected"
    write_audit(
        db,
        action="store_disconnected",
        resource_type="store",
        resource_id=str(store.id),
        result="success",
        organization_id=org.id,
        user_id=membership.user_id,
        ip_address=client_ip(request),
    )
    db.commit()
    return {"data": {"disconnected": True}}
