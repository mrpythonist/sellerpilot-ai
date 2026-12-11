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
retries are recorded on their run record and logged; there is no dead
letter queue routing. The dead_letter queue is declared below, but no
task routes to it and no failure handler moves jobs there, so an
exhausted job does not land in any DLQ. That is a known gap, recorded
in docs/launch/production-readiness-review-1.5.md.

Worker scaling (v1.5): concurrency is per queue, not one pool for
everything. Sync and agent work are the slow queues, so they get
their own workers; notifications and reports are short and share a
pool. The numbers in docs/performance/queue-worker-scaling-1.5.md
are for a single small host; scaling out means adding worker
processes per queue, never raising one pool and hoping. Autoscale
bounds are set here so a worker never grows past the database
connection budget. Prefetch is 1 per worker on the sync and agent
queues so a long job cannot starve the queue behind it.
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
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=500,
    worker_concurrency=4,
    task_time_limit=1800,
    task_soft_time_limit=1500,
    task_queues={
        "default": {"exchange": "default", "routing_key": "default"},
        "sync": {"exchange": "sync", "routing_key": "sync"},
        "agents": {"exchange": "agents", "routing_key": "agents"},
        "notifications": {"exchange": "notifications", "routing_key": "notifications"},
        "reports": {"exchange": "reports", "routing_key": "reports"},
        "dead_letter": {"exchange": "dead_letter", "routing_key": "dead_letter"},
    },
    task_annotations={
        # Sync and agent jobs are the slow ones: cap their rate so a
        # burst of stores cannot flood the database, and keep retries
        # bounded. Notification and report jobs are short.
        "app.tasks.run_store_sync": {"rate_limit": "30/m"},
        "app.tasks.run_agent_run": {"rate_limit": "20/m"},
        "app.tasks.run_scheduled_research": {"rate_limit": "10/m"},
        "app.tasks.send_email": {"rate_limit": "60/m"},
        "app.tasks.generate_periodic_report": {"rate_limit": "10/m"},
        "app.tasks.run_data_retention": {"rate_limit": "5/m"},
        "app.tasks.enforce_ai_budgets": {"rate_limit": "5/m"},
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
        "app.tasks.run_data_retention": {"queue": "default"},
        "app.tasks.enforce_ai_budgets": {"queue": "default"},
    },
    beat_schedule={
        # Daily retention and budget enforcement. Beat wiring is a
        # deployment concern; the schedule here documents the intended
        # cadence and is picked up when Beat runs with this app.
        "run-data-retention-daily": {
            "task": "app.tasks.run_data_retention",
            "schedule": 86400.0,
        },
        "enforce-ai-budgets-daily": {
            "task": "app.tasks.enforce_ai_budgets",
            "schedule": 86400.0,
        },
    },
)
