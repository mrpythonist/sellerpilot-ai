# SellerPilot AI

SellerPilot AI is an agentic ecommerce operations platform for sellers on eBay, Amazon, Shopify, dropshipping platforms, and wholesale supplier platforms. It watches connected stores, finds problems and opportunities, prepares decisions, and carries out only the actions a seller has authorised.

This repository is at version 1.5.0. Version 0.1 contained product definition and technical architecture documents only. Version 0.2 added the monorepo, FastAPI backend, Next.js frontend, PostgreSQL migrations, Redis and Celery configuration, Docker files, and CI preparation. Version 0.3 added authentication, multi-tenancy, role based access control, store ownership, and audit logging. Versions 0.4 to 0.6 added the integration framework and Shopify, eBay, Amazon, and supplier adapters, verified against stub providers only. Versions 0.7 to 0.9 added product and catalog intelligence, deterministic profit intelligence, and inventory and supplier intelligence, all computed from stored data only. Versions 1.0 to 1.0.5 added the AI agent workforce: five LangGraph workflow agents and the three deterministic intelligence agents from Phase 3, with a shared business context, structured decisions, human approval interrupts, and a permission engine. Versions 1.1 to 1.1.2 add automation and the decision engine: multi-agent workflows with a shared correlation id, a business rule engine, trigger based, scheduled, and event driven workflows, purchase orders with approval based ordering, and autonomous listing operations. Versions 1.2 to 1.2.2 add subscription and billing in Stripe test mode only (with a stub provider when no key is configured, and no prices set yet), in-app and email notifications with delivery tracking, scheduled reports, and an analytics dashboard from stored data only. Versions 1.3 to 1.3.1 add the beta and launch tooling that is genuinely buildable without real sellers: an honest landing page, a pricing page with prices not set, a labelled demo environment, a guided onboarding workflow, a product support workflow, support and product documentation, draft legal documents (terms, privacy, data processing, each requiring lawyer review), monitoring code and alerting rules, a production deployment runbook, and a beta-readiness report computed from stored data. Phase 7 is partial by design: no real seller, real store, live marketplace account, production deployment, domain, live Stripe key, or lawyer review exists. There is still no live marketplace connection in v1.4.1, and no live LLM call has been made: agents run with the stub provider until an LLM API key is configured. Forecasting is transparent statistics only; no machine learning model exists and no "AI predicts" claim is made. Version 1.5 adds production scale and enterprise features in code only: teams, custom roles, organization settings, advanced audit reports, enterprise usage limits, integration management, advanced billing, support workflows, AI cost budgets, data retention and deletion, database indexes, queue and worker configuration, a local load test, local backup and restore tests, a security self-audit, and a final production-readiness review whose verdict is NO-GO, because every GO condition needs a real account, a real host, a real customer, or a lawyer, and none of those exists yet.

## What the product does

A seller connects a store. SellerPilot AI synchronises products, listings, inventory, and orders through official marketplace APIs or permitted CSV imports. Eight agents work on that shared business data:

1. Product Research
2. Competitor Intelligence
3. Listing Optimization
4. Inventory Intelligence
5. Profit Intelligence
6. Supplier Intelligence
7. Customer Support
8. Order Operations

Every agent follows the same operating cycle:

Observe, then Analyze, then Decide, then Approve, then Execute, then Verify, then Report.

Approval is part of the cycle, not an optional step. An agent cannot publish a listing change, send a customer message, cancel an order, issue a refund, or spend money unless the permission for that action has been granted and, where required, a seller has approved the specific action.

## What the product does not do

SellerPilot AI does not scrape marketplaces, automate marketplace logins, extract cookies or sessions, rotate proxies, or bypass marketplace controls. It uses official APIs, licensed data providers where available, user provided CSV exports, and permitted integrations.

It does not claim exact seven day sold data where the APIs used do not provide it. When data is unavailable, the product marks it unavailable and lowers confidence. It does not invent sales, demand, or profit figures.

Profit figures are calculated with deterministic formulas from stored inputs. A language model does not invent a profit figure. Every profit calculation shows its inputs, assumptions, and formula.

The dashboard shows only metrics from real stored data. It does not show fake business metrics, sample revenue, or sample orders as if they were real.

