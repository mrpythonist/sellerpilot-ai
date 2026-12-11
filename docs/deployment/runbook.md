# Production deployment runbook

This runbook documents the deployment steps. It is documentation, not a deployment: no
production host exists yet, and nothing here has been run against production. The open items
are listed in [production-readiness-checklist.md](production-readiness-checklist.md).

## 1. Prerequisites (all open)

- A production host or cloud account, with a domain and TLS certificate.
- A managed PostgreSQL 16 database and a managed Redis instance.
- A secret store for `SECRET_KEY`, `TOKEN_ENCRYPTION_KEY`, Stripe keys, marketplace OAuth
  credentials, and the LLM key.
- An alerting provider and an error tracking provider.
- A real mailer (SMTP host, credentials, verified sender domain).

## 2. Build

Docker is the deployment path. Dockerfiles exist at `apps/api/Dockerfile` and
`apps/web/Dockerfile`, and `docker-compose.yml` defines Postgres, Redis, API, worker, and web
services. Docker is not installed on the build VM, so no image has been built and no Compose
run has been verified. Build on a machine with Docker:

```bash
docker compose build
docker compose up -d postgres redis
```

## 3. Configure

Copy `.env.example` to `.env` and set every value. Required values that must never stay at
their placeholders:

- `SECRET_KEY`: a long random secret.
- `TOKEN_ENCRYPTION_KEY`: a base64 32-byte key.
- `DATABASE_URL`: the managed PostgreSQL URL.
- `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`: the managed Redis URLs.
- `STRIPE_SECRET_KEY`: a test key first; live keys are refused by design until the billing
  decision changes.
- Marketplace OAuth credentials per provider.
- `LLM_API_KEY` and `LLM_MODEL` when live agent runs are wanted; without them agents run on
  the stub provider.
- `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM` for real mail.
- `ERROR_TRACKING_PROVIDER` when an error tracking provider is connected; empty means log only.

## 4. Migrate

```bash
cd apps/api
alembic upgrade head
```

Verify the head revision is 0007 and the table count matches the migration notes. Never run
`alembic downgrade` on production data without a backup taken first.

## 5. Start services

```bash
docker compose up -d
```

Services: web (Next.js), api (FastAPI), worker (Celery, queues default, sync, agents,
notifications, reports). Check `GET /health` returns ok and `GET /health/ready` returns
ready with database ok and redis ok.

## 6. Schedule background work

Celery Beat wiring is a deployment concern: the tasks exist (`send_daily_summary`,
`send_weekly_report`, `generate_periodic_report`, `apply_pending_downgrades`,
`check_alert_rules`, `recompute_inventory_alerts`, `run_scheduled_research`,
`run_inventory_threshold_check`, `run_scheduled_listing_analysis`), but no Beat schedule
exists in this repository. Create the Beat schedule in deployment, one entry per task, and
record it here when it exists.

## 7. Verify

- Register, verify email through the real mailer, log in, create an organization.
- Connect a real test store and run a sync; check the capability registry shows the operation
  as verified only after a real run.
- Run an agent with a live LLM key and confirm the run, decision, approval, and verification
  rows.
- Place a test subscription with a Stripe test card and confirm the invoice totals match the
  configured price.
- Trigger a test alert rule and confirm the notification arrives.

## 8. Roll back

Keep the previous image tagged. To roll back: stop the services, start the previous image,
and run `alembic downgrade` only to the revision that matches that image, after a backup.
Never downgrade across a migration that dropped a column or table without restoring from
backup first.
