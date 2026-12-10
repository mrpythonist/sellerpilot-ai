# Changelog

All notable changes to SellerPilot AI are recorded here. The format is based on Keep a Changelog. Versions are in order from v0.1 to v1.5, as set in ROADMAP.md.

## [0.6.0] - 2026-12-10

### Added

- Amazon SP-API adapter: LWA authorization, catalog, listing, inventory, and order synchronization, financial data where authorized (partial by design), AWS SigV4 request signing, rate limit management, and diagnostics. Buyer PII is never requested or stored. Amazon webhooks are not supported by SP-API, so the webhook endpoint returns 404 for Amazon.
- Supplier adapter framework and CSV imports for catalog, prices, and availability, with append-only price and availability history, per-row validation, 5,000 row and 1 MB limits, supplier mapping with confidence scores, and a compare endpoint sorted by price.
- AliExpress feasibility and permitted access review in docs/decisions/0004-aliexpress-feasibility.md. No AliExpress adapter is built: permitted access needs a DS Center buyer account, an approved developer profile, and a Drop Shipping app, none of which exist. The registry records it `not_supported`.

### Not in this version

- No live Amazon or supplier connection. Live acceptance is BLOCKED: no test accounts exist.
- No agents as running code, no billing, no production deployment.

### Known limitations

- Amazon financial data is partial: only the operations the seller authorized are available.
- Customers: 0. Interviews: 0. Paying customers: 0. Pilot sellers: 0.

## [0.5.0] - 2026-12-10

### Added

- Shopify adapter: OAuth, product, inventory, and order synchronization, webhook subscriptions with HMAC verification, and error handling. Shopify offline tokens do not expire, so token refresh raises a needs-reconnection error.
- eBay adapter: OAuth, account connection, active listing synchronization, product information retrieval through the Browse API, order and inventory synchronization where supported, rate limit handling, and error handling.
- Store connection dashboard (`/stores` page) showing real stored data only: status, last synced, diagnostics, connect, sync, disconnect, and sync runs. Suppliers page (`/suppliers`) with list, create, and CSV import.
- Store disconnection, sync status, last synchronization timestamp, and integration diagnostics endpoints.

### Not in this version

- No live Shopify or eBay connection. Live acceptance is BLOCKED: no test accounts exist.
- Exact seven day sold data is not claimed, because the APIs do not provide an exact seven day sold count as a field.

### Known limitations

- Shopify has no REST token revoke endpoint, so disconnect relies on deleting the stored credentials.
- Customers: 0. Interviews: 0. Paying customers: 0. Pilot sellers: 0.

## [0.4.0] - 2026-12-10

### Added

- Integration framework: marketplace adapter interface with normalized data types, OAuth framework with HMAC-signed stateless state tokens, AES-256-GCM credential encryption at rest, token refresh, integration health monitoring and diagnostics, per-provider token bucket rate limiting, webhook infrastructure with signature verification and dedupe, bounded retries for transient failures, idempotency keys, integration logs, connection revocation, CSV import framework, and an integration capability registry seeded with 31 rows.
- Alembic migration 0002: 19 new tables (store credentials, capabilities, sync runs, integration logs, webhooks received, idempotency keys, products, listings, inventory, orders, suppliers, supplier products, prices, availability, mappings, CSV imports), with row level security on the tenant tables.
- Celery tasks for store sync and webhook processing.

### Not in this version

- No live marketplace connection. A capability is marked `supported` only after verification against a real test account; stub tests never earn `supported`.
- No agents as running code, no billing, no production deployment.

### Known limitations

- Rate limiting is in memory per process, not Redis backed.
- Customers: 0. Interviews: 0. Paying customers: 0. Pilot sellers: 0.

## [0.3.0] - 2026-12-10

### Added

- Authentication: registration with email verification, login blocked until verified, rotating JWT refresh tokens, logout, password recovery with single use hashed tokens, and user profiles.
- Multi-tenancy: organizations, memberships, five roles (owner, admin, manager, operator, viewer), tenant isolation enforced in the API, store ownership model, and append only audit logging.
- PostgreSQL row level security on organizations, organization_memberships, stores, and audit_logs as defence in depth, with the application level organization filter as the primary control.
- Plans seeded in the migration as configurable limits only (starter, growth, professional, enterprise), with no prices set.
- Frontend pages for login, register, dashboard, email verification, and password reset, wired to the API.

### Not in this version

- No live marketplace, supplier, Stripe, LLM, or email integration.
- No agents as running code, no billing, no production deployment.
- Server to server API keys are not built yet.
- Docker builds and Docker Compose end to end are unverified on the build VM, because Docker is not installed there.

### Known limitations

- Email delivery uses a dev outbox file in development. No real email was sent.
- Login rate limiting is in memory per process, not Redis backed.
- Access tokens are stored in browser localStorage. An HttpOnly cookie session is a later improvement.
- Customers: 0. Interviews: 0. Paying customers: 0. Pilot sellers: 0.

## [0.2.0] - 2026-12-10

### Added

- Monorepo: apps/web (Next.js, TypeScript, Tailwind CSS, shadcn/ui style components), apps/api (FastAPI, Python, Pydantic, SQLAlchemy), packages/shared, docs/decisions, scripts.
- FastAPI backend with health endpoints, structured JSON logging, and security middleware.
- PostgreSQL with Alembic migrations, initial migration 0001, and Redis configuration.
- Celery background worker, settled over Dramatiq, with queues for default, sync, agents, notifications, and reports.
- Dockerfiles and Docker Compose for Postgres, Redis, API, worker, and web.
- CI pipeline prepared outside the repository for Aqib to add through the GitHub web UI.
- Automated testing with pytest, linting with ruff, and dependency security checks with pip-audit in CI.
- Decisions: Celery over Dramatiq, and money in integer minor units with a currency code.

### Not in this version

- No authentication, multi-tenancy, or application data beyond the migration and seeded plans.
- No live marketplace, supplier, Stripe, LLM, or email integration.
- Docker builds and Docker Compose end to end are unverified on the build VM, because Docker is not installed there.

### Known limitations

- The backend test suite runs against SQLite. The migration was also run against a live PostgreSQL 16 database.
- Customers: 0. Interviews: 0. Paying customers: 0. Pilot sellers: 0.

## [0.1.0] - 2026-12-09

### Added

- Product definition: product scope, target customer personas, seller workflows, all eight agents, agent responsibilities, agent interaction contracts, MVP scope, monetization strategy, marketplace API capabilities and restrictions, and initial customer acquisition strategy.
- Technical architecture: system architecture, multi-tenant architecture, database ERD, API conventions, authentication architecture, agent orchestration architecture, permission architecture, background job architecture, integration architecture, and observability strategy.
- Documentation: README.md, ARCHITECTURE.md, DATABASE.md, API.md, SECURITY.md, CONTRIBUTING.md, CHANGELOG.md, and .env.example.
- Status and roadmap files: PROJECT_STATUS.md and ROADMAP.md.

### Not in this version

- No application code.
- No frontend, backend, database, migration, or test code.
- No live marketplace, supplier, Stripe, LLM, or email integration.
- No Docker files, Docker Compose files, or CI workflow files. Those are built in v0.2, with CI workflow files added by the repository owner through the GitHub web UI.

### Known limitations

- All marketplace capabilities are documented from design, not verified against a real test account. Verification is in v0.5 and v0.6.
- Exact seven day sold data is not claimed, because the APIs used do not provide an exact seven day sold count as a field.
- Customers: 0. Interviews: 0. Paying customers: 0. Pilot sellers: 0.