## Repository layout

```text
apps/
  web/              Next.js frontend, TypeScript, Tailwind CSS, shadcn/ui
  api/              FastAPI backend, Python, Pydantic, SQLAlchemy
    app/            Application code: routers, models, auth, security, mail
    alembic/        Database migrations, version controlled
    tests/          Pytest suite
packages/
  shared/           Shared types and contracts used by web and api
docs/
  decisions/        Architecture decision records
scripts/
  dev.sh            Start the development environment without Docker
  test.sh           Run the backend tests and frontend typecheck and lint
docker-compose.yml  Development environment with Postgres, Redis, API, worker, web
```

The architecture documents live in the repository root, not in docs/. See the file list below.


Files in the repository root in v0.1:

```text
README.md           This file
ARCHITECTURE.md     Full architecture
DATABASE.md         Data model
API.md              API conventions
SECURITY.md         Security model
CONTRIBUTING.md     How to contribute
CHANGELOG.md        Version history
.env.example        Environment variable names with placeholder values only
PROJECT_STATUS.md   Current version status, limits, and blockers
ROADMAP.md          Version map from v0.1 to v1.5
```

## Technology stack

Frontend: Next.js, TypeScript, Tailwind CSS, shadcn/ui.

Backend: Python, FastAPI, Pydantic, SQLAlchemy or SQLModel.

AI: LangGraph for orchestration, LiteLLM for model routing, structured outputs, tool calling.

Data: PostgreSQL with pgvector, Redis.

Background processing: Celery, backed by Redis. The choice was settled in v0.2, see docs/decisions/0001-celery-vs-dramatiq.md. Money is integer minor units with a currency code, settled in v0.2, see docs/decisions/0002-money-minor-units.md.

Infrastructure: Docker, Docker Compose, AWS ready deployment.

Testing: Pytest, Playwright, integration tests, contract tests.

Architecture style: modular monolith first. Background workers run separately where appropriate. No unnecessary microservices at the MVP stage.

## Documentation map

Start with `ARCHITECTURE.md` for the system design. Read `DATABASE.md` for the data model. Read `API.md` for API conventions. Read `SECURITY.md` before touching auth, credentials, permissions, or tenant isolation. Read `PROJECT_STATUS.md` for what is done in the current version and what is still blocked.

## Status and honesty

Current version: 1.5.0, Production Scale and Enterprise.

Status in v1.3.1:

