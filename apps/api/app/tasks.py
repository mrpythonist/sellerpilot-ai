"""Background tasks.

Every task checks stored state before acting and is safe to retry.
A task that fails permanently is not retried forever; the failure is
recorded on the run record and logged. There is no dead letter queue
routing: the dead_letter queue is declared in the Celery config, but
no task routes there and no failure handler moves jobs to it.
"""

from .celery_app import celery_app
from .database import SessionLocal
from .logging_config import get_logger
from .mail import send_mail

logger = get_logger(__name__)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60, queue="notifications")
def send_email(self, to_email: str, subject: str, body: str):
    try:
        send_mail(to_email, subject, body)
    except Exception as exc:
        logger.error("send_email task failed", extra={"to": to_email})
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=30, queue="default")
def healthcheck(self):
    logger.info("celery healthcheck task ran")
    return {"status": "ok"}


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60, queue="sync")
def run_store_sync(self, sync_run_id: str, store_id: str, sync_type: str):
    """Run one store sync in the worker.

    The run record already exists (created by the API). The job loads
    it, executes the sync, and records the result. A failure here is
    recorded on the run, not retried forever.
    """
    from .integrations.sync import execute_sync
    from .models import Store, SyncRun

    db = SessionLocal()
    try:
        run = db.get(SyncRun, sync_run_id)
        store = db.get(Store, store_id)
        if run is None or store is None:
            logger.error("sync job has no run or store", extra={"sync_run_id": sync_run_id})
            return {"status": "missing"}
        execute_sync(db, store, run)
        return {"status": run.status, "sync_run_id": str(run.id)}
    except Exception as exc:
        logger.error("sync job failed", extra={"sync_run_id": sync_run_id})
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60, queue="default")
def process_webhook(self, webhook_id: str):
    """Process one stored webhook.

    Marks the webhook processed. A webhook whose event type triggers
    a sync enqueues a sync for its store; other events are recorded
    and left for the agent versions that consume them.
    """
    from .integrations.sync import create_sync_run
    from .integrations.webhooks import webhook_triggers_sync
    from .models import Store, WebhookReceived

    db = SessionLocal()
    try:
        webhook = db.get(WebhookReceived, webhook_id)
        if webhook is None:
            logger.error("webhook job has no webhook", extra={"webhook_id": webhook_id})
            return {"status": "missing"}
        if not webhook.signature_verified:
            logger.error("webhook job skipped unverified webhook", extra={"webhook_id": webhook_id})
            return {"status": "skipped_unverified"}
        if webhook.processed_at is not None:
            return {"status": "already_processed"}
        from .database import utcnow

        webhook.processed_at = utcnow()
        db.commit()
        if webhook.store_id and webhook_triggers_sync(webhook.event_type):
            store = db.get(Store, webhook.store_id)
            if store is not None:
                run = create_sync_run(db, store, "full")
                run_store_sync.delay(str(run.id), str(store.id), "full")
        return {"status": "processed"}
    except Exception as exc:
        logger.error("webhook job failed", extra={"webhook_id": webhook_id})
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=60, queue="default")
def recompute_inventory_alerts(self, organization_id: str):
    """Recompute inventory alerts and reorder recommendations (v0.9).

    Runs the same idempotent service the API endpoint uses, from
    stored levels, movements, and orders only.
    """
    import uuid

    from .models import Organization
    from .routers.inventory import recompute_alerts

    db = SessionLocal()
    try:
        org = db.get(Organization, uuid.UUID(organization_id))
        if org is None:
            logger.error("inventory recompute has no organization", extra={"organization_id": organization_id})
            return {"status": "missing"}
        result = recompute_alerts(db, org)
        return {"status": "completed", **result}
    except Exception as exc:
        logger.error("inventory recompute failed", extra={"organization_id": organization_id})
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=60, queue="agents")
def run_agent_run(self, run_id: str):
    """Run one agent run in the worker.

    The run record already exists (created by the API or by a
    scheduled job). The engine loads it, executes the graph, and
    records the result. A failure here is recorded on the run, not
    retried forever.
    """
    import uuid

    from .agents.engine import AgentEngine
    from .models import AgentRun, Organization

    db = SessionLocal()
    try:
        run = db.get(AgentRun, uuid.UUID(run_id))
        if run is None:
            logger.error("agent job has no run", extra={"run_id": run_id})
            return {"status": "missing"}
        org = db.get(Organization, run.organization_id)
        if org is None:
            logger.error("agent job has no organization", extra={"run_id": run_id})
            return {"status": "missing"}
        engine = AgentEngine(db, org, run)
        engine.execute()
        return {"status": run.status, "run_id": str(run.id)}
    except Exception as exc:
        logger.error("agent job failed", extra={"run_id": run_id})
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=60, queue="agents")
def run_scheduled_research(self, organization_id: str):
    """Run scheduled product research for one organization (v1.0.1).

    Only runs when the product research agent has a schedule
    configured. The schedule string is stored on the agent config;
    Celery Beat wiring for it is a deployment concern, not a code
    change here.
    """
    import uuid

    from .agents.engine import get_or_create_config, start_agent_run
    from .models import Organization

    db = SessionLocal()
    try:
        org = db.get(Organization, uuid.UUID(organization_id))
        if org is None:
            logger.error("scheduled research has no organization", extra={"organization_id": organization_id})
            return {"status": "missing"}
        config = get_or_create_config(db, org, "product_research")
        if not config.enabled or not config.schedule:
            return {"status": "skipped", "reason": "No schedule is configured for the product research agent."}
        run = start_agent_run(db, org, "product_research", trigger="schedule", inputs={})
        return {"status": run.status, "run_id": str(run.id)}
    except Exception as exc:
        logger.error("scheduled research failed", extra={"organization_id": organization_id})
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60, queue="agents")
def run_automation_workflow(self, organization_id: str, workflow_name: str, inputs: dict | None = None):
    """Run one automation workflow in the worker (v1.1).

    Workflows only recommend until a human approves, so a worker run
    is safe to retry: it records its decision and waits for approval
    rather than executing a state change.
    """
    import uuid

    from .automation import run_workflow
    from .models import Organization

    db = SessionLocal()
    try:
        org = db.get(Organization, uuid.UUID(organization_id))
        if org is None:
            logger.error("automation workflow has no organization", extra={"organization_id": organization_id})
            return {"status": "missing"}
        run = run_workflow(db, org, workflow_name, trigger="schedule", inputs=inputs or {})
        db.commit()
        return {"status": run.status, "workflow_run_id": str(run.id), "workflow_name": workflow_name}
    except Exception as exc:
        logger.error("automation workflow failed", extra={"organization_id": organization_id})
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60, queue="agents")
def run_inventory_threshold_check(self, organization_id: str):
    """Check stock thresholds and start one reorder workflow per low item (v1.1.1).

    One workflow per low product and store keeps each decision
    traceable to one purchase order. A store with nothing below
    threshold starts no workflow.
    """
    import uuid

    from .automation import run_workflow
    from .automation.inventory_ops import check_stock_thresholds
    from .models import Organization

    db = SessionLocal()
    try:
        org = db.get(Organization, uuid.UUID(organization_id))
        if org is None:
            logger.error("inventory check has no organization", extra={"organization_id": organization_id})
            return {"status": "missing"}
        low = check_stock_thresholds(db, org)
        runs = []
        for item in low:
            run = run_workflow(
                db,
                org,
                "inventory_reorder",
                trigger="schedule",
                inputs={"product_id": item["product_id"], "store_id": item["store_id"]},
            )
            runs.append(str(run.id))
        db.commit()
        return {"status": "ok", "low_levels": len(low), "workflow_runs": runs}
    except Exception as exc:
        logger.error("inventory threshold check failed", extra={"organization_id": organization_id})
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60, queue="agents")
def run_scheduled_listing_analysis(self, organization_id: str):
    """Run the scheduled listing optimization workflow (v1.1.2).

    The workflow scores listings, prepares drafts for the ones below
    the quality threshold, and waits for approval. Beat wiring for
    the schedule is a deployment concern, not a code change here.
    """
    import uuid

    from .automation import run_workflow
    from .models import Organization

    db = SessionLocal()
    try:
        org = db.get(Organization, uuid.UUID(organization_id))
        if org is None:
            logger.error("listing analysis has no organization", extra={"organization_id": organization_id})
            return {"status": "missing"}
        run = run_workflow(db, org, "listing_optimization", trigger="schedule", inputs={})
        db.commit()
        return {"status": run.status, "workflow_run_id": str(run.id)}
    except Exception as exc:
        logger.error("scheduled listing analysis failed", extra={"organization_id": organization_id})
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60, queue="agents")
def process_automation_event_task(self, organization_id: str, event_id: str):
    """Process one stored automation event in the worker (v1.1).

    The event is matched against enabled rules, and each matching
    rule starts its workflow. A duplicate event is never processed
    twice: record_event dedupes on the event key.
    """
    import uuid

    from .automation import process_event
    from .models import AutomationEvent, Organization

    db = SessionLocal()
    try:
        org = db.get(Organization, uuid.UUID(organization_id))
        event = db.get(AutomationEvent, uuid.UUID(event_id))
        if org is None or event is None:
            logger.error("automation event has no organization or event", extra={"event_id": event_id})
            return {"status": "missing"}
        if event.status == "processed":
            return {"status": "already_processed", "event_id": str(event.id)}
        runs = process_event(db, org, event)
        db.commit()
        return {"status": event.status, "event_id": str(event.id), "workflow_runs": [str(run.id) for run in runs]}
    except Exception as exc:
        logger.error("automation event processing failed", extra={"event_id": event_id})
        raise self.retry(exc=exc)


