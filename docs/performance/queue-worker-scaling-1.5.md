# Queue optimization and background worker scaling (v1.5)

## Queues

Five queues, unchanged from v0.2, plus a dead letter queue declared
in v1.5: default, sync, agents, notifications, reports,
dead_letter. Routing is unchanged: sync jobs to sync, agent jobs to
agents, notifications to notifications, reports to reports,
everything else to default.

Correction (2026-12-11): the dead letter queue is declared only.
Nothing routes to it. No task sets a dead-letter exchange, no
`on_failure` handler or `task_failure` signal moves a failed task
there, and the only mention of `dead_letter` in the codebase is the
queue declaration in `app/celery_app.py`. A task that exhausts its
retries is recorded as failed in the result backend; it is not
moved to the dead letter queue and it is not retried again. The
queue is a reserved name for a future routing rule, not a working
dead letter mechanism. Do not tell an operator to look for failed
jobs in the dead letter queue until that routing exists.

## What changed in v1.5

- `worker_prefetch_multiplier` is 1, so a worker takes one task at
  a time per process on the slow queues. A long sync or agent job
  cannot sit behind a prefetched batch.
- `worker_max_tasks_per_child` is 500, so a worker process is
  recycled after 500 tasks. Long-lived workers accumulate state;
  recycling bounds it.
- `worker_concurrency` defaults to 4. That is a single-host
  default, not a tuned number.
- Task time limits: hard limit 1800 seconds, soft limit 1500
  seconds. A task that runs longer is killed, not left to hold a
  worker forever.
- Rate limits per task (annotations): store sync 30 per minute,
  agent runs 20 per minute, scheduled research 10 per minute, email
  60 per minute, periodic reports 10 per minute, data retention 5
  per minute, AI budget enforcement 5 per minute. The limits cap
  bursts so a flood of stores cannot overwhelm the database. They
  are Celery rate limits, enforced by the worker, not by the API.
- Two new tasks: `run_data_retention` (purges log rows past their
  retention policy) and `enforce_ai_budgets` (disables agent configs
  for organizations over their monthly token budget). Both run on
  the default queue, and both have a daily Beat schedule declared in
  the Celery app config. Beat wiring is a deployment concern: the
  schedule is picked up when Beat runs with this app.

## How to scale

Scaling out means adding worker processes per queue, never raising
one pool and hoping:

- Sync workers: one process per queue worker, concurrency 2 to 4.
  Syncs are I/O bound against marketplace APIs and the database.
- Agent workers: concurrency 2. Agent runs hold a LangGraph graph
  in memory and call the model router; more concurrency per process
  means more memory, not more throughput.
- Notification and report workers: concurrency 4 to 8. These jobs
  are short.
- Autoscale bounds are set by the deployment, not by the app: a
  worker must never grow past the database connection budget. The
  app sets the per-process defaults; the deployment sets the
  process count.

Gap in the default deployment (2026-12-11): `docker-compose.yml`
runs one worker on all five queues
(`celery ... worker -Q default,sync,agents,notifications,reports`),
so the per-queue isolation above does not exist in the default
deployment. One slow sync can still occupy that worker while agent
and notification jobs wait behind it, and the rate limits in
`task_annotations` are per worker, so they bind only as far as that
single worker is concerned. Per-queue workers mean one compose
service (or one process) per queue, each with its own `-Q` and
concurrency, for example a `worker-sync` service with
`-Q sync --concurrency=2` and a `worker-agents` service with
`-Q agents --concurrency=2`. That change was not made here: the
compose file is deployment configuration and Docker is not
installed on the build VM, so the change is unverified either way.

## What was not verified

No worker was run under load in this phase, and no scaled
deployment exists. The Celery app config loads, the tasks are
registered, and the two new tasks run when called directly in
tests. A live worker, a live broker under load, and Beat running on
a schedule are all unverified until there is a deployment to run
them on. Redis was confirmed running on the build VM (PONG) and the
health endpoint reports redis ok, but no Celery worker was started
against it in this phase.