- Done: v0.1 architecture and documentation, v0.2 monorepo and infrastructure, v0.3 registration, login, email verification, password recovery, sessions, profiles, organizations, memberships, tenant isolation, role based access control, store ownership, API authentication, security middleware, and audit logging, v0.4 integration framework, v0.5 Shopify and eBay adapters with a store connection dashboard, v0.6 Amazon SP-API adapter and supplier CSV imports, v0.7 product and catalog intelligence with explainable research and ranking from stored data, v0.8 deterministic profit intelligence with fee rules, tax configuration, currency conversion, history, and scenario simulation, v0.9 inventory and supplier intelligence with alerts, reorder recommendations, and supplier reliability scoring, v1.0 to v1.0.5 AI agent workforce with LangGraph orchestration, agent registry and configuration, execution engine with shared state and business context, structured decisions, tool registry, LiteLLM model routing with a stub provider, token tracking, timeouts, retries, execution persistence and tracing, human approval interrupts with an Approval Centre, failure recovery, and the five workflow agents (product research, competitor intelligence, listing optimization, customer support, order operations) plus the three deterministic agents from Phase 3, v1.1 to v1.1.2 automation and decision engine with multi-agent workflows, a business rule engine, trigger based, scheduled, and event driven workflows, purchase orders with approval based ordering, spending limit and emergency stop enforcement at execution time, and autonomous listing operations with scheduled analysis, competitor price comparison, approval based updates, change verification, and rollback drafts, and v1.2 to v1.2.2 subscription and billing in Stripe test mode only with a stub provider when no key is configured, plans as configurable limits only with no prices set, usage metering from stored counts with real enforcement at the plan limit, invoices and payment attempt history, in-app and email notifications with delivery tracking and preferences, daily, weekly, profit, inventory, agent activity, and automation reports with CSV export, and an analytics dashboard with ten sections from stored data only, and v1.3 to v1.3.1 beta and launch tooling: a landing page, pricing page, labelled demo environment, onboarding workflow, product support workflow, support and product documentation, draft legal documents, monitoring code and alerting rules, a deployment runbook, and a beta-readiness report from stored data, and v1.4 to v1.4.1 advanced intelligence: transparent statistics forecasting (moving average, linear trend, seasonal naive) with method, inputs, interval, and confidence on every forecast, trend detection, opportunity alerts, supplier risk prediction, inventory forecasting, lexicon-based sentiment from stored reviews and messages, return pattern detection, competitor intelligence, cross-marketplace analytics, multi-agent planning over the Phase 5 workflows, agent performance evaluation, workflow optimization recommendations, advanced reporting, and dropshipping monitoring (supplier stock, price, and shipping from stored history, fulfillment monitoring, alternative suppliers, profit impact from deterministic profit, supplier failure alerts, approval-based supplier switching).
- Not done: production deployment, real beta sellers, real stores, live marketplace accounts, live Stripe verification, and lawyer-reviewed legal documents. Phase 7 is partial by design; see docs/decisions/0011-beta-launch-partial.md and docs/deployment/production-readiness-checklist.md.
- Customers: 0. Interviews conducted: 0. Paying customers: 0. Pilot sellers: 0. No validation is claimed.
- Live integrations: none. The adapters are built and verified against stub provider servers only. No eBay, Amazon SP-API, Shopify, supplier, or LLM account is connected in this repository, and no real sync has run. Stripe is integrated in test mode only through the stripe-python SDK, with a stub provider when no key is configured; no Stripe test key exists, so no live Stripe call has been made, no live key is accepted, and no price is set, so no charge is ever recorded. Live acceptance for v0.5 and v0.6 is BLOCKED until real test accounts exist. Product research, profit, inventory, and supplier intelligence in v0.7 to v0.9 therefore work only from data synced through those stub-verified adapters or imported by CSV, and mark missing data unavailable instead of inventing it. The agents in v1.0 to v1.0.5 run with the stub provider only; no live LLM call has been made. Publishing a listing draft and sending a customer message are not supported by any adapter yet, so approved attempts are recorded as not supported. Customer message synchronization is not built. An ordered purchase order is a record inside SellerPilot: no adapter contacts a supplier, so the seller sends the order outside the system.
- Docker Compose has not been run end to end on the build VM, because Docker is not installed there. Dockerfiles and docker-compose.yml exist and are documented, but their build is unverified until run on a machine with Docker.
- The backend test suite runs against SQLite. The Alembic migration was also run against a live PostgreSQL 16 database, and the API was exercised against PostgreSQL and Redis with TestClient. See PROJECT_STATUS.md.

See `PROJECT_STATUS.md` for the full list of limits and blockers.

## Getting started

Prerequisites: Python 3.12, Node 24, PostgreSQL 16, Redis 7. Docker is an alternative for Postgres and Redis, see docker-compose.yml.

With Docker (not verified on the build VM):

```sh
cp .env.example .env
docker compose up --build
```

Without Docker, local services:

```sh
cp .env.example .env
# Edit .env with local database, Redis, and secret values.
sh scripts/dev.sh
```

The API runs at http://localhost:8000, with docs at http://localhost:8000/docs. The web frontend runs at http://localhost:3000.

Run the tests:

```sh
sh scripts/test.sh
```

The backend tests use a fresh SQLite file database. The migration is tested against SQLite in the suite and was also run against a live PostgreSQL 16 database during v0.2, v0.3, and Phase 3 development, including the 0003 upgrade and downgrade round trip.

## Environment variables

Copy `.env.example` to `.env` when application code exists. In v0.1 the file lists variable names and placeholder values only. It contains no real keys, tokens, passwords, or account identifiers. Never commit a real `.env` file.

## Contributing

See `CONTRIBUTING.md`. The short version: read the existing code and docs first, make small changes, add or update tests with the change, do not invent data or metrics, and do not mark incomplete work complete.

## License

No license file is present in v0.1. Add a license before any public release or open source distribution. Do not assume a license.