# ---------------------------------------------------------------------------
# Phase 6 (v1.2, v1.2.1): scheduled reports and pending downgrades
# ---------------------------------------------------------------------------


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60, queue="reports")
def send_daily_summary(self, organization_id: str):
    """Build the daily summary report and notify members (v1.2.1).

    Only members with the daily summary preference enabled are
    emailed. Beat wiring for the daily schedule is a deployment
    concern, as in Phases 4 and 5.
    """
    import uuid

    from .models import Organization, OrganizationMembership, User
    from .notifications import get_or_create_preferences, notify
    from .reports import build_report

    db = SessionLocal()
    try:
        org = db.get(Organization, uuid.UUID(organization_id))
        if org is None:
            logger.error("daily summary has no organization", extra={"organization_id": organization_id})
            return {"status": "missing"}
        report = build_report(db, org, "daily_summary", days=1, generated_by="system")
        db.commit()
        members = (
            db.query(User)
            .join(OrganizationMembership, OrganizationMembership.user_id == User.id)
            .filter(OrganizationMembership.organization_id == org.id)
            .all()
        )
        notified = 0
        for member in members:
            prefs = get_or_create_preferences(db, org, member)
            if not prefs.daily_summary:
                continue
            notify(
                db,
                org,
                notification_type="report_ready",
                severity="info",
                title="Your daily summary is ready",
                body="The daily summary report for your stores, agents, and orders is ready.",
                user_id=member.id,
                related_type="report",
                related_id=str(report.id),
            )
            notified += 1
        db.commit()
        return {"status": "generated", "report_id": str(report.id), "notified": notified}
    except Exception as exc:
        logger.error("daily summary failed", extra={"organization_id": organization_id})
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60, queue="reports")
def send_weekly_report(self, organization_id: str):
    """Build the weekly report and notify members (v1.2.1)."""
    import uuid

    from .models import Organization, OrganizationMembership, User
    from .notifications import get_or_create_preferences, notify
    from .reports import build_report

    db = SessionLocal()
    try:
        org = db.get(Organization, uuid.UUID(organization_id))
        if org is None:
            logger.error("weekly report has no organization", extra={"organization_id": organization_id})
            return {"status": "missing"}
        report = build_report(db, org, "weekly_report", days=7, generated_by="system")
        db.commit()
        members = (
            db.query(User)
            .join(OrganizationMembership, OrganizationMembership.user_id == User.id)
            .filter(OrganizationMembership.organization_id == org.id)
            .all()
        )
        notified = 0
        for member in members:
            prefs = get_or_create_preferences(db, org, member)
            if not prefs.weekly_report:
                continue
            notify(
                db,
                org,
                notification_type="report_ready",
                severity="info",
                title="Your weekly report is ready",
                body="The weekly report for your stores, agents, profit, and automation is ready.",
                user_id=member.id,
                related_type="report",
                related_id=str(report.id),
            )
            notified += 1
        db.commit()
        return {"status": "generated", "report_id": str(report.id), "notified": notified}
    except Exception as exc:
        logger.error("weekly report failed", extra={"organization_id": organization_id})
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60, queue="reports")
def generate_periodic_report(self, organization_id: str, report_type: str):
    """Build one report type and notify the organization (v1.2.1).

    report_type is one of profit, inventory, agent_activity,
    automation. The report is computed from stored data only.
    """
    import uuid

    from .models import Organization
    from .notifications import notify
    from .reports import build_report

    db = SessionLocal()
    try:
        org = db.get(Organization, uuid.UUID(organization_id))
        if org is None:
            logger.error("periodic report has no organization", extra={"organization_id": organization_id})
            return {"status": "missing"}
        report = build_report(db, org, report_type, days=30, generated_by="system")
        db.commit()
        notify(
            db,
            org,
            notification_type="report_ready",
            severity="info",
            title=f"Your {report_type.replace('_', ' ')} report is ready",
            body=f"The {report_type.replace('_', ' ')} report was generated from your stored data.",
            related_type="report",
            related_id=str(report.id),
        )
        db.commit()
        return {"status": "generated", "report_id": str(report.id), "report_type": report_type}
    except Exception as exc:
        logger.error("periodic report failed", extra={"organization_id": organization_id})
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60, queue="default")
def apply_pending_downgrades(self):
    """Move scheduled plan downgrades into effect (v1.2).

    Downgrades are scheduled for the end of the current period by
    change_plan; this task applies the ones whose time has come.
    Beat wiring for the schedule is a deployment concern.
    """
    from datetime import datetime, timezone

    from .billing.service import apply_pending_plan
    from .models import Subscription

    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        pending = (
            db.query(Subscription)
            .filter(
                Subscription.pending_plan_id.isnot(None),
                Subscription.pending_plan_effective_at.isnot(None),
                Subscription.pending_plan_effective_at <= now,
            )
            .all()
        )
        applied = 0
        for subscription in pending:
            if apply_pending_plan(db, subscription):
                applied += 1
        db.commit()
        return {"status": "ok", "applied": applied}
    except Exception as exc:
        logger.error("pending downgrades failed")
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=60, queue="notifications")
def check_alert_rules(self, organization_id: str):
    """Evaluate enabled alert rules and notify for triggered ones (v1.3.1).

    Notifications go through the Phase 6 notification engine. No
    live monitoring provider is involved. Beat wiring for the
    schedule is a deployment concern.
    """
    from .database import utcnow
    from .launch.monitoring import evaluate_alert_rules
    from .models import AlertRule, Organization
    from .notifications import notify

    db = SessionLocal()
    try:
        org = db.get(Organization, organization_id)
        if org is None:
            return {"status": "ok", "triggered": 0}
        triggered = evaluate_alert_rules(db, org.id)
        for item in triggered:
            rule = db.get(AlertRule, item["rule_id"])
            if rule is None:
                continue
            notify(
                db,
                org,
                notification_type="alert_rule",
                severity=item["severity"],
                title=f"Alert: {item['name']}",
                body=(
                    f"Alert rule {item['name']} triggered: {item['metric']} is {item['value']}, "
                    f"threshold {item['threshold']}."
                ),
                related_type="alert_rule",
                related_id=item["rule_id"],
            )
            rule.last_triggered_at = utcnow()
        db.commit()
        return {"status": "ok", "triggered": len(triggered)}
    except Exception as exc:
        logger.error("alert rule check failed")
        raise self.retry(exc=exc)


