"""Notification endpoints (v1.2.1).

Lists the notification history with delivery tracking, marks
notifications read, and manages per-user preferences. Delivery rows
show what actually happened on each channel: delivered only when the
channel accepted the message.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db, utcnow
from ..deps import get_current_user, get_organization
from ..models import Notification, NotificationDelivery, Organization, User
from ..notifications import get_or_create_preferences
from ..schemas import NotificationPreferencesIn

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


def _notification_out(notification: Notification, db: Session) -> dict:
    deliveries = (
        db.query(NotificationDelivery)
        .filter_by(notification_id=notification.id)
        .order_by(NotificationDelivery.attempted_at)
        .all()
    )
    return {
        "id": str(notification.id),
        "notification_type": notification.notification_type,
        "severity": notification.severity,
        "title": notification.title,
        "body": notification.body,
        "related_type": notification.related_type,
        "related_id": notification.related_id,
        "status": notification.status,
        "created_at": notification.created_at,
        "read_at": notification.read_at,
        "deliveries": [
            {
                "channel": delivery.channel,
                "status": delivery.status,
                "provider_ref": delivery.provider_ref,
                "error_message": delivery.error_message,
                "attempted_at": delivery.attempted_at,
                "delivered_at": delivery.delivered_at,
            }
            for delivery in deliveries
        ],
    }


def _preferences_out(prefs) -> dict:
    return {
        "email_enabled": prefs.email_enabled,
        "in_app_enabled": prefs.in_app_enabled,
        "daily_summary": prefs.daily_summary,
        "weekly_report": prefs.weekly_report,
        "critical_alerts": prefs.critical_alerts,
        "categories": prefs.categories_json or {},
    }


@router.get("")
def list_notifications(
    organization_id: uuid.UUID,
    unread_only: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    query = db.query(Notification).filter_by(organization_id=org.id)
    if unread_only:
        query = query.filter_by(status="unread")
    notifications = query.order_by(Notification.created_at.desc()).limit(limit).all()
    unread_count = db.query(Notification).filter_by(organization_id=org.id, status="unread").count()
    return {
        "data": [_notification_out(notification, db) for notification in notifications],
        "unread_count": unread_count,
    }


@router.post("/{notification_id}/read")
def mark_notification_read(
    notification_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    notification = db.query(Notification).filter_by(id=notification_id, organization_id=org.id).first()
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notification.status = "read"
    notification.read_at = utcnow()
    db.commit()
    return {"data": _notification_out(notification, db)}


@router.post("/read-all")
def mark_all_notifications_read(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    updated = (
        db.query(Notification)
        .filter_by(organization_id=org.id, status="unread")
        .update({"status": "read", "read_at": utcnow()}, synchronize_session=False)
    )
    db.commit()
    return {"data": {"marked_read": updated}}


@router.get("/preferences")
def get_preferences(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prefs = get_or_create_preferences(db, org, user)
    db.commit()
    return {"data": _preferences_out(prefs)}


@router.patch("/preferences")
def update_preferences(
    payload: NotificationPreferencesIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prefs = get_or_create_preferences(db, org, user)
    if payload.email_enabled is not None:
        prefs.email_enabled = payload.email_enabled
    if payload.in_app_enabled is not None:
        prefs.in_app_enabled = payload.in_app_enabled
    if payload.daily_summary is not None:
        prefs.daily_summary = payload.daily_summary
    if payload.weekly_report is not None:
        prefs.weekly_report = payload.weekly_report
    if payload.critical_alerts is not None:
        prefs.critical_alerts = payload.critical_alerts
    if payload.categories_json is not None:
        prefs.categories_json = payload.categories_json
    db.commit()
    return {"data": _preferences_out(prefs)}
