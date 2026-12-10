# ADR 0001: Celery over Dramatiq for background jobs

Date: 2026-12-10
Status: Accepted in v0.2

## Context

SellerPilot AI needs background jobs for marketplace synchronisation, agent
runs, notifications, and reports. The v0.1 design left the choice between
Celery and Dramatiq open, with the condition that jobs are plain functions
with typed inputs, idempotency keys, and bounded retries, so the design
works with either.

## Decision

Use Celery, backed by Redis, with queues named default, sync, agents,
notifications, and reports.

## Reasons

- Celery is mature and widely used, with documented behaviour for the
  failure modes this platform needs: retries with backoff, dead letter
  handling, task routing, and monitoring.
- Celery Beat covers scheduled work (inventory checks, supplier checks,
  daily summaries, weekly reports) without a separate scheduler.
- The Redis broker and result backend are already in the stack, so no new
  infrastructure is needed.
- Dramatiq is simpler and faster for small workloads, and has a cleaner
  API, but it has a smaller ecosystem and fewer built in tools for
  scheduling and monitoring at the scale this platform is designed for.

## Consequences

- The worker is heavier than a Dramatiq worker and needs more
  configuration, recorded in apps/api/app/celery_app.py.
- Job functions stay plain and retry safe, so the choice can be revisited
  without rewriting the jobs if Celery proves too heavy in practice.
