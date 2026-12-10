"""Store synchronisation service (v0.4, v0.5, v0.6).

A sync run is a stored SyncRun record. It is safe to retry: a run
with the same idempotency key that already completed is returned
without re-running, and a run already in progress for the same store
is returned instead of starting a second one. Every provider call is
written to integration_logs. Every upsert is counted. A rate limit
stops the run and is recorded as a limit, not as a data error.

Syncs run in the Celery worker (queue sync). The API endpoint only
creates the run and enqueues the job.
"""

import time
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..audit import write_audit
from ..database import as_aware, utcnow
from ..intelligence.history import record_change
from ..models import (
    IntegrationLog,
    InventoryLevel,
    InventoryMovement,
    Listing,
    Order,
    OrderItem,
    Product,
    ProductMarketplaceMapping,
    Store,
    StoreCredential,
    SyncRun,
)
from .amazon import AmazonAdapter
from .base import (
    BaseAdapter,
    NormalizedInventory,
    NormalizedListing,
    NormalizedOrder,
    NormalizedProduct,
    SyncResult,
    TokenSet,
)
from .crypto import decrypt_token, encrypt_token
from .ebay import EbayAdapter
from .rate_limit import RateLimitExceeded, rate_limiter
from .retry import ProviderError
from .shopify import ShopifyAdapter
from .transport import Transport

SYNC_TYPES = ("products", "listings", "inventory", "orders", "full")
TOKEN_REFRESH_LEAD_SECONDS = 300


def get_adapter(provider: str, transport: Transport | None = None) -> BaseAdapter:
    if provider == "shopify":
        return ShopifyAdapter(transport)
    if provider == "ebay":
        return EbayAdapter(transport)
    if provider == "amazon":
        return AmazonAdapter(transport)
    raise ProviderError(f"Provider {provider} has no adapter.", error_code="unknown_provider")


def get_credential(db: Session, store_id) -> StoreCredential | None:
    return db.query(StoreCredential).filter_by(store_id=store_id).first()


def save_tokens(db: Session, store_id, tokens: TokenSet, scopes: str = "") -> StoreCredential:
    credential = get_credential(db, store_id)
    if credential is None:
        credential = StoreCredential(store_id=store_id, access_token_encrypted="")
        db.add(credential)
    credential.access_token_encrypted = encrypt_token(tokens.access_token)
    credential.refresh_token_encrypted = encrypt_token(tokens.refresh_token) if tokens.refresh_token else None
    credential.token_expires_at = tokens.expires_at
    credential.scopes = tokens.scopes or scopes
    db.commit()
    return credential


def read_access_token(db: Session, store_id) -> str | None:
    credential = get_credential(db, store_id)
    if credential is None:
        return None
    return decrypt_token(credential.access_token_encrypted)


def log_call(
    db: Session,
    *,
    organization_id,
    store_id,
    provider: str,
    operation: str,
    status: str,
    response_code: int | None = None,
    duration_ms: int | None = None,
    error_code: str | None = None,
    error_message: str | None = None,
) -> IntegrationLog:
    record = IntegrationLog(
        organization_id=organization_id,
        store_id=store_id,
        provider=provider,
        operation=operation,
        status=status,
        response_code=response_code,
        duration_ms=duration_ms,
        error_code=error_code,
        error_message=error_message,
    )
    db.add(record)
    db.commit()
    return record


def ensure_fresh_token(db: Session, store: Store, adapter: BaseAdapter) -> str:
    """Return a usable access token, refreshing it when it is near expiry.

    A token with no expiry (Shopify offline tokens) is used as is.
    A failed refresh marks the store as needing reconnection.
    """
    credential = get_credential(db, store.id)
    if credential is None:
        raise ProviderError(
            "No stored credentials for this store. Connect the store first.", error_code="not_connected"
        )
    access_token = decrypt_token(credential.access_token_encrypted)
    expires_at = as_aware(credential.token_expires_at)
    if expires_at is None:
        return access_token
    now = utcnow()
    if (expires_at - now).total_seconds() > TOKEN_REFRESH_LEAD_SECONDS:
        return access_token
    if not credential.refresh_token_encrypted:
        store.status = "needs_reconnection"
        db.commit()
        raise ProviderError(
            "Stored token expired and no refresh token exists. Reconnect the store.", error_code="needs_reconnection"
        )
    refresh_token = decrypt_token(credential.refresh_token_encrypted)
    try:
        tokens = adapter.refresh_token(refresh_token=refresh_token)
    except ProviderError as exc:
        store.status = "needs_reconnection"
        db.commit()
        raise ProviderError(f"Token refresh failed: {exc}", error_code="needs_reconnection") from exc
    save_tokens(db, store.id, tokens, scopes=credential.scopes)
    return tokens.access_token


