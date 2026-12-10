"""Background tasks.

Every task checks stored state before acting and is safe to retry.
A task that fails permanently is not retried forever; it is recorded
and moved to the dead letter queue by the worker configuration.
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
