"""In-app and email notifications (v1.2.1).

Delivery tracking is honest: a delivery row is marked delivered only
when the channel actually accepted the message. In-app delivery means
the notification row was written. Email delivery means send_mail
returned without error, which in development writes to the dev outbox
file; no real email is sent in development, and production with the
dev provider raises MailError, which is recorded as a failed delivery,
not a delivered one.
"""

from sqlalchemy.orm import Session

from .database import utcnow
from .logging_config import get_logger
from .mail import MailError, send_mail
from .models import (
    Notification,
    NotificationDelivery,
    NotificationPreference,
    Organization,
    OrganizationMembership,
    User,
)

logger = get_logger(__name__)


def get_or_create_preferences(db: Session, org: Organization, user: User) -> NotificationPreference:
    prefs = db.query(NotificationPreference).filter_by(organization_id=org.id, user_id=user.id).first()
    if prefs is None:
        prefs = NotificationPreference(organization_id=org.id, user_id=user.id)
        db.add(prefs)
        db.flush()
    return prefs


def _email_recipients(db: Session, org: Organization, user_id=None) -> list[User]:
    query = (
        db.query(User)
        .join(OrganizationMembership, OrganizationMembership.user_id == User.id)
        .filter(OrganizationMembership.organization_id == org.id)
    )
    if user_id is not None:
        query = query.filter(User.id == user_id)
    return query.all()


def _email_allowed(prefs: NotificationPreference | None, notification_type: str, severity: str) -> bool:
    if prefs is None:
        return True
    if not prefs.email_enabled:
        return False
    if severity == "critical" and not prefs.critical_alerts:
        return False
    categories = prefs.categories_json or {}
    if categories.get(notification_type) is False:
        return False
    return True


def notify(
    db: Session,
    org: Organization,
    *,
    notification_type: str,
    severity: str,
    title: str,
    body: str,
    user_id=None,
    related_type: str | None = None,
    related_id: str | None = None,
) -> Notification:
    """Create a notification and deliver it on the enabled channels.

    The caller commits. In-app delivery is recorded delivered when
    the row is written. Email delivery is attempted for each member
    whose preferences allow it; each attempt gets its own delivery
    row, delivered only when send_mail returns without error.
    """
    notification = Notification(
        organization_id=org.id,
        user_id=user_id,
        notification_type=notification_type,
        severity=severity,
        title=title,
        body=body,
        related_type=related_type,
        related_id=related_id,
    )
    db.add(notification)
    db.flush()

    recipients = _email_recipients(db, org, user_id)
    in_app_done = False
    for recipient in recipients:
        prefs = get_or_create_preferences(db, org, recipient)
        if prefs.in_app_enabled and not in_app_done:
            db.add(
                NotificationDelivery(
                    notification_id=notification.id,
                    channel="in_app",
                    status="delivered",
                    provider_ref="in_app",
                    delivered_at=utcnow(),
                )
            )
            in_app_done = True
        if _email_allowed(prefs, notification_type, severity):
            delivery = NotificationDelivery(notification_id=notification.id, channel="email", status="pending")
            db.add(delivery)
            db.flush()
            subject = f"[SellerPilot AI] {title}"
            email_body = f"{title}\n\n{body}\n\nOrganization: {org.name}\n"
            try:
                send_mail(recipient.email, subject, email_body)
                delivery.status = "delivered"
                delivery.provider_ref = "dev-outbox"
                delivery.delivered_at = utcnow()
            except MailError as exc:
                delivery.status = "failed"
                delivery.error_message = str(exc)
                logger.error("notification email failed", extra={"to": recipient.email})
    if not recipients and user_id is None:
        db.add(
            NotificationDelivery(
                notification_id=notification.id,
                channel="in_app",
                status="delivered",
                provider_ref="in_app",
                delivered_at=utcnow(),
            )
        )
    db.flush()
    return notification


def notify_payment_failed(
    db: Session, org: Organization, *, detail: str, related_id: str | None = None
) -> Notification:
    return notify(
        db,
        org,
        notification_type="payment_failed",
        severity="critical",
        title="A payment failed",
        body=(
            "A payment for your SellerPilot AI subscription failed. "
            "Your subscription is now past due. "
            f"Details: {detail} "
            "Update your payment method to restore the subscription."
        ),
        related_type="payment_attempt",
        related_id=related_id,
    )


def notify_usage_limit(
    db: Session, org: Organization, *, metric: str, used: int, limit: int, plan_name: str
) -> Notification:
    return notify(
        db,
        org,
        notification_type="usage_limit_exceeded",
        severity="warning",
        title=f"Plan limit reached: {metric}",
        body=(
            f"Your organization has used {used} of {limit} {metric} on the {plan_name} plan. "
            "Further use of this is blocked until you upgrade the plan."
        ),
        related_type="usage",
        related_id=metric,
    )