def _upsert_product(db: Session, store: Store, item: NormalizedProduct) -> tuple[Product, bool]:
    mapping = (
        db.query(ProductMarketplaceMapping)
        .filter_by(store_id=store.id, provider_product_id=item.provider_product_id)
        .first()
    )
    product = None
    created = False
    if mapping is not None:
        product = db.get(Product, mapping.product_id)
    if product is None and item.sku:
        product = (
            db.query(Product).filter_by(organization_id=store.organization_id, sku=item.sku, deleted_at=None).first()
        )
    if product is None and item.gtin:
        product = (
            db.query(Product).filter_by(organization_id=store.organization_id, gtin=item.gtin, deleted_at=None).first()
        )
    if product is None:
        product = Product(organization_id=store.organization_id, name=item.name or "Untitled product")
        db.add(product)
        db.flush()
        created = True
    changed = False
    for field_name, value in (
        ("sku", item.sku),
        ("name", item.name),
        ("description", item.description),
        ("brand", item.brand),
        ("gtin", item.gtin),
        ("category", item.category),
        ("image_url", item.image_url),
    ):
        if value is not None and getattr(product, field_name) != value:
            record_change(
                db,
                organization_id=store.organization_id,
                product_id=product.id,
                field_name=field_name,
                old_value=getattr(product, field_name),
                new_value=value,
                source="sync",
                reference_id=str(store.id),
            )
            setattr(product, field_name, value)
            changed = True
    # Product price is stored on the listing, not on the unified
    # product, so nothing price related is written here.
    if mapping is None:
        db.add(
            ProductMarketplaceMapping(
                organization_id=store.organization_id,
                product_id=product.id,
                store_id=store.id,
                provider_product_id=item.provider_product_id,
            )
        )
    db.flush()
    return product, created, changed


def _upsert_listing(db: Session, store: Store, item: NormalizedListing, product_id=None) -> tuple[Listing, bool]:
    listing = db.query(Listing).filter_by(store_id=store.id, provider_listing_id=item.provider_listing_id).first()
    created = False
    if listing is None:
        listing = Listing(
            organization_id=store.organization_id,
            store_id=store.id,
            provider_listing_id=item.provider_listing_id,
            title=item.title,
        )
        db.add(listing)
        db.flush()
        created = True
    changed = False
    for field_name, value in (
        ("title", item.title),
        ("price_minor", item.price_minor),
        ("currency_code", item.currency_code),
        ("quantity", item.quantity),
        ("status", item.status),
    ):
        if value is not None and getattr(listing, field_name) != value:
            setattr(listing, field_name, value)
            changed = True
    if product_id is not None and listing.product_id != product_id:
        listing.product_id = product_id
        changed = True
    listing.last_synced_at = utcnow()
    db.flush()
    return listing, created, changed


def _upsert_inventory(db: Session, store: Store, item: NormalizedInventory, run_id) -> tuple[InventoryLevel, bool]:
    mapping = (
        db.query(ProductMarketplaceMapping)
        .filter_by(store_id=store.id, provider_product_id=item.provider_product_id)
        .first()
    )
    if mapping is None:
        raise ProviderError(
            f"No product mapping for provider product {item.provider_product_id}. Sync products first.",
            error_code="missing_product_mapping",
        )
    level = (
        db.query(InventoryLevel).filter_by(store_id=store.id, product_id=mapping.product_id, variant_id=None).first()
    )
    created = False
    if level is None:
        level = InventoryLevel(
            organization_id=store.organization_id,
            store_id=store.id,
            product_id=mapping.product_id,
            quantity_on_hand=item.quantity_on_hand,
            quantity_available=item.quantity_available
            if item.quantity_available is not None
            else item.quantity_on_hand,
        )
        db.add(level)
        db.flush()
        created = True
        change = item.quantity_on_hand
    else:
        change = item.quantity_on_hand - level.quantity_on_hand
        level.quantity_on_hand = item.quantity_on_hand
        level.quantity_available = (
            item.quantity_available if item.quantity_available is not None else item.quantity_on_hand
        )
    level.last_synced_at = utcnow()
    if change != 0:
        db.add(
            InventoryMovement(
                organization_id=store.organization_id,
                store_id=store.id,
                product_id=mapping.product_id,
                quantity_change=change,
                reason="sync",
                reference_id=str(run_id),
            )
        )
    db.flush()
    return level, created, change != 0


