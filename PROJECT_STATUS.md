# SellerPilot AI Project Status

Version: 0.6.0
Date: 2026-12-10
Repo: mrpythonist/sellerpilot-ai
Status: Phase 2 (v0.4, v0.5, and v0.6) complete locally, build and verify only. Nothing has been pushed to GitHub in this phase yet. Remote head is still 3f2b1116 (Phase 1).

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

## What is done in v0.4

Integration Framework, 13 of 13 items:

- Marketplace adapter interface: one `MarketplaceAdapter` base class with normalized product, listing, inventory, and order dataclasses, a common `SyncResult`, and `NotSupportedError` for operations a provider does not support.
- OAuth connection framework: HMAC-signed stateless state tokens (15 minute expiry, bound to provider, organization, and store), authorization URL builders, code exchange, and callback handling for Shopify, eBay, and Amazon.
- Secure credential storage: access and refresh tokens encrypted at rest with AES-256-GCM, key from `TOKEN_ENCRYPTION_KEY` (base64 32 bytes), tenant scoped `store_credentials` table, tokens never logged. A placeholder or missing key fails loudly at startup of the encryption helper.
- Token refresh: eBay and Amazon refresh through their token endpoints and save the new token set; Shopify offline tokens do not expire, so refresh raises a needs-reconnection error instead of pretending to refresh. Refresh runs automatically when a token expires within 300 seconds of a sync.
- Integration health monitoring: per-store diagnostics endpoint built from stored records only (connection state, credentials present, token expiry, last sync, last error, rate limit counts for the last 24 hours, and the capability list).
- API rate limit handling: in-memory token bucket per provider and store (Shopify 40/min, eBay 80/min, Amazon 10/min). A rate limit stop ends the sync as `partial` with the counts so far, and the sync run records it.
- Webhook infrastructure: signature verification where the provider supports it (Shopify HMAC, eBay challenge-response), raw payload stored before processing, dedupe by provider and event id, and processing on the Celery default queue. Payloads that fail signature verification are never stored.
- Retry mechanism: bounded retries for transient failures only (429, 5xx, transport errors), exponential backoff 1s/2s/4s, permanent failures (400, 401, 403, 404) fail at once.
- Idempotency: 24 hour idempotency keys per organization for sync starts, hit returns the stored response, conflict returns 409, and sync upserts never duplicate on re-run.
- Integration logs: `integration_logs` table recording every adapter call attempt with level, operation, duration, and outcome, plus sync runs with processed, created, updated, and failed counts and error codes.
- Connection revocation: disconnect revokes at the provider where an endpoint exists (eBay, Amazon), deletes stored credentials, and audit logs the disconnect. Shopify has no REST revoke endpoint, so local credential deletion is the guarantee and is recorded as such.
- CSV import framework: row by row validation with per-row errors, 5,000 row and 1 MB limits, schemas for supplier catalog, supplier prices, supplier availability, products, and inventory.
- Integration capability registry: `integration_capabilities` table seeded by migration 0002 with 31 rows. A capability is `supported` only when verified against a real test account; stub tests never earn `supported`. No live marketplace operation is seeded `supported`.

## What is done in v0.5

Shopify and eBay Integration, 20 of 20 items built with stub verification. Live acceptance is BLOCKED (see below):

- Shopify OAuth (Admin API 2024-10, offline access, HMAC webhook verification), product sync, inventory sync, order sync, webhook subscriptions (products, orders, inventory levels), and error handling with per-run failure counts.
- eBay OAuth (sandbox and production base URLs, LWA-style token exchange and refresh), account connection, active listing sync, product information retrieval through the Browse API, order sync where supported, inventory sync where supported, rate limit handling, and error handling.
- Store connection dashboard: `/stores` page showing real stored data only (status, last synced, diagnostics, connect, sync, disconnect, sync runs). No fake stores, no fake metrics.
- Store disconnection, sync status, last synchronization timestamp, and integration diagnostics, all from stored records.
- Frontend API client extended for connect, sync, sync runs, diagnostics, capabilities, suppliers, CSV import, and compare.
- Every adapter path is verified with stub provider transports and fixtures in `tests/test_integrations.py`: Shopify full sync processes 7 records and creates 7, and a second sync creates 0; eBay full sync processes 4; token refresh saves the new token; webhooks are verified, deduplicated, and rejected on bad signatures. No test in this version touches a real marketplace.

