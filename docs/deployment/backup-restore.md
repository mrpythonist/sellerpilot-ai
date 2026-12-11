# Backup and restore

This document describes the procedures. No live backup exists yet; the production database
itself is an open item. Do not claim backups are running.

## Backup

- **Database:** nightly `pg_dump` of the production PostgreSQL database, stored encrypted in
  object storage, retained 30 days. Verify the dump is not empty before rotating the previous
  one.
- **Object storage (if used for uploads):** versioned bucket with the same retention.
- **Secrets:** the secret store is backed up by the provider; no secret is ever written into a
  database backup or a log.
- **What is never backed up:** `.env` files, dev outbox files, local `test.db` files, and
  `node_modules`.

## Restore

1. Stop the API and worker so no writes happen during the restore.
2. Restore the dump into a fresh database and run `alembic upgrade head` only if the dump is
   from an older revision; a dump from the current revision needs no migration.
3. Point `DATABASE_URL` at the restored database and start the API.
4. Check `GET /health/ready`, the organization count, the store count, and the latest audit
   log row against the pre-restore notes.
5. Record the restore in the audit log with the backup date and the person who ran it.

## Restore testing

Restore to a staging database once a month and run the full backend test suite against it
plus a smoke test (register, login, organization, store list, agent run list). A backup that
has never been restored is not a backup. No restore test has been run yet.