def _upsert_order(db: Session, store: Store, item: NormalizedOrder) -> tuple[Order, bool]:
    order = db.query(Order).filter_by(store_id=store.id, provider_order_id=item.provider_order_id).first()
    created = False
    if order is None:
        order = Order(
            organization_id=store.organization_id,
            store_id=store.id,
            provider_order_id=item.provider_order_id,
            status=item.status,
        )
        db.add(order)
        db.flush()
        created = True
    changed = False
    for field_name, value in (
        ("order_number", item.order_number),
        ("status", item.status),
        ("total_minor", item.total_minor),
        ("currency_code", item.currency_code),
        ("buyer_name", item.buyer_name),
        ("ordered_at", item.ordered_at),
    ):
        if value is not None and getattr(order, field_name) != value:
            setattr(order, field_name, value)
            changed = True
    db.query(OrderItem).filter_by(order_id=order.id).delete()
    for line in item.items:
        product_id = None
        if line.provider_product_id:
            mapping = (
                db.query(ProductMarketplaceMapping)
                .filter_by(store_id=store.id, provider_product_id=line.provider_product_id)
                .first()
            )
            if mapping is not None:
                product_id = mapping.product_id
        db.add(
            OrderItem(
                order_id=order.id,
                product_id=product_id,
                sku=line.sku,
                quantity=line.quantity,
                price_minor=line.price_minor,
                currency_code=line.currency_code,
            )
        )
    db.flush()
    return order, created, changed


def _apply_result(db: Session, store: Store, sync_type: str, result: SyncResult, run: SyncRun) -> None:
    for item in result.records:
        try:
            if sync_type == "products" and isinstance(item, NormalizedProduct):
                _product, created, changed = _upsert_product(db, store, item)
                run.records_created += 1 if created else 0
                run.records_updated += 1 if (changed and not created) else 0
            elif sync_type == "listings" and isinstance(item, NormalizedListing):
                product_id = None
                if item.provider_product_id:
                    mapping = (
                        db.query(ProductMarketplaceMapping)
                        .filter_by(store_id=store.id, provider_product_id=item.provider_product_id)
                        .first()
                    )
                    if mapping is not None:
                        product_id = mapping.product_id
                _listing, created, changed = _upsert_listing(db, store, item, product_id)
                run.records_created += 1 if created else 0
                run.records_updated += 1 if (changed and not created) else 0
            elif sync_type == "inventory" and isinstance(item, NormalizedInventory):
                _level, created, changed = _upsert_inventory(db, store, item, run.id)
                run.records_created += 1 if created else 0
                run.records_updated += 1 if (changed and not created) else 0
            elif sync_type == "orders" and isinstance(item, NormalizedOrder):
                _order, created, changed = _upsert_order(db, store, item)
                run.records_created += 1 if created else 0
                run.records_updated += 1 if (changed and not created) else 0
            run.records_processed += 1
        except ProviderError as exc:
            run.records_failed += 1
            result.errors.append(str(exc))
    db.flush()


def create_sync_run(db: Session, store: Store, sync_type: str, *, idempotency_key: str | None = None) -> SyncRun:
    """Create a queued SyncRun. Used by the API before enqueueing the job."""
    if sync_type not in SYNC_TYPES:
        raise ValueError(f"Sync type {sync_type} is not valid.")
    run = SyncRun(
        organization_id=store.organization_id,
        store_id=store.id,
        sync_type=sync_type,
        status="queued",
        idempotency_key=idempotency_key,
    )
    db.add(run)
    db.commit()
    return run


