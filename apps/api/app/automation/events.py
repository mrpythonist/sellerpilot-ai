"""Event intake and dispatch (v1.1).

Events are stored first, then processed. The dedupe key stops the
same imported event from starting the same workflow twice. Processing
matches enabled rules for the event type, and each matching rule
starts its workflow with the event payload as context. An event that
matches no rule is marked processed with that noted in its payload;
it is not an error.
"""

import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models import AutomationEvent, AutomationSettings, Organization
from .rules import match_rules


def dedupe_key(organization_id, event_type: str, source_type: str, source_id: str | None, payload: dict) -> str:
    raw = json.dumps(
        {
            "organization_id": str(organization_id),
            "event_type": event_type,
            "source_type": source_type,
            "source_id": source_id,
            "payload": payload,
        },
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def record_event(
    db: Session,
    org: Organization,
    *,
    event_type: str,
    source_type: str = "manual",
    source_id: str | None = None,
    payload: dict | None = None,
) -> tuple[AutomationEvent, bool]:
    """Store an event, or return the existing one when it is a duplicate.

    Returns (event, created). A duplicate is returned unchanged and is
    not processed again.
    """
    payload = payload or {}
    key = dedupe_key(org.id, event_type, source_type, source_id, payload)
    existing = db.query(AutomationEvent).filter_by(organization_id=org.id, dedupe_key=key).first()
    if existing is not None:
        return existing, False
    event = AutomationEvent(
        organization_id=org.id,
        event_type=event_type,
        source_type=source_type,
        source_id=source_id,
        payload_json=payload,
        dedupe_key=key,
        status="pending",
    )
    db.add(event)
    db.flush()
    return event, True


def process_event(db: Session, org: Organization, event: AutomationEvent, user=None) -> list:
    """Match rules for an event and start the matching workflows.

    Returns the workflow runs started. Automation can be switched off
    for the organization; in that case the event is skipped and no
    workflow starts. The import is local to avoid a circular import:
    workflows depend on events only through this function.
    """
    from .workflows import run_workflow

    settings = db.query(AutomationSettings).filter_by(organization_id=org.id).first()
    if settings is not None and not settings.enabled:
        event.status = "skipped"
        event.processed_at = datetime.now(timezone.utc)
        db.flush()
        return []
    context = dict(event.payload_json or {})
    context.setdefault("event_type", event.event_type)
    rules = match_rules(db, org.id, event.event_type, context)
    runs = []
    try:
        for rule in rules:
            action = rule.action_json or {}
            workflow_name = action.get("workflow")
            if not workflow_name:
                continue
            inputs = dict(action.get("inputs") or {})
            inputs.update(context)
            run = run_workflow(
                db,
                org,
                workflow_name,
                trigger="event",
                inputs=inputs,
                event_id=event.id,
                user=user,
            )
            runs.append(run)
        event.status = "processed"
        event.processed_at = datetime.now(timezone.utc)
        db.flush()
    except Exception as exc:  # noqa: BLE001 - recorded on the event, not swallowed
        db.rollback()
        event.status = "failed"
        event.error_message = str(exc)
        db.flush()
        raise
    return runs
