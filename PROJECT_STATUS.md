# SellerPilot AI Project Status

Version: 0.3.0
Date: 2026-12-10
Repo: mrpythonist/sellerpilot-ai
Status: Phase 1 (v0.2 and v0.3) complete locally, build and verify only. Nothing has been pushed to GitHub in this phase yet.

## What v0.1 was

Product Definition and Technical Architecture, documentation only, 28 of 28 items, pushed 2026-12-09, head d2d614a2.

## What is done in v0.2

Repository and Infrastructure, 17 of 17 items:

- Monorepo: apps/web (Next.js), apps/api (FastAPI), packages/shared, docs/decisions, scripts.
- Next.js frontend: TypeScript, Tailwind CSS, shadcn/ui style components, pages for home, login, register, dashboard, email verification, and password reset, with a typed API client.
- FastAPI backend: modular app with routers for health, auth, organizations, and stores.
- Python environment: venv, pinned requirements.txt and requirements-dev.txt.
- PostgreSQL: configured, with a live PostgreSQL 16 database used during development.
- Redis: configured, with a live Redis server used during development.
- Background worker: Celery, settled over Dramatiq, see docs/decisions/0001-celery-vs-dramatiq.md. Queues: default, sync, agents, notifications, reports.
- Dockerfiles: apps/api/Dockerfile and apps/web/Dockerfile.
- Docker Compose: docker-compose.yml with Postgres, Redis, API, worker, and web.
- Development environments: scripts/dev.sh (local services) and docker-compose.yml.
- Database migrations: Alembic, initial migration 0001, upgrade and downgrade tested.
- Structured logging: JSON logs with timestamp, level, service, correlation id, and message. No passwords, tokens, or secrets are logged.
- Health check endpoints: GET /health and GET /health/ready, checking database and Redis.
- CI pipeline: prepared in ~/workspace/goals/sellerpilot-ai/hidden_files/ci-workflows/ci.yml for Aqib to add through the GitHub web UI. It is not in the repository, because the GitHub App push route cannot push workflow files.
- Automated testing: pytest suite, 32 tests, all passing against SQLite, plus a migration test.
- Linting and formatting: ruff for the backend, ESLint and TypeScript typecheck for the frontend.
- Dependency security checks: pip-audit in the prepared CI workflow. See the limitation below for the local run result.

## What is done in v0.3

Authentication and Multi-Tenancy, 16 of 16 items:

- User registration with email verification, password rules (minimum 12 characters, common passwords rejected), and Argon2id hashing.
- User login, blocked until email is verified, with rate limiting (5 failures in 15 minutes per email and IP, then 429) and audit logging.
- Email verification with random tokens stored hashed, single use, 24 hour expiry.
- Password recovery with random tokens stored hashed, single use, 2 hour expiry, and revocation of all refresh tokens on reset.
- Secure session management: JWT access tokens (15 minutes) and rotating refresh tokens (30 days), stored hashed, revocable on logout and password change.
- User profiles: GET and PATCH /api/v1/auth/me.
- Organization creation: creator becomes owner, with a unique slug.
- Organization membership: invite, list, change role, remove member. The last owner cannot be removed or demoted.
- Tenant isolation: every business query is scoped by organization_id, the organization is taken from the authenticated session and membership, and cross tenant access returns 404 without revealing whether the resource exists. Tenant isolation tests prove this, they do not just assert it.
- Role based access control: owner, admin, manager, operator, viewer, enforced in the API. Frontend hiding is not a security control.
- Store ownership model: stores belong to exactly one organization, with scoped create, read, list, and disconnect. OAuth connection and sync are v0.4 and v0.5, not built here.
- API authentication: Bearer JWT on every protected endpoint, 401 for missing or invalid tokens, 403 for insufficient role.
- Security middleware: correlation ids, security headers, request body size limit, structured request logging.
- Audit logging: append only audit_logs table, recording register, login, logout, email verification, password reset, profile update, organization create and update, member invite, role change, member removal, store create, and store disconnect, with organization, user, action, resource, result, and IP address.
- Authentication tests: 15 tests covering register, verification, login, refresh rotation, logout, password reset, rate limiting, and validation.
- Tenant isolation tests: 7 tests covering cross tenant store read, list, create, and delete, role checks, duplicate stores, and audit log presence.