def execute_sync(
    db: Session,
    store: Store,
    run: SyncRun,
    *,
    transport: Transport | None = None,
) -> SyncRun:
    """Execute a sync for a store, filling in an existing SyncRun.

    This is the worker side of a sync. The API creates the run and
    enqueues the job; the job calls this function.
    """
    run.status = "running"
    run.started_at = utcnow()
    db.commit()
    store.status = "syncing"
    db.commit()
    adapter = get_adapter(store.provider, transport)
    shop = store.provider_store_id if store.provider == "shopify" else None
    try:
        access_token = ensure_fresh_token(db, store, adapter)
    except ProviderError as exc:
        run.status = "failed"
        run.error_code = exc.error_code
        run.error_message = str(exc)
        run.finished_at = utcnow()
        store.status = "needs_reconnection"
        db.commit()
        return run
    types = ["products", "listings", "inventory", "orders"] if run.sync_type == "full" else [run.sync_type]
    failed_types: list[str] = []
    for one_type in types:
        method = getattr(adapter, f"sync_{one_type}")
        started = time.monotonic()
        try:
            rate_limiter.check(store.provider, str(store.id))
            result: SyncResult = method(access_token=access_token, shop=shop)
            log_call(
                db,
                organization_id=store.organization_id,
                store_id=store.id,
                provider=store.provider,
                operation=f"sync_{one_type}",
                status="success",
                duration_ms=int((time.monotonic() - started) * 1000),
            )
            _apply_result(db, store, one_type, result, run)
            run.records_failed += result.failed
            if result.errors:
                failed_types.append(one_type)
        except RateLimitExceeded as exc:
            log_call(
                db,
                organization_id=store.organization_id,
                store_id=store.id,
                provider=store.provider,
                operation=f"sync_{one_type}",
                status="failed",
                duration_ms=int((time.monotonic() - started) * 1000),
                error_code="rate_limited",
                error_message=str(exc),
            )
            run.status = "partial"
            run.error_code = "rate_limited"
            run.error_message = (
                f"Rate limit reached for {store.provider}. Retry after {exc.retry_after_seconds:.0f} seconds."
            )
            run.finished_at = utcnow()
            store.status = "error"
            db.commit()
            return run
        except ProviderError as exc:
            log_call(
                db,
                organization_id=store.organization_id,
                store_id=store.id,
                provider=store.provider,
                operation=f"sync_{one_type}",
                status="failed",
                duration_ms=int((time.monotonic() - started) * 1000),
                error_code=exc.error_code,
                error_message=str(exc),
            )
            failed_types.append(one_type)
            run.records_failed += 1
    run.finished_at = utcnow()
    if failed_types and run.records_processed == 0:
        run.status = "failed"
        run.error_code = "sync_failed"
        run.error_message = f"Sync failed for: {', '.join(failed_types)}."
        store.status = "error"
    elif failed_types:
        run.status = "partial"
        run.error_code = "sync_partial"
        run.error_message = f"Sync partially failed for: {', '.join(failed_types)}."
        store.status = "connected"
        store.last_synced_at = utcnow()
    else:
        run.status = "completed"
        store.status = "connected"
        store.last_synced_at = utcnow()
        store.last_sync_error = None
    if run.status in ("failed", "partial"):
        store.last_sync_error = run.error_message
    if run.status in ("completed", "partial"):
        _record_orders_usage(db, store, run)
    db.commit()
    return run


def _record_orders_usage(db: Session, store: Store, run: SyncRun) -> None:
    """Record metered orders usage after a sync and flag an overage.

    Synced order data is never dropped: an overage only creates a
    usage-limit notification for the seller.
    """
    from ..billing.service import check_orders_overage, live_usage, record_usage
    from ..models import Organization
    from ..notifications import notify_usage_limit

    org = db.get(Organization, store.organization_id)
    if org is None or run.started_at is None:
        return
    created = db.query(Order).filter(Order.store_id == store.id, Order.created_at >= run.started_at).count()
    if created:
        record_usage(db, org, "orders_processed", created)
    overage = check_orders_overage(db, org)
    if overage is not None:
        usage = live_usage(db, org)
        notify_usage_limit(
            db,
            org,
            metric="orders_processed",
            used=overage["used"],
            limit=overage["limit"],
            plan_name=usage["plan"],
        )