## What is done in v0.6

Amazon and Supplier Integration, 18 of 18 items built with stub verification. Live acceptance is BLOCKED (see below):

- Amazon SP-API authorization (LWA token exchange and refresh, AWS SigV4 signing when AWS keys are configured), seller account connection, catalog sync, listing sync, inventory sync, order sync, financial data where authorized (partial: the API returns finance data only for the operations the seller authorized, and buyer PII is never requested or stored), rate limit management, and diagnostics.
- Supplier adapter framework: `SupplierApiAdapter` raises `NotSupportedError` unless a base URL and API key are configured; deterministic matching by GTIN (confidence 1.0), SKU (0.9), or normalized title (0.7).
- CSV supplier imports for catalog, prices, and availability, with append-only price and availability history and per-row validation.
- Supplier mapping: manual mapping endpoint with a confidence value, and a compare endpoint sorted by price.
- Supplier data normalization: shared normalized dataclasses and decimal to integer minor unit conversion.
- AliExpress integration feasibility and permitted access review: `docs/decisions/0004-aliexpress-feasibility.md`. The official AliExpress Dropshipping API exists on the Open Platform, but it needs a DS Center buyer account, an approved developer profile, a Drop Shipping app, and an OAuth token with HMAC signing. None of those exist, so no AliExpress adapter is built, and the registry records it `not_supported`. CSV import is the route meanwhile. The review was based on public guides describing the Open Platform docs, not on reading the official docs directly, so Aqib must confirm the current requirements before applying.
- Live acceptance for v0.5 and v0.6 is BLOCKED: no real test accounts exist. The checklist items for the live parts stay unticked.

## Decisions settled in Phase 2

- Integration transport and stub verification: adapters use a transport object (httpx in production, fake transport in tests), and a capability is marked `supported` only when verified by a local test needing no external account or by a live test account. See `docs/decisions/0003-integration-transport-and-stub-verification.md`.
- AliExpress feasibility: no adapter is built in v0.6; the registry records it `not_supported`. See `docs/decisions/0004-aliexpress-feasibility.md`.
- The production HTTP transport ignores environment proxy variables (`trust_env=False`), because a malformed proxy variable on the build VM crashed adapter construction before any request was made. A deployment that needs a proxy must configure it explicitly.

## Decisions settled in Phase 1

- Celery over Dramatiq, see docs/decisions/0001-celery-vs-dramatiq.md.
- Money in integer minor units with a currency code, see docs/decisions/0002-money-minor-units.md.
- Plan prices are not set in Phase 1. Plans are configurable limits only, seeded in the migration as starter, growth, professional, and enterprise, with no prices and no Stripe price ids until v1.2.
- Row level security is enabled in the migration on organizations, organization_memberships, stores, and audit_logs in PostgreSQL, as defence in depth. The application level organization filter is the primary control. The app sets the session variable to system for system operations and to the organization id for organization scoped requests.

## Verification actually run in Phase 2

- Backend test suite: 67 passed, 0 failed, against SQLite. Run with scripts/test.sh. The 35 new tests in `tests/test_integrations.py` cover crypto, money conversion, token bucket rate limiting, retries, idempotency, OAuth state, Shopify/eBay/Amazon full syncs with a stub transport (including idempotent re-runs and token refresh), connect/callback/sync/diagnostics/disconnect endpoints, webhooks, supplier CSV imports, supplier matching, and cross tenant isolation.
- Alembic migration 0002: upgrade to head and downgrade to 0001 and to base, run against a live PostgreSQL 16 database (`sellerpilot` database on localhost). After upgrade: 29 tables, 31 capability rows, 20 row level security policies, and 0 live marketplace operations seeded `supported`, all confirmed by reading them back. Downgrade to 0001 left 10 tables, downgrade to base left 1 (alembic_version), then upgrade back to head returned to 0002.
- Frontend: typecheck, lint, and production build all run on this VM and all passed. Build produced 11 static pages, including the new `/stores` and `/suppliers` pages.
- Ruff: check and format both pass on the backend (app and tests).
- Two test failures were found and fixed during verification: `HttpxTransport` crashed on a malformed proxy variable in the VM environment, fixed with `trust_env=False` and documented in the decisions section above.