## Decisions settled in Phase 1

- Celery over Dramatiq, see docs/decisions/0001-celery-vs-dramatiq.md.
- Money in integer minor units with a currency code, see docs/decisions/0002-money-minor-units.md.
- Plan prices are not set in Phase 1. Plans are configurable limits only, seeded in the migration as starter, growth, professional, and enterprise, with no prices and no Stripe price ids until v1.2.
- Row level security is enabled in the migration on organizations, organization_memberships, stores, and audit_logs in PostgreSQL, as defence in depth. The application level organization filter is the primary control. The app sets the session variable to system for system operations and to the organization id for organization scoped requests.

## Verification actually run in Phase 1

- Backend test suite: 32 passed, 0 failed, against SQLite. Run with scripts/test.sh.
- Alembic migration: upgrade to head and downgrade to base, run against a live PostgreSQL 16 database, with tables, 4 seeded plans, and 4 row level security policies confirmed by reading them back.
- API smoke test against live PostgreSQL 16 and Redis: health ready returned 200 with database ok and redis ok; register, email verification through the dev outbox, login, organization creation, and store creation all returned the expected results.
- Frontend: npm install, production build, typecheck, and lint all run on this VM and all passed. Build produced 9 static pages (home, dashboard, login, register, reset-password, verify-email, and not-found). Next.js was upgraded from 14.2.18 to 14.2.35 after npm reported a security vulnerability in 14.2.18, and the build was re-run after the upgrade.
- Ruff: check and format both pass on the backend (app and tests).
- pip-audit: no known vulnerabilities in requirements.txt or requirements-dev.txt after upgrades. The audit first reported vulnerabilities in PyJWT 2.10.1, python-multipart 0.0.20, starlette 0.41.3, and pytest 8.3.4. Those were fixed by upgrading FastAPI to 0.166.0 (which pulls starlette 1.10.0), PyJWT to 2.15.1, python-multipart to 0.0.34, and pytest to 9.0.3, and the full test suite was re-run after the upgrades: 32 passed.

## What is not done

- No live integration. No eBay, Amazon SP-API, Shopify, supplier, Stripe, LLM, or email account is connected.
- No agents as running code, no billing, no production deployment, no beta sellers, no public launch.
- No license file. A license is added before any public release or open source distribution.

## Honest counts

- Customers: 0
- Interviews conducted: 0
- Pilot sellers: 0
- Paying customers: 0
- Revenue: 0
- Live marketplace connections: 0
- Real stores synchronised: 0

## Known limitations and blockers

- Docker is not installed on the build VM at the start of Phase 1, so Docker builds and Docker Compose end to end were not run there. Dockerfiles and docker-compose.yml exist and are documented, but their build is unverified until run on a machine with Docker. PostgreSQL 16 and Redis were installed on the VM during Phase 1 with apt, so the migration and API smoke test did run against live Postgres and Redis, which is recorded above.
- No real mail provider is connected. Email verification and password recovery use a dev outbox file in development and are marked as unverified for real delivery. No real email was sent, and no token is written to the application logs.
- Login rate limiting is in memory per process, not Redis backed. A Redis backed limiter is the production follow up.
- Access tokens are stored in browser localStorage in the frontend. An HttpOnly cookie session is a later security improvement, recorded here and not claimed as done.
- Server to server API keys are not built in v0.3. That is a v0.3 follow up, recorded in ARCHITECTURE.md section 19.
- The frontend build, typecheck, lint, ruff, and pip-audit results are in the verification section above and in the Phase 1 report. All of them ran and passed in Phase 1.

## Next version

v0.4, Integration Framework. Planned work: marketplace adapter interface, OAuth framework, secure credential storage, token refresh, integration health monitoring, rate limit handling, webhook infrastructure, retry mechanism, idempotency, integration logs, connection revocation, CSV import framework, and integration capability registry.

Acceptance for v0.4: the platform can safely connect, authenticate and synchronize data through a tested integration adapter.
