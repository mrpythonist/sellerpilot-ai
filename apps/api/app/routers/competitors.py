"""Competitor tracking, snapshots, alerts, and reports (v1.0.2).

Snapshots come from stored listings synced through permitted
sources, or from seller-provided data. A change is reported only
when both snapshots have the value; a missing value is reported
as unavailable, never guessed. Review data is unavailable unless
the provider returns it, and the report says so.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..agents.competitors import capture_snapshot, compare_snapshots
from ..database import get_db
from ..deps import get_organization, require_min_role
from ..models import CompetitorSnapshot, CompetitorTracking, Organization, OrganizationMembership
from ..schemas import CompetitorTrackingCreateIn

router = APIRouter(prefix="/api/v1", tags=["competitors"])


def _tracking_out(tracking: CompetitorTracking, latest: CompetitorSnapshot | None) -> dict:
    return {
        "id": str(tracking.id),
        "product_id": str(tracking.product_id) if tracking.product_id else None,
        "competitor_store_id": str(tracking.competitor_store_id) if tracking.competitor_store_id else None,
        "provider": tracking.provider,
        "provider_listing_id": tracking.provider_listing_id,
        "enabled": tracking.enabled,
        "created_at": tracking.created_at.isoformat(),
        "latest_snapshot": (
            {
                "id": str(latest.id),
                "title": latest.title,
                "price_minor": latest.price_minor,
                "currency_code": latest.currency_code,
                "quantity": latest.quantity,
                "status": latest.status,
                "captured_at": latest.captured_at.isoformat(),
            }
            if latest
            else None
        ),
    }


def _snapshot_out(snapshot: CompetitorSnapshot) -> dict:
    return {
        "id": str(snapshot.id),
        "tracking_id": str(snapshot.tracking_id),
        "title": snapshot.title,
        "description": snapshot.description,
        "price_minor": snapshot.price_minor,
        "currency_code": snapshot.currency_code,
        "quantity": snapshot.quantity,
        "status": snapshot.status,
        "review_count": snapshot.review_count,
        "average_rating": snapshot.average_rating,
        "captured_at": snapshot.captured_at.isoformat(),
    }


def _get_tracking_scoped(tracking_id: uuid.UUID, org: Organization, db: Session) -> CompetitorTracking:
    tracking = db.query(CompetitorTracking).filter_by(id=tracking_id, organization_id=org.id).first()
    if tracking is None:
        raise HTTPException(status_code=404, detail="Competitor tracking not found.")
    return tracking


def _latest_snapshot(db: Session, tracking_id: uuid.UUID) -> CompetitorSnapshot | None:
    return (
        db.query(CompetitorSnapshot)
        .filter_by(tracking_id=tracking_id)
        .order_by(CompetitorSnapshot.captured_at.desc())
        .first()
    )


@router.post("/competitor-trackings", status_code=201)
def create_tracking(
    payload: CompetitorTrackingCreateIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    tracking = CompetitorTracking(
        organization_id=org.id,
        product_id=payload.product_id,
        competitor_store_id=payload.competitor_store_id,
        provider=payload.provider,
        provider_listing_id=payload.provider_listing_id,
        enabled=payload.enabled,
    )
    db.add(tracking)
    db.commit()
    db.refresh(tracking)
    return {"data": _tracking_out(tracking, None)}


@router.get("/competitor-trackings")
def list_trackings(
    organization_id: uuid.UUID,
    enabled: bool | None = Query(default=None),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    query = db.query(CompetitorTracking).filter_by(organization_id=org.id)
    if enabled is not None:
        query = query.filter_by(enabled=enabled)
    rows = query.order_by(CompetitorTracking.created_at.desc()).all()
    return {"data": [_tracking_out(row, _latest_snapshot(db, row.id)) for row in rows]}


@router.get("/competitor-trackings/{tracking_id}")
def get_tracking(
    tracking_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    tracking = _get_tracking_scoped(tracking_id, org, db)
    return {"data": _tracking_out(tracking, _latest_snapshot(db, tracking.id))}


@router.post("/competitor-trackings/{tracking_id}/snapshots", status_code=201)
def capture_tracking_snapshot(
    tracking_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    tracking = _get_tracking_scoped(tracking_id, org, db)
    previous = _latest_snapshot(db, tracking.id)
    snapshot = capture_snapshot(db, org.id, tracking)
    if snapshot is None:
        raise HTTPException(
            status_code=404,
            detail="No stored listing exists for this competitor listing, so no snapshot was captured.",
        )
    db.commit()
    db.refresh(snapshot)
    changes = compare_snapshots(previous, snapshot)
    return {"data": {**_snapshot_out(snapshot), "changes": changes}}


@router.get("/competitor-trackings/{tracking_id}/snapshots")
def list_snapshots(
    tracking_id: uuid.UUID,
    organization_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=100),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    tracking = _get_tracking_scoped(tracking_id, org, db)
    rows = (
        db.query(CompetitorSnapshot)
        .filter_by(organization_id=org.id, tracking_id=tracking.id)
        .order_by(CompetitorSnapshot.captured_at.desc())
        .limit(limit)
        .all()
    )
    return {"data": [_snapshot_out(row) for row in rows]}


@router.get("/competitor-trackings/{tracking_id}/changes")
def list_changes(
    tracking_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    tracking = _get_tracking_scoped(tracking_id, org, db)
    snapshots = (
        db.query(CompetitorSnapshot)
        .filter_by(organization_id=org.id, tracking_id=tracking.id)
        .order_by(CompetitorSnapshot.captured_at)
        .all()
    )
    changes = []
    previous = None
    for snapshot in snapshots:
        for change in compare_snapshots(previous, snapshot):
            changes.append({**change, "captured_at": snapshot.captured_at.isoformat(), "snapshot_id": str(snapshot.id)})
        previous = snapshot
    return {"data": changes}


@router.get("/competitor-alerts")
def list_alerts(
    organization_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=100),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    """Latest detected changes across enabled trackings, newest first."""
    trackings = db.query(CompetitorTracking).filter_by(organization_id=org.id, enabled=True).all()
    alerts = []
    for tracking in trackings:
        snapshots = (
            db.query(CompetitorSnapshot)
            .filter_by(organization_id=org.id, tracking_id=tracking.id)
            .order_by(CompetitorSnapshot.captured_at.desc())
            .limit(2)
            .all()
        )
        if len(snapshots) < 2:
            continue
        current, previous = snapshots[0], snapshots[1]
        for change in compare_snapshots(previous, current):
            alerts.append(
                {
                    **change,
                    "tracking_id": str(tracking.id),
                    "provider": tracking.provider,
                    "provider_listing_id": tracking.provider_listing_id,
                    "captured_at": current.captured_at.isoformat(),
                }
            )
    alerts.sort(key=lambda row: row["captured_at"], reverse=True)
    return {"data": alerts[:limit]}


@router.get("/competitor-trackings/{tracking_id}/report")
def tracking_report(
    tracking_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    tracking = _get_tracking_scoped(tracking_id, org, db)
    snapshots = (
        db.query(CompetitorSnapshot)
        .filter_by(organization_id=org.id, tracking_id=tracking.id)
        .order_by(CompetitorSnapshot.captured_at)
        .all()
    )
    prices = [snapshot.price_minor for snapshot in snapshots if snapshot.price_minor is not None]
    changes = []
    previous = None
    for snapshot in snapshots:
        for change in compare_snapshots(previous, snapshot):
            changes.append({**change, "captured_at": snapshot.captured_at.isoformat()})
        previous = snapshot
    return {
        "data": {
            "tracking": _tracking_out(tracking, snapshots[-1] if snapshots else None),
            "snapshots": [_snapshot_out(row) for row in snapshots],
            "changes": changes,
            "price_history": [
                {"price_minor": snapshot.price_minor, "captured_at": snapshot.captured_at.isoformat()}
                for snapshot in snapshots
            ],
            "lowest_price_minor": min(prices) if prices else None,
            "highest_price_minor": max(prices) if prices else None,
            "review_data_available": any(
                snapshot.review_count is not None or snapshot.average_rating is not None for snapshot in snapshots
            ),
            "review_note": "Review data is unavailable unless the provider returns it through a permitted source.",
        }
    }
