# Recovery procedures (v1.5)

This document extends `docs/deployment/backup-restore.md`. It
records the recovery procedures and the local tests that prove the
procedure works. A live production backup does not exist; the
procedures below are documented and tested locally only.

## Backup

- SQLite (local development and tests): copy the database file
  while the application is stopped. The test in
  `scripts/backup_restore_test.py` does exactly this.
- PostgreSQL: `pg_dump -d <database> -f <backup.sql>`. The same
  script runs this when `pg_dump` and `psql` are available and the
  current OS user has a matching database role. On the build VM the
  script ran as the root OS user with a matching superuser role.
- Production backups are a deployment concern: daily scheduled
  backups with point in time recovery where the host supports it.
  No production backup schedule exists yet.

## Restore

- SQLite: stop the application, copy the backup file over the live
  file, start the application, verify the row counts.
- PostgreSQL: drop and recreate the empty database, then
  `psql -d <database> -f <backup.sql>`, then verify the row counts
  and run `alembic current` to confirm the migration revision.
- After any restore, run the health endpoint and the readiness
  endpoint. A restore that leaves the migration revision behind the
  code is not a good restore: run `alembic upgrade head` before
  starting the application.

## Recovery testing (v1.5)

`scripts/backup_restore_test.py` was run 2026-12-11. Results:

- SQLite: seeded 1 organization, 1 store, 1 product, 1 order, 1
  invoice; backup file 1,839,104 bytes; live file deleted; restored
  from the backup; counts after restore match counts before backup
  exactly (1, 1, 1, 1, 1). Match: true.
- PostgreSQL 16: seeded the same 1, 1, 1, 1, 1 counts; `pg_dump`
  backup 224,664 bytes; database dropped and recreated; restored
  with `psql`; counts after restore match. Match: true.

## What recovery does not cover

- Recovery of a production database, because no production
  database exists.
- Recovery of marketplace, Stripe, or mailer state. Those are
  separate systems; a database restore does not restore them.
- Recovery of the in-memory LangGraph checkpointer or the in-memory
  rate limiter. A restart loses both. Agent runs that were
  `waiting_approval` when the process died keep their stored
  decision and approval rows, and the engine falls back to those
  rows on resume, but the in-memory checkpoint itself is gone.
- Recovery of files outside the database (uploaded product images
  are stored by URL, not as files, so there is nothing to restore
  there; the dev outbox file is not production data).

## Incident procedure

1. Stop the application and the workers.
2. Confirm what was lost: database, files, or both.
3. Restore the database from the latest backup using the steps
   above, and verify the counts.
4. Run `alembic current` and `alembic upgrade head` if needed.
5. Start the application, check `/health/ready`, and confirm the
   readiness endpoint answers.
6. Check the audit log and the alert rules for failed agent runs,
   failed syncs, and pending approvals from the outage window.
7. Write down what happened and what was restored, in the incident
   record, before resuming normal operation.