# ---------------------------------------------------------------------------
# Phase 8 (v1.4, v1.4.1): scheduled advanced monitoring
# ---------------------------------------------------------------------------


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60, queue="agents")
def run_advanced_monitoring(self, organization_id: str):
    """Scan stored data for opportunity, demand, and return alerts (v1.4).

    Forecasts are computed on demand through the API, not here: a
    scheduled task has no product to forecast for. Beat wiring for
    the schedule is a deployment concern, as in Phases 4 and 5.
    """
    import uuid

    from .advanced.alerts import scan_opportunities, scan_return_patterns
    from .models import Organization

    db = SessionLocal()
    try:
        org = db.get(Organization, uuid.UUID(organization_id))
        if org is None:
            logger.error("advanced monitoring has no organization", extra={"organization_id": organization_id})
            return {"status": "missing"}
        raised = scan_opportunities(db, org)
        raised.extend(scan_return_patterns(db, org))
        db.commit()
        return {"status": "ok", "raised": len(raised)}
    except Exception as exc:
        logger.error("advanced monitoring failed", extra={"organization_id": organization_id})
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60, queue="agents")
def run_dropshipping_monitoring(self, organization_id: str):
    """Check mapped suppliers for failure signals (v1.4.1).

    Failure alerts come from stored supplier history only. No live
    supplier API is called. Beat wiring for the schedule is a
    deployment concern, as in Phases 4 and 5.
    """
    import uuid

    from .advanced.dropshipping import check_supplier_failures
    from .models import Organization

    db = SessionLocal()
    try:
        org = db.get(Organization, uuid.UUID(organization_id))
        if org is None:
            logger.error("dropshipping monitoring has no organization", extra={"organization_id": organization_id})
            return {"status": "missing"}
        raised = check_supplier_failures(db, org)
        db.commit()
        return {"status": "ok", "raised": len(raised)}
    except Exception as exc:
        logger.error("dropshipping monitoring failed", extra={"organization_id": organization_id})
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=60, queue="default")
def run_data_retention(self, organization_id: str | None = None):
    """Purge log rows past their retention policy (v1.5).

    With an organization id, only that organization is purged. With
    none, every organization with an enabled policy is purged. Only
    audit and integration log rows are ever deleted; business records
    are never touched by retention.
    """
    import uuid

    from .enterprise import run_retention
    from .models import DataRetentionPolicy, Organization

    db = SessionLocal()
    try:
        if organization_id:
            org = db.get(Organization, uuid.UUID(organization_id))
            if org is None:
                return {"status": "missing"}
            return {"status": "ok", "results": [run_retention(db, org.id)]}
        org_ids = [row[0] for row in db.query(DataRetentionPolicy.organization_id).distinct().all()]
        results = [run_retention(db, org_id) for org_id in org_ids]
        return {"status": "ok", "results": results}
    except Exception as exc:
        logger.error("data retention task failed")
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=60, queue="default")
def enforce_ai_budgets(self):
    """Disable agent configs for organizations over their monthly AI
    token budget (v1.5). See enterprise.enforce_ai_budgets. A seller
    re-enables configs by raising the budget; the task never deletes
    a config."""
    from .enterprise import enforce_ai_budgets as _enforce

    db = SessionLocal()
    try:
        return {"status": "ok", "results": _enforce(db)}
    except Exception as exc:
        logger.error("AI budget enforcement task failed")
        raise self.retry(exc=exc)
