"""Integration endpoints (v0.4, v0.5, v0.6).

OAuth connect and callback, sync start and runs, diagnostics, and
the capability registry. Syncs run in the Celery worker; the API only
creates the run and enqueues the job. No token is ever returned in a
response. A provider whose OAuth app is not configured returns 409
with a clear message, not a broken authorization URL.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from ..audit import write_audit
from ..config import settings
from ..database import get_db
from ..deps import client_ip, get_organization, require_min_role
from ..integrations import idempotency as idem
from ..integrations.oauth import create_oauth_state, provider_configured, verify_oauth_state
from ..integrations.registry import list_capabilities
from ..integrations.sync import (
    create_sync_run,
    diagnostics,
    disconnect_store,
    get_adapter,
    log_call,
    save_tokens,
)
from ..models import Organization, OrganizationMembership, Store, SyncRun
from ..schemas import CapabilityOut, StoreConnectIn, SyncRunOut
from ..tasks import run_store_sync

router = APIRouter(prefix="/api/v1", tags=["integrations"])


def _sync_run_out(run: SyncRun) -> SyncRunOut:
    return SyncRunOut(
        id=run.id,
        organization_id=run.organization_id,
        store_id=run.store_id,
        sync_type=run.sync_type,
        status=run.status,
        started_at=run.started_at,
        finished_at=run.finished_at,
        records_processed=run.records_processed,
        records_created=run.records_created,
        records_updated=run.records_updated,
        records_failed=run.records_failed,
        error_code=run.error_code,
        error_message=run.error_message,
        created_at=run.created_at,
    )


def _get_store_scoped(store_id: uuid.UUID, org: Organization, db: Session) -> Store:
    store = db.query(Store).filter_by(id=store_id, organization_id=org.id, deleted_at=None).first()
    if store is None:
        raise HTTPException(status_code=404, detail="Store not found.")
    return store


@router.get("/integrations/capabilities")
def get_capabilities(
    provider: str | None = Query(default=None),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    rows = list_capabilities(db, provider)
    return {"data": [CapabilityOut.model_validate(row).model_dump(mode="json") for row in rows]}


@router.post("/stores/connect/{provider}")
def connect_store(
    provider: str,
    payload: StoreConnectIn,
    request: Request,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    if provider not in ("shopify", "ebay", "amazon"):
        raise HTTPException(status_code=400, detail="Provider is not valid.")
    store = _get_store_scoped(payload.store_id, org, db)
    if store.provider != provider:
        raise HTTPException(status_code=400, detail="Store provider does not match the requested provider.")
    if not provider_configured(provider):
        raise HTTPException(
            status_code=409,
            detail=(
                f"The {provider} OAuth app is not configured. "
                "Register the app and set its credentials in the environment first."
            ),
        )
    state = create_oauth_state(provider=provider, organization_id=str(org.id), store_id=str(store.id))
    adapter = get_adapter(provider)
    redirect_uri = {
        "shopify": settings.shopify_redirect_uri,
        "ebay": settings.ebay_redirect_uri,
        "amazon": settings.amazon_sp_api_redirect_uri,
    }[provider]
    url = adapter.authorization_url(state=state, redirect_uri=redirect_uri, shop=store.provider_store_id)
    return {"data": {"provider": provider, "authorization_url": url, "state": state, "configured": True}}


@router.get("/stores/callback/{provider}")
def oauth_callback(
    provider: str,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    frontend = settings.app_url.rstrip("/")
    if error:
        return RedirectResponse(url=f"{frontend}/stores?error={error}", status_code=302)
    if provider not in ("shopify", "ebay", "amazon"):
        return RedirectResponse(url=f"{frontend}/stores?error=invalid_provider", status_code=302)
    if not code or not state:
        return RedirectResponse(url=f"{frontend}/stores?error=missing_code", status_code=302)
    payload = verify_oauth_state(state, provider=provider)
    if payload is None:
        return RedirectResponse(url=f"{frontend}/stores?error=invalid_state", status_code=302)
    store = db.query(Store).filter_by(id=uuid.UUID(payload["store_id"]), deleted_at=None).first()
    if store is None or str(store.organization_id) != payload["organization_id"]:
        return RedirectResponse(url=f"{frontend}/stores?error=store_not_found", status_code=302)
    adapter = get_adapter(provider)
    redirect_uri = {
        "shopify": settings.shopify_redirect_uri,
        "ebay": settings.ebay_redirect_uri,
        "amazon": settings.amazon_sp_api_redirect_uri,
    }[provider]
    try:
        tokens = adapter.exchange_code(code=code, redirect_uri=redirect_uri, shop=store.provider_store_id)
    except Exception:
        return RedirectResponse(url=f"{frontend}/stores?error=token_exchange_failed", status_code=302)
    save_tokens(db, store.id, tokens)
    store.status = "connected"
    subscribed_topics: list[str] = []
    webhook_error: str | None = None
    if provider == "shopify":
        # Subscribe to the standard topics so the store pushes changes.
        # A failure here never fails the connection itself; the store
        # still works through scheduled sync, and the failure is logged.
        try:
            subscribed_topics = adapter.subscribe_webhooks(
                access_token=tokens.access_token,
                webhook_url=f"{settings.api_url.rstrip('/')}/api/v1/webhooks/shopify",
                shop=store.provider_store_id,
            )
            log_call(
                db,
                organization_id=store.organization_id,
                store_id=store.id,
                provider=provider,
                operation="webhook_subscribe",
                status="success",
                response_code=201,
            )
        except Exception as exc:
            webhook_error = str(exc)
            log_call(
                db,
                organization_id=store.organization_id,
                store_id=store.id,
                provider=provider,
                operation="webhook_subscribe",
                status="error",
                error_code="webhook_subscribe_failed",
                error_message=webhook_error,
            )
    write_audit(
        db,
        action="store_connected",
        resource_type="store",
        resource_id=str(store.id),
        result="success",
        organization_id=store.organization_id,
        details={
            "provider": provider,
            "webhook_topics_subscribed": subscribed_topics,
            "webhook_error": webhook_error,
        },
    )
    db.commit()
    return RedirectResponse(url=f"{frontend}/stores?connected={store.id}", status_code=302)


@router.post("/stores/{store_id}/sync", status_code=202)
def start_sync(
    store_id: uuid.UUID,
    request: Request,
    organization_id: uuid.UUID,
    sync_type: str = Query(default="full"),
    idempotency_key: str | None = None,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    if sync_type not in ("products", "listings", "inventory", "orders", "full"):
        raise HTTPException(status_code=400, detail="Sync type is not valid.")
    store = _get_store_scoped(store_id, org, db)
    header_key = request.headers.get("Idempotency-Key") or idempotency_key
    payload = {"store_id": str(store.id), "sync_type": sync_type}
    if header_key:
        outcome, stored = idem.find_existing(db, org.id, header_key, payload)
        if outcome == "conflict":
            raise HTTPException(
                status_code=409,
                detail="This idempotency key was already used with a different request.",
            )
        if outcome == "hit":
            return stored["response"]
    run = create_sync_run(db, store, sync_type, idempotency_key=header_key)
    if header_key:
        idem.store_result(
            db,
            org.id,
            header_key,
            "POST /api/v1/stores/{store_id}/sync",
            payload,
            {"data": {"sync_run_id": str(run.id), "status": "queued"}},
            202,
        )
    try:
        run_store_sync.delay(str(run.id), str(store.id), sync_type)
    except Exception:
        # The run is stored as queued. If the broker is down the job
        # is not lost from the record, and the run can be re-queued
        # from its stored state. The failure is logged, not hidden.
        from ..logging_config import get_logger

        get_logger(__name__).error("sync job enqueue failed", extra={"sync_run_id": str(run.id)})
    return {"data": {"sync_run_id": str(run.id), "status": "queued"}}


@router.get("/stores/{store_id}/sync-runs")
def list_sync_runs(
    store_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    store = _get_store_scoped(store_id, org, db)
    runs = db.query(SyncRun).filter_by(store_id=store.id).order_by(SyncRun.created_at.desc()).limit(50).all()
    return {"data": [_sync_run_out(run).model_dump(mode="json") for run in runs]}


@router.get("/stores/{store_id}/diagnostics")
def get_diagnostics(
    store_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    store = _get_store_scoped(store_id, org, db)
    return {"data": diagnostics(db, store)}


@router.post("/stores/{store_id}/disconnect")
def disconnect(
    store_id: uuid.UUID,
    request: Request,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    db: Session = Depends(get_db),
):
    store = _get_store_scoped(store_id, org, db)
    result = disconnect_store(db, store, user_id=membership.user_id, ip_address=client_ip(request))
    return {"data": result}