def run_sync(
    db: Session,
    store: Store,
    sync_type: str,
    *,
    transport: Transport | None = None,
    idempotency_key: str | None = None,
) -> SyncRun:
    """Run one sync for a store, creating the run. Returns the SyncRun.

    A completed run with the same idempotency key is returned without
    re-running. A run already in progress for the same store is
    returned instead of starting a second one.
    """
    if sync_type not in SYNC_TYPES:
        raise ValueError(f"Sync type {sync_type} is not valid.")
    if idempotency_key:
        existing = db.query(SyncRun).filter_by(idempotency_key=idempotency_key).first()
        if existing is not None and existing.status in ("completed", "partial"):
            return existing
    running = (
        db.query(SyncRun).filter_by(store_id=store.id, status="running").order_by(SyncRun.created_at.desc()).first()
    )
    if running is not None:
        return running
    run = create_sync_run(db, store, sync_type, idempotency_key=idempotency_key)
    return execute_sync(db, store, run, transport=transport)


def disconnect_store(db: Session, store: Store, *, user_id=None, ip_address: str | None = None) -> dict:
    """Disconnect a store: revoke at the provider where supported,
    delete stored credentials, and mark the store disconnected."""
    adapter = None
    provider_revoked = False
    try:
        adapter = get_adapter(store.provider)
    except ProviderError:
        adapter = None
    credential = get_credential(db, store.id)
    if adapter is not None and credential is not None:
        try:
            access_token = decrypt_token(credential.access_token_encrypted)
            provider_revoked = adapter.revoke_token(access_token=access_token, shop=store.provider_store_id)
        except Exception:
            provider_revoked = False
    if credential is not None:
        db.delete(credential)
    store.status = "disconnected"
    store.deleted_at = datetime.now(timezone.utc)
    write_audit(
        db,
        action="store_disconnected",
        resource_type="store",
        resource_id=str(store.id),
        result="success",
        organization_id=store.organization_id,
        user_id=user_id,
        ip_address=ip_address,
        details={"provider_revoked": provider_revoked},
    )
    db.commit()
    return {"disconnected": True, "provider_revoked": provider_revoked}


def diagnostics(db: Session, store: Store) -> dict:
    """Integration diagnostics for one store, from stored records only."""
    from ..models import IntegrationCapability

    credential = get_credential(db, store.id)
    last_run = db.query(SyncRun).filter_by(store_id=store.id).order_by(SyncRun.created_at.desc()).first()
    last_error = None
    if last_run is not None and last_run.error_message:
        last_error = last_run.error_message
    elif store.last_sync_error:
        last_error = store.last_sync_error
    since = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    recent_logs = (
        db.query(IntegrationLog)
        .filter(IntegrationLog.store_id == store.id, IntegrationLog.created_at >= since)
        .order_by(IntegrationLog.created_at.desc())
        .limit(50)
        .all()
    )
    rate_limited = sum(1 for log in recent_logs if log.error_code == "rate_limited")
    failed = sum(1 for log in recent_logs if log.status == "failed")
    capabilities = (
        db.query(IntegrationCapability)
        .filter_by(provider=store.provider)
        .order_by(IntegrationCapability.operation)
        .all()
    )
    return {
        "store_id": str(store.id),
        "provider": store.provider,
        "status": store.status,
        "connected": credential is not None and store.status in ("connected", "syncing", "error"),
        "has_credentials": credential is not None,
        "token_expires_at": credential.token_expires_at.isoformat()
        if credential and credential.token_expires_at
        else None,
        "token_scopes": credential.scopes if credential else "",
        "last_synced_at": store.last_synced_at.isoformat() if store.last_synced_at else None,
        "last_sync": {
            "id": str(last_run.id) if last_run else None,
            "sync_type": last_run.sync_type if last_run else None,
            "status": last_run.status if last_run else None,
            "records_processed": last_run.records_processed if last_run else 0,
            "records_created": last_run.records_created if last_run else 0,
            "records_updated": last_run.records_updated if last_run else 0,
            "records_failed": last_run.records_failed if last_run else 0,
            "finished_at": last_run.finished_at.isoformat() if last_run and last_run.finished_at else None,
        },
        "last_error": last_error,
        "rate_limit": {
            "events_last_24h": rate_limited,
            "failed_calls_today": failed,
            "total_calls_today": len(recent_logs),
        },
        "capabilities": [
            {"operation": cap.operation, "support_status": cap.support_status, "notes": cap.notes}
            for cap in capabilities
        ],
    }
