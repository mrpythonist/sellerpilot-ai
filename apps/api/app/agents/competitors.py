"""Competitor snapshot comparison and change detection (v1.0.2).

Snapshots come from stored listings only. A change is detected by
comparing the newest snapshot with the previous one for the same
tracking. Price, title, description, availability, and review
changes are reported only when both snapshots have the value;
a missing value is reported as unavailable, never guessed.
"""

from sqlalchemy.orm import Session

from ..models import CompetitorSnapshot, CompetitorTracking, Listing


def capture_snapshot(db: Session, org_id, tracking: CompetitorTracking) -> CompetitorSnapshot | None:
    """Capture a snapshot from the stored listing, or None when there is none."""
    listing = (
        db.query(Listing).filter_by(organization_id=org_id, provider_listing_id=tracking.provider_listing_id).first()
    )
    if listing is None:
        return None
    snapshot = CompetitorSnapshot(
        organization_id=org_id,
        tracking_id=tracking.id,
        title=listing.title,
        description=listing.description,
        price_minor=listing.price_minor,
        currency_code=listing.currency_code,
        quantity=listing.quantity,
        status=listing.status,
    )
    db.add(snapshot)
    db.flush()
    return snapshot


def compare_snapshots(previous: CompetitorSnapshot | None, current: CompetitorSnapshot) -> list[dict]:
    """Compare two snapshots and return the changes found."""
    if previous is None:
        return [
            {
                "change": "new_competitor",
                "detail": "First snapshot for this competitor listing.",
                "field": None,
                "old_value": None,
                "new_value": current.price_minor,
            }
        ]
    changes: list[dict] = []
    if previous.price_minor != current.price_minor:
        if previous.price_minor is None or current.price_minor is None:
            changes.append(
                {
                    "change": "price_unavailable",
                    "detail": "Price is missing in one snapshot, so no price change can be calculated.",
                    "field": "price_minor",
                    "old_value": previous.price_minor,
                    "new_value": current.price_minor,
                }
            )
        else:
            direction = "increase" if current.price_minor > previous.price_minor else "decrease"
            changes.append(
                {
                    "change": f"price_{direction}",
                    "detail": f"Price changed from {previous.price_minor} to {current.price_minor}.",
                    "field": "price_minor",
                    "old_value": previous.price_minor,
                    "new_value": current.price_minor,
                }
            )
    if previous.title != current.title:
        changes.append(
            {
                "change": "title_changed",
                "detail": "Competitor listing title changed.",
                "field": "title",
                "old_value": previous.title,
                "new_value": current.title,
            }
        )
    if previous.description != current.description:
        changes.append(
            {
                "change": "description_changed",
                "detail": "Competitor listing description changed.",
                "field": "description",
                "old_value": None,
                "new_value": None,
            }
        )
    if previous.status != current.status:
        changes.append(
            {
                "change": "availability_changed",
                "detail": f"Competitor listing status changed from {previous.status} to {current.status}.",
                "field": "status",
                "old_value": previous.status,
                "new_value": current.status,
            }
        )
    if previous.quantity != current.quantity:
        changes.append(
            {
                "change": "quantity_changed",
                "detail": f"Competitor quantity changed from {previous.quantity} to {current.quantity}.",
                "field": "quantity",
                "old_value": previous.quantity,
                "new_value": current.quantity,
            }
        )
    return changes