## Verification actually run in Phase 1

- Backend test suite: 32 passed, 0 failed, against SQLite. Run with scripts/test.sh.
- Alembic migration: upgrade to head and downgrade to base, run against a live PostgreSQL 16 database, with tables, 4 seeded plans, and 4 row level security policies confirmed by reading them back.
- API smoke test against live PostgreSQL 16 and Redis: health ready returned 200 with database ok and redis ok; register, email verification through the dev outbox, login, organization creation, and store creation all returned the expected results.
- Frontend: npm install, production build, typecheck, and lint all run on this VM and all passed. Build produced 9 static pages (home, dashboard, login, register, reset-password, verify-email, and not-found). Next.js was upgraded from 14.2.18 to 14.2.35 after npm reported a security vulnerability in 14.2.18, and the build was re-run after the upgrade.
- Ruff: check and format both pass on the backend (app and tests).
- pip-audit: no known vulnerabilities in requirements.txt or requirements-dev.txt after upgrades. The audit first reported vulnerabilities in PyJWT 2.10.1, python-multipart 0.0.20, starlette 0.41.3, and pytest 8.3.4. Those were fixed by upgrading FastAPI to 0.166.0 (which pulls starlette 1.10.0), PyJWT to 2.15.1, python-multipart to 0.0.34, and pytest to 9.0.3, and the full test suite was re-run after the upgrades: 32 passed.

## What is not done

- No live integration. The adapters, OAuth flows, token encryption, webhooks, rate limiting, retries, idempotency, and sync logic are built and stub-verified, but no eBay, Amazon SP-API, Shopify, or supplier account is connected, and no real sync has run.
- Live acceptance for v0.5 and v0.6 is BLOCKED: real test accounts can connect and synchronize supported data is not verified, because no test accounts exist. That is an Aqib-only step.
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

- Live marketplace acceptance is BLOCKED. No eBay, Amazon SP-API, Shopify, or supplier test account exists, so no adapter has been verified against a real provider. The capability registry seeds every live marketplace operation as `unverified`, `partial`, or `not_supported`, and no live operation is marked `supported`. Real test accounts are Aqib-only.
- Amazon webhooks are not supported by SP-API, so the webhook endpoint returns 404 for Amazon with a note that EventBridge or SQS is the supported route. Amazon financial data is partial by design.
- Shopify token revocation has no REST endpoint, so disconnect relies on deleting the stored credentials. eBay seven day sold data is not claimed, because the APIs do not provide an exact seven day sold count as a field.
- AliExpress has no adapter in v0.6. See the feasibility decision above.
- Docker is not installed on the build VM at the start of Phase 1, so Docker builds and Docker Compose end to end were not run there. Dockerfiles and docker-compose.yml exist and are documented, but their build is unverified until run on a machine with Docker. PostgreSQL 16 and Redis were installed on the VM during Phase 1 with apt, so the migration and API smoke test did run against live Postgres and Redis, which is recorded above.
- No real mail provider is connected. Email verification and password recovery use a dev outbox file in development and are marked as unverified for real delivery. No real email was sent, and no token is written to the application logs.
- Login rate limiting is in memory per process, not Redis backed. A Redis backed limiter is the production follow up.
- Access tokens are stored in browser localStorage in the frontend. An HttpOnly cookie session is a later security improvement, recorded here and not claimed as done.
- Server to server API keys are not built in v0.3. That is a v0.3 follow up, recorded in ARCHITECTURE.md section 19.
- The frontend build, typecheck, lint, ruff, and pip-audit results are in the verification section above and in the Phase 1 report. All of them ran and passed in Phase 1.

## Next version

v0.7, Product and Catalog Intelligence. Planned work: product data model and catalog, product enrichment, catalog synchronization, product analytics, and product search. See ROADMAP.md.

The live acceptance parts of v0.5 and v0.6 stay open until real test accounts exist: real test accounts can connect and synchronize supported data (v0.5), and at least one functioning integration per prioritized marketplace with verified capabilities (v0.6).
