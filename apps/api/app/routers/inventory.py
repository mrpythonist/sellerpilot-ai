"""Inventory endpoints (v0.9).

Dashboard data, movement history, alerts, and reorder
recommendations are computed from stored levels, movements, and
synced orders. Velocity is unavailable when no orders exist in the
last 30 days, and no figure is invented to fill the gap.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db, utcnow
from ..deps import get_organization, require_min_role
from ..intelligence.inventory import (
    DEFAULT_LEAD_TIME_DAYS,
    SAFETY_DAYS,
    evaluate_level,
    stock_movements,
    velocity_per_day,
)
from ..models import (
    InventoryAlert,
    InventoryLevel,
    InventoryMovement,
    Organization,
    OrganizationMembership,
    Product,
    ProductSupplierMapping,
    ReorderRecommendation,
    Store,
    SupplierProduct,
)
from ..schemas import InventoryAdjustIn

router = APIRouter(prefix="/api/v1/inventory", tags=["inventory"])


def _level_out(db: Session, level: InventoryLevel) -> dict:
    lead = _lead_time_days(db, level)
    analysis = evaluate_level(db, level, lead_time_days=lead)
    product = db.get(Product, level.product_id)
    return {
        "store_id": str(level.store_id),
        "product_id": str(level.product_id),
        "product_name": product.name if product else None,
        "product_sku": product.sku if product else None,
        "quantity_on_hand": level.quantity_on_hand,
        "quantity_reserved": level.quantity_reserved,
        "quantity_available": level.quantity_available,
        "velocity_per_day": analysis["velocity_per_day"],
        "days_of_inventory": analysis["days_of_inventory"],
        "lead_time_days": lead,
        "recommended_quantity": analysis["recommended_quantity"],
        "reorder_reason": analysis["reorder_reason"],
        "alerts": analysis["alerts"],
        "last_synced_at": level.last_synced_at.isoformat() if level.last_synced_at else None,
    }


def _lead_time_days(db: Session, level: InventoryLevel) -> int:
    mappings = db.query(ProductSupplierMapping).filter_by(product_id=level.product_id).all()
    estimates = []
    for mapping in mappings:
        supplier_product = (
            db.query(SupplierProduct)
            .filter_by(supplier_id=mapping.supplier_id, supplier_product_id=mapping.supplier_product_id)
            .first()
        )
        if supplier_product is not None and supplier_product.shipping_estimate_days is not None:
            estimates.append(supplier_product.shipping_estimate_days)
    return min(estimates) if estimates else DEFAULT_LEAD_TIME_DAYS


def recompute_alerts(db: Session, org: Organization) -> dict:
    """Recompute inventory alerts and reorder recommendations.

    Idempotent: an open alert of the same type for the same product
    and store is reused, and alerts whose condition no longer holds
    are resolved.
    """
    levels = db.query(InventoryLevel).filter_by(organization_id=org.id).all()
    created = 0
    resolved = 0
    recommendations = 0
    seen: set[tuple] = set()
    for level in levels:
        lead = _lead_time_days(db, level)
        analysis = evaluate_level(db, level, lead_time_days=lead)
        for alert in analysis["alerts"]:
            key = (str(level.store_id), str(level.product_id), alert["type"])
            seen.add(key)
            existing = (
                db.query(InventoryAlert)
                .filter_by(
                    organization_id=org.id,
                    store_id=level.store_id,
                    product_id=level.product_id,
                    alert_type=alert["type"],
                    status="open",
                )
                .first()
            )
            if existing is None:
                db.add(
                    InventoryAlert(
                        organization_id=org.id,
                        store_id=level.store_id,
                        product_id=level.product_id,
                        alert_type=alert["type"],
                        severity=alert["severity"],
                        detail=alert["detail"],
                        quantity_on_hand=level.quantity_on_hand,
                        days_of_inventory=analysis["days_of_inventory"],
                        threshold_value=f"lead_time_days={lead}",
                    )
                )
                created += 1
        if analysis["recommended_quantity"]:
            existing_rec = (
                db.query(ReorderRecommendation)
                .filter_by(organization_id=org.id, store_id=level.store_id, product_id=level.product_id, status="open")
                .first()
            )
            if existing_rec is None:
                supplier_id = None
                mappings = db.query(ProductSupplierMapping).filter_by(product_id=level.product_id).all()
                if mappings:
                    supplier_id = mappings[0].supplier_id
                db.add(
                    ReorderRecommendation(
                        organization_id=org.id,
                        store_id=level.store_id,
                        product_id=level.product_id,
                        supplier_id=supplier_id,
                        recommended_quantity=analysis["recommended_quantity"],
                        velocity_per_day=analysis["velocity_per_day"],
                        days_of_inventory=analysis["days_of_inventory"],
                        lead_time_days=lead,
                        safety_days=SAFETY_DAYS,
                        reason=analysis["reorder_reason"] or "",
                    )
                )
                recommendations += 1
    open_alerts = db.query(InventoryAlert).filter_by(organization_id=org.id, status="open").all()
    for alert in open_alerts:
        key = (str(alert.store_id), str(alert.product_id), alert.alert_type)
        if key not in seen:
            alert.status = "resolved"
            alert.resolved_at = utcnow()
            resolved += 1
    db.commit()
    return {"alerts_created": created, "alerts_resolved": resolved, "recommendations_created": recommendations}


@router.get("")
def inventory_dashboard(
    organization_id: uuid.UUID,
    store_id: uuid.UUID | None = Query(default=None),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    query = db.query(InventoryLevel).filter_by(organization_id=org.id)
    if store_id:
        query = query.filter_by(store_id=store_id)
    levels = query.all()
    rows = [_level_out(db, level) for level in levels]
    stockouts = sum(1 for row in rows if row["quantity_available"] <= 0)
    overstocks = sum(1 for row in rows if row["days_of_inventory"] is not None and row["days_of_inventory"] > 90)
    return {
        "data": {
            "levels": rows,
            "totals": {
                "products": len(rows),
                "units_on_hand": sum(row["quantity_on_hand"] for row in rows),
                "units_available": sum(row["quantity_available"] for row in rows),
                "stockouts": stockouts,
                "overstocked": overstocks,
            },
        }
    }


@router.get("/alerts")
def list_alerts(
    organization_id: uuid.UUID,
    status: str | None = Query(default=None, max_length=20),
    alert_type: str | None = Query(default=None, max_length=30),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    query = db.query(InventoryAlert).filter_by(organization_id=org.id)
    if status:
        query = query.filter_by(status=status)
    if alert_type:
        query = query.filter_by(alert_type=alert_type)
    alerts = query.order_by(InventoryAlert.created_at.desc()).limit(200).all()
    return {
        "data": [
            {
                "id": str(alert.id),
                "store_id": str(alert.store_id) if alert.store_id else None,
                "product_id": str(alert.product_id),
                "alert_type": alert.alert_type,
                "severity": alert.severity,
                "detail": alert.detail,
                "quantity_on_hand": alert.quantity_on_hand,
                "days_of_inventory": alert.days_of_inventory,
                "status": alert.status,
                "created_at": alert.created_at.isoformat(),
            }
            for alert in alerts
        ]
    }


@router.post("/alerts/{alert_id}/resolve")
def resolve_alert(
    alert_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    alert = db.query(InventoryAlert).filter_by(id=alert_id, organization_id=org.id).first()
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found.")
    alert.status = "resolved"
    alert.resolved_at = utcnow()
    db.commit()
    return {"data": {"id": str(alert.id), "status": alert.status}}


@router.post("/recompute", status_code=201)
def recompute(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    return {"data": recompute_alerts(db, org)}


@router.get("/reorder-recommendations")
def list_reorder_recommendations(
    organization_id: uuid.UUID,
    status: str | None = Query(default=None, max_length=20),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    query = db.query(ReorderRecommendation).filter_by(organization_id=org.id)
    if status:
        query = query.filter_by(status=status)
    rows = query.order_by(ReorderRecommendation.created_at.desc()).limit(200).all()
    return {
        "data": [
            {
                "id": str(row.id),
                "store_id": str(row.store_id) if row.store_id else None,
                "product_id": str(row.product_id),
                "supplier_id": str(row.supplier_id) if row.supplier_id else None,
                "recommended_quantity": row.recommended_quantity,
                "velocity_per_day": row.velocity_per_day,
                "days_of_inventory": row.days_of_inventory,
                "lead_time_days": row.lead_time_days,
                "safety_days": row.safety_days,
                "reason": row.reason,
                "status": row.status,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]
    }


@router.post("/reorder-recommendations")
def request_reorder(
    organization_id: uuid.UUID,
    product_id: uuid.UUID | None = Query(default=None),
    store_id: uuid.UUID | None = Query(default=None),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    query = db.query(InventoryLevel).filter_by(organization_id=org.id)
    if product_id:
        query = query.filter_by(product_id=product_id)
    if store_id:
        query = query.filter_by(store_id=store_id)
    levels = query.all()
    rows = []
    for level in levels:
        lead = _lead_time_days(db, level)
        analysis = evaluate_level(db, level, lead_time_days=lead)
        rows.append(
            {
                "store_id": str(level.store_id),
                "product_id": str(level.product_id),
                "velocity_per_day": analysis["velocity_per_day"],
                "days_of_inventory": analysis["days_of_inventory"],
                "recommended_quantity": analysis["recommended_quantity"],
                "reason": analysis["reorder_reason"],
            }
        )
    return {"data": rows}


@router.get("/{product_id}")
def inventory_detail(
    product_id: uuid.UUID,
    organization_id: uuid.UUID,
    store_id: uuid.UUID | None = Query(default=None),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    product = db.query(Product).filter_by(id=product_id, organization_id=org.id, deleted_at=None).first()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    query = db.query(InventoryLevel).filter_by(organization_id=org.id, product_id=product.id)
    if store_id:
        query = query.filter_by(store_id=store_id)
    levels = query.all()
    movements = stock_movements(db, product.id, store_id=store_id)
    velocity = velocity_per_day(db, product.id)
    return {
        "data": {
            "product_id": str(product.id),
            "product_name": product.name,
            "velocity_per_day": round(velocity, 3) if velocity is not None else None,
            "levels": [_level_out(db, level) for level in levels],
            "movements": [
                {
                    "id": str(movement.id),
                    "store_id": str(movement.store_id),
                    "quantity_change": movement.quantity_change,
                    "reason": movement.reason,
                    "reference_id": movement.reference_id,
                    "created_at": movement.created_at.isoformat(),
                }
                for movement in movements
            ],
        }
    }


@router.post("/{product_id}/adjust", status_code=201)
def adjust_inventory(
    product_id: uuid.UUID,
    payload: InventoryAdjustIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    product = db.query(Product).filter_by(id=product_id, organization_id=org.id, deleted_at=None).first()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    store = db.query(Store).filter_by(id=payload.store_id, organization_id=org.id).first()
    if store is None:
        raise HTTPException(status_code=404, detail="Store not found.")
    if payload.reason not in ("adjustment", "correction", "purchase", "return"):
        raise HTTPException(status_code=400, detail="Reason is not valid.")
    level = (
        db.query(InventoryLevel)
        .filter_by(store_id=store.id, product_id=product.id, variant_id=payload.variant_id)
        .first()
    )
    if level is None:
        level = InventoryLevel(
            organization_id=org.id,
            store_id=store.id,
            product_id=product.id,
            variant_id=payload.variant_id,
            quantity_on_hand=payload.quantity_on_hand,
            quantity_available=payload.quantity_on_hand,
        )
        db.add(level)
        db.flush()
        change = payload.quantity_on_hand
    else:
        change = payload.quantity_on_hand - level.quantity_on_hand
        level.quantity_on_hand = payload.quantity_on_hand
        level.quantity_available = payload.quantity_on_hand - level.quantity_reserved
    if change != 0:
        db.add(
            InventoryMovement(
                organization_id=org.id,
                store_id=store.id,
                product_id=product.id,
                variant_id=payload.variant_id,
                quantity_change=change,
                reason=payload.reason,
                reference_id="manual_adjustment",
            )
        )
    level.last_synced_at = utcnow()
    db.commit()
    return {"data": _level_out(db, level)}
