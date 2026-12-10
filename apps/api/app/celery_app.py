"""Celery application.

Celery was chosen over Dramatiq in v0.2. See
docs/decisions/0001-celery-vs-dramatiq.md for the reasons: mature
ecosystem, built in retries with backoff, scheduled work through Beat,
and a larger community around the failure modes this platform needs
(dead letter handling, monitoring, priority queues). Dramatiq is
simpler and faster for small workloads, and the job functions in this
codebase are plain functions with typed inputs and idempotency keys, so
the choice can be revisited without rewriting the jobs.

Queues: default, sync, agents, notifications, reports. Jobs are safe
to retry: they check stored state before acting. Jobs that exhaust
retries go to the dead letter queue for inspection, not silently dropped.
"""

from celery import Celery

from .config import settings

celery_app = Celery(
    "sellerpilot",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_default_queue="default",
    task_queues={
        "default": {"exchange": "default", "routing_key": "default"},
        "sync": {"exchange": "sync", "routing_key": "sync"},
        "agents": {"exchange": "agents", "routing_key": "agents"},
        "notifications": {"exchange": "notifications", "routing_key": "notifications"},
        "reports": {"exchange": "reports", "routing_key": "reports"},
    },
    task_routes={
        "app.tasks.send_email": {"queue": "notifications"},
        "app.tasks.healthcheck": {"queue": "default"},
        "app.tasks.run_store_sync": {"queue": "sync"},
        "app.tasks.process_webhook": {"queue": "default"},
        "app.tasks.run_agent_run": {"queue": "agents"},
        "app.tasks.run_scheduled_research": {"queue": "agents"},
        "app.tasks.recompute_inventory_alerts": {"queue": "default"},
        "app.tasks.send_daily_summary": {"queue": "reports"},
        "app.tasks.send_weekly_report": {"queue": "reports"},
        "app.tasks.generate_periodic_report": {"queue": "reports"},
        "app.tasks.apply_pending_downgrades": {"queue": "default"},
    },
)
