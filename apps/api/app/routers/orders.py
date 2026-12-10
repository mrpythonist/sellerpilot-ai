"""Orders and order exceptions (v1.0.5).

Exceptions are detected with deterministic rules over stored
orders, inventory, and supplier records. Scanning is idempotent:
an open exception of the same type for the same order is reused,
not duplicated. Resolving an exception records the resolution a
human approved; marketplace cancellation and refund actions are
not executed by this API.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..agents.orders import detect_order_exceptions, resolution_recommendations
from ..database import get_db, utcnow
from ..deps import get_organization, require_min_role
from ..models import Order, OrderException, OrderItem, Organization, OrganizationMembership
from ..schemas import OrderExceptionResolveIn

router = APIRouter(prefix="/api/v1", tags=["orders"])


def _order_out(order: Order) -> dict:
    return {
        "id": str(order.id),
        "store_id": str(order.store_id),
        "provider_order_id": order.provider_order_id,
        "order_number": order.order_number,
        "status": order.status,
        "total_minor": order.total_minor,
        "currency_code": order.currency_code,
        "tracking_number": order.tracking_number,
        "carrier": order.carrier,
        "ordered_at": order.ordered_at.isoformat() if order.ordered_at else None,
        "fulfilled_at": order.fulfilled_at.isoformat() if order.fulfilled_at else None,
        "created_at": order.created_at.isoformat(),
    }


def _exception_out(exception: OrderException) -> dict:
    return {
        "id": str(exception.id),
        "order_id": str(exception.order_id),
        "exception_type": exception.exception_type,
        "severity": exception.severity,
        "status": exception.status,
        "details": exception.details_json,
        "detected_at": exception.detected_at.isoformat(),
        "resolved_at": exception.resolved_at.isoformat() if exception.resolved_at else None,
        "resolution": exception.resolution,
        "recommended_resolutions": resolution_recommendations(exception.exception_type),
    }


def _get_order_scoped(order_id: uuid.UUID, org: Organization, db: Session) -> Order:
    order = db.query(Order).filter_by(id=order_id, organization_id=org.id).first()
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    return order


@router.get("/orders")
def list_orders(
    organization_id: uuid.UUID,
    store_id: uuid.UUID | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    query = db.query(Order).filter_by(organization_id=org.id)
    if store_id:
        query = query.filter_by(store_id=store_id)
    if status:
        query = query.filter_by(status=status)
    orders = query.order_by(Order.created_at.desc()).limit(limit).all()
    return {"data": [_order_out(order) for order in orders]}


@router.get("/orders/exceptions")
def list_exceptions(
    organization_id: uuid.UUID,
    status: str | None = Query(default=None),
    exception_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    query = db.query(OrderException).filter_by(organization_id=org.id)
    if status:
        query = query.filter_by(status=status)
    if exception_type:
        query = query.filter_by(exception_type=exception_type)
    rows = query.order_by(OrderException.detected_at.desc()).limit(limit).all()
    return {"data": [_exception_out(row) for row in rows]}


@router.get("/orders/exceptions/{exception_id}")
def get_exception(
    exception_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    row = db.query(OrderException).filter_by(id=exception_id, organization_id=org.id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Order exception not found.")
    return {"data": _exception_out(row)}


@router.post("/orders/exceptions/{exception_id}/resolve")
def resolve_exception(
    exception_id: uuid.UUID,
    payload: OrderExceptionResolveIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    row = db.query(OrderException).filter_by(id=exception_id, organization_id=org.id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Order exception not found.")
    if row.status not in ("open", "in_progress"):
        raise HTTPException(status_code=409, detail=f"Order exception is already {row.status}.")
    if payload.status not in ("resolved", "closed_unresolved"):
        raise HTTPException(status_code=400, detail="Status is not valid.")
    row.status = payload.status
    row.resolution = payload.resolution
    row.resolved_at = utcnow()
    db.commit()
    db.refresh(row)
    return {"data": _exception_out(row)}


@router.get("/orders/{order_id}")
def get_order(
    order_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    order = _get_order_scoped(order_id, org, db)
    items = db.query(OrderItem).filter_by(order_id=order.id).all()
    data = _order_out(order)
    data["items"] = [
        {"id": str(item.id), "sku": item.sku, "quantity": item.quantity, "price_minor": item.price_minor}
        for item in items
    ]
    return {"data": data}


@router.post("/orders/scan", status_code=201)
def scan_orders(
    organization_id: uuid.UUID,
    store_id: uuid.UUID | None = Query(default=None),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    """Scan stored orders and create open exceptions for new findings."""
    query = db.query(Order).filter_by(organization_id=org.id)
    if store_id:
        query = query.filter_by(store_id=store_id)
    orders = query.order_by(Order.created_at.desc()).limit(200).all()
    created = 0
    reused = 0
    for order in orders:
        for found in detect_order_exceptions(db, org.id, order):
            existing = (
                db.query(OrderException)
                .filter_by(
                    organization_id=org.id,
                    order_id=order.id,
                    exception_type=found["exception_type"],
                    status="open",
                )
                .first()
            )
            if existing is not None:
                reused += 1
                continue
            db.add(
                OrderException(
                    organization_id=org.id,
                    order_id=order.id,
                    exception_type=found["exception_type"],
                    severity=found["severity"],
                    status="open",
                    details_json={"detail": found["detail"], "evidence": found["evidence"]},
                )
            )
            created += 1
    db.commit()
    return {"data": {"orders_checked": len(orders), "exceptions_created": created, "exceptions_reused": reused}}
