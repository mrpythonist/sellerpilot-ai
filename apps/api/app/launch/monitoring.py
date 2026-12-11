"""Monitoring and error alerting (v1.3.1).

Metrics come from stored rows only. Error tracking is a hook: the
provider is configurable through ERROR_TRACKING_PROVIDER, and no
provider is connected by default, so errors are recorded in the
structured log and in the returned payload, never claimed as sent
to a provider. Alert rules are evaluated by the Celery task
check_alert_rules, which notifies through the Phase 6 notification
engine when a rule's threshold is reached.
"""

import logging
from datetime import timedelta

from sqlalchemy.orm import Session

from ..config import settings
from ..database import utcnow
from ..models import (
    AgentRun,
    AlertRule,
    Approval,
    Decision,
    IntegrationLog,
    InventoryAlert,
    Order,
    Product,
    Store,
    Subscription,
    SyncRun,
)

logger = logging.getLogger("sellerpilot.monitoring")


def record_error_event(*, organization_id, error_code: str, message: str, context: dict | None = None) -> dict:
    """Record an error event through the error tracking hook.

    With no provider configured the event is written to the
    structured log only. The return value always says which provider,
    if any, received it, so a caller can never mistake a log line for
    a delivered alert.
    """
    provider = (settings.error_tracking_provider or "").strip().lower()
    payload = {
        "organization_id": str(organization_id) if organization_id else None,
        "error_code": error_code,
        "message": message,
        "context": context or {},
        "provider": provider or "none",
        "recorded_at": utcnow().isoformat(),
    }
    if provider:
        logger.warning("error event recorded for provider %s: %s", provider, error_code)
    else:
        logger.warning("error event recorded (no tracking provider configured): %s", error_code)
    return payload


def compute_metrics(db: Session, organization_id) -> dict:
    """Counts from stored rows only, for the metrics endpoint."""
    since = utcnow() - timedelta(hours=24)
    runs = db.query(AgentRun).filter_by(organization_id=organization_id).all()
    decisions = db.query(Decision).filter_by(organization_id=organization_id).all()
    return {
        "generated_at": utcnow().isoformat(),
        "source": "stored_data_only",
        "stores": db.query(Store).filter_by(organization_id=organization_id).count(),
        "products": db.query(Product).filter_by(organization_id=organization_id).count(),
        "orders": db.query(Order).filter_by(organization_id=organization_id).count(),
        "agent_runs_total": len(runs),
        "agent_runs_completed": sum(1 for r in runs if r.status == "completed"),
        "agent_runs_failed": sum(1 for r in runs if r.status in ("failed", "timed_out")),
        "agent_runs_waiting_approval": sum(1 for r in runs if r.status == "waiting_approval"),
        "tokens_used_total": sum(r.tokens_used or 0 for r in runs),
        "tokens_source": "stub",
        "decisions_total": len(decisions),
        "decisions_verified": sum(1 for d in decisions if d.execution_status == "verified"),
        "approvals_pending": db.query(Approval).filter_by(organization_id=organization_id, status="pending").count(),
        "inventory_alerts_open": db.query(InventoryAlert)
        .filter_by(organization_id=organization_id, status="open")
        .count()
        if hasattr(InventoryAlert, "status")
        else 0,
        "sync_runs_failed_24h": db.query(SyncRun)
        .filter(SyncRun.organization_id == organization_id, SyncRun.status == "failed", SyncRun.created_at >= since)
        .count(),
        "error_log_events_24h": db.query(IntegrationLog)
        .filter(
            IntegrationLog.organization_id == organization_id,
            IntegrationLog.status == "error",
            IntegrationLog.created_at >= since,
        )
        .count(),
        "subscriptions": db.query(Subscription).filter_by(organization_id=organization_id).count(),
        "error_tracking_provider": (settings.error_tracking_provider or "").strip().lower() or "none",
    }


def metric_value(db: Session, organization_id, metric: str) -> int:
    """Current value of one alert rule metric, from stored rows only."""
    since = utcnow() - timedelta(hours=24)
    if metric == "failed_agent_runs":
        return (
            db.query(AgentRun)
            .filter(
                AgentRun.organization_id == organization_id,
                AgentRun.status.in_(("failed", "timed_out")),
                AgentRun.created_at >= since,
            )
            .count()
        )
    if metric == "failed_syncs":
        return (
            db.query(SyncRun)
            .filter(
                SyncRun.organization_id == organization_id,
                SyncRun.status == "failed",
                SyncRun.created_at >= since,
            )
            .count()
        )
    if metric == "pending_approvals":
        return db.query(Approval).filter_by(organization_id=organization_id, status="pending").count()
    if metric == "error_log_events":
        return (
            db.query(IntegrationLog)
            .filter(
                IntegrationLog.organization_id == organization_id,
                IntegrationLog.status == "error",
                IntegrationLog.created_at >= since,
            )
            .count()
        )
    if metric == "token_usage":
        runs = db.query(AgentRun).filter_by(organization_id=organization_id).all()
        return sum(r.tokens_used or 0 for r in runs)
    raise ValueError(f"Unknown alert metric: {metric}")


def evaluate_alert_rules(db: Session, organization_id) -> list[dict]:
    """Evaluate every enabled rule for one organization.

    Returns one entry per triggered rule, with the measured value.
    The caller decides whether to notify; this function sends
    nothing itself.
    """
    triggered = []
    rules = db.query(AlertRule).filter_by(organization_id=organization_id, enabled=True).all()
    for rule in rules:
        value = metric_value(db, organization_id, rule.metric)
        if value >= rule.threshold:
            triggered.append(
                {
                    "rule_id": str(rule.id),
                    "name": rule.name,
                    "metric": rule.metric,
                    "threshold": rule.threshold,
                    "value": value,
                    "severity": rule.severity,
                    "channel": rule.channel,
                }
            )
    return triggered
