# SellerPilot AI

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg)](https://www.python.org/)
[![Node 24](https://img.shields.io/badge/Node-24-green.svg)](https://nodejs.org/)

SellerPilot AI is an agentic ecommerce operations platform for sellers on eBay, Amazon, Shopify, dropshipping platforms, and wholesale suppliers. It watches connected stores, finds problems and opportunities, prepares decisions, and carries out only the actions a seller has authorised.

## What it does

A seller connects a store. SellerPilot syncs products, listings, inventory, and orders through official marketplace APIs or permitted CSV imports. Eight agents work on that shared business data:

1. **Product Research**: research and rank products from stored data
2. **Competitor Intelligence**: track competitor prices and listings
3. **Listing Optimization**: prepare listing improvements for approval
4. **Inventory Intelligence**: stock levels, alerts, reorder recommendations
5. **Profit Intelligence**: deterministic profit from stored inputs, with formula shown
6. **Supplier Intelligence**: supplier reliability, price and stock monitoring
7. **Customer Support**: triage and draft replies from stored messages
8. **Order Operations**: order tracking and exception handling

Every agent follows the same cycle:

Observe, then Analyze, then Decide, then Approve, then Execute, then Verify, then Report.

Approval is part of the cycle, not an optional step. An agent cannot publish a listing change, send a customer message, cancel an order, issue a refund, or spend money unless the permission for that action has been granted and, where required, a seller has approved the specific action.

Other parts of the platform:

- **Automation and decisions**: multi-agent workflows, a business rule engine, trigger based, scheduled, and event driven workflows, purchase orders with approval based ordering, spending limits, and an emergency stop enforced at execution time.
- **Billing**: subscriptions in Stripe test mode only, usage metering from stored counts with real enforcement at plan limits, invoices, and payment attempt history.
- **Notifications and reporting**: in-app and email notifications with delivery tracking, scheduled reports, and an analytics dashboard with ten sections from stored data only.
- **Forecasting**: transparent statistics only (moving average, linear trend, seasonal naive). Every forecast shows its method, inputs, interval, and confidence. No machine learning model exists and no "AI predicts" claim is made.
- **Dropshipping**: supplier stock, price, and shipping monitoring from stored history, fulfillment monitoring, alternative suppliers, profit impact, supplier failure alerts, and approval based supplier switching.
- **Enterprise**: teams, custom roles, organization settings, advanced audit reports, enterprise usage limits, integration management, advanced billing, support SLA policies, AI cost budgets with per-run token caps, data retention policies, and owner-only data export and deletion.
- **Beta and launch tooling**: an honest landing page, a pricing page with prices not set, a labelled demo environment, a guided onboarding workflow, a product support workflow, support and product documentation, draft legal documents, monitoring code and alerting rules, a deployment runbook, and a beta-readiness report computed from stored data.

## What it does not do

- It does not scrape marketplaces, automate marketplace logins, extract cookies or sessions, rotate proxies, or bypass marketplace controls. It uses official APIs, licensed data providers where available, user provided CSV exports, and permitted integrations.
- It does not claim exact seven day sold data where the APIs used do not provide it. When data is unavailable, the product marks it unavailable and lowers confidence. It does not invent sales, demand, or profit figures.
- Profit figures are calculated with deterministic formulas from stored inputs. A language model does not invent a profit figure. Every profit calculation shows its inputs, assumptions, and formula.
- The dashboard shows only metrics from real stored data. It does not show fake business metrics, sample revenue, or sample orders as if they were real.
- Publishing a listing draft and sending a customer message are not supported by any adapter yet, so approved attempts are recorded as not supported. Customer message synchronization is not built.
- An ordered purchase order is a record inside SellerPilot. No adapter contacts a supplier, so the seller sends the order outside the system.

## Status

Current version: **1.5.0**. All ten phases are complete, v0.1 through v1.5.

**Production readiness: NO-GO.** The final review is in `docs/launch/production-readiness-review-1.5.md`. Fourteen GO conditions are open, all needing real accounts, a real host, real customers, or a lawyer: a live LLM key, live marketplace and supplier accounts, live Stripe keys, plan prices set, a real mailer, a production host, a domain with TLS, live backups, live monitoring, lawyer review, real sellers, verified Docker builds, and a persistent checkpointer.

Other honest numbers:

- Customers: 0. Interviews conducted: 0. Paying customers: 0. No validation is claimed.
- Live integrations: none. The adapters are built and verified against stub provider servers only. No eBay, Amazon SP-API, Shopify, supplier, or LLM account is connected, and no real sync has run. No live LLM call has been made; agents run with the stub provider until an LLM API key is configured.
- Stripe is integrated in test mode only, with a stub provider when no key is configured. No Stripe test key exists, so no live Stripe call has been made, no price is set, and no charge is ever recorded.
- Docker Compose has not been run end to end, because Docker is not installed on the build machine. Dockerfiles and `docker-compose.yml` exist, but their build is unverified until run on a machine with Docker.
- Backend test suite: 242 tests passed, 0 failed. Alembic migrations 0001 through 0009 round-trip cleanly on live PostgreSQL 16 (102 tables at head). Frontend: typecheck, lint, and production build pass, 33 routes.
- Dependency audit: 10 pip-audit advisories remain open (6 in the langgraph stack, 4 in orjson with no fix published). Zero vulnerabilities are not claimed.
- The security review in `docs/security-audit-v1.5.md` is a self-audit. It is not a penetration test.

## Quick start

Prerequisites: Python 3.12, Node 24, PostgreSQL 16, Redis 7. Docker is an alternative for Postgres and Redis, see `docker-compose.yml`.

With Docker (not verified on the build machine):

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

The backend tests use a fresh SQLite file database. Migrations are also tested against live PostgreSQL 16, including upgrade and downgrade round trips.

## Tech stack

- Frontend: Next.js, TypeScript, Tailwind CSS, shadcn/ui
- Backend: Python, FastAPI, Pydantic, SQLAlchemy
- AI: LangGraph for orchestration, LiteLLM for model routing, structured outputs, tool calling
- Data: PostgreSQL with pgvector, Redis
- Background processing: Celery, backed by Redis
- Infrastructure: Docker, Docker Compose, AWS ready deployment
- Testing: Pytest, integration tests, contract tests

Money is integer minor units with a currency code. See `docs/decisions/0002-money-minor-units.md`.

Architecture style: modular monolith first. Background workers run separately where appropriate. No unnecessary microservices.

## How it works

```
Seller connects a store (official API OAuth or CSV import)
  -> products, listings, inventory, orders sync into PostgreSQL
  -> agents observe the stored data and prepare decisions
  -> permission engine checks agent, store, action, and spending limit
  -> seller approves where required (Approval Centre)
  -> agent executes, verifies the result, and reports
```

- `apps/web`: Next.js frontend, 33 routes, TypeScript, Tailwind CSS, shadcn/ui.
- `apps/api`: FastAPI backend: routers, models, auth, security, agents, billing, analytics. Alembic migrations in `apps/api/alembic`, pytest suite in `apps/api/tests`.
- `packages/shared`: shared types and contracts used by web and api.
- Celery workers run the background jobs: sync, reports, notifications, alert rules, retention, AI cost budgets.
- PostgreSQL is the system of record. Redis is used for queues, cache, and rate limiting, not as a system of record.

## Repository layout

```text
apps/
  web/              Next.js frontend, TypeScript, Tailwind CSS, shadcn/ui
  api/              FastAPI backend, Python, Pydantic, SQLAlchemy
    app/            Application code: routers, models, auth, security, agents, billing
    alembic/        Database migrations, version controlled
    tests/          Pytest suite
packages/
  shared/           Shared types and contracts used by web and api
docs/
  decisions/        Architecture decision records
  deployment/       Runbooks, backup and restore, production readiness checklist
  launch/           Production readiness review
  product/          Product documentation
  support/          Support guides
  security/         Security audit reports
scripts/
  dev.sh            Start the development environment without Docker
  test.sh           Run the backend tests and frontend typecheck and lint
  load_test.py      Local load and stress test
  backup_restore_test.py   Local backup and restore test
  security_audit.py        Security self-audit checks
docker-compose.yml  Development environment with Postgres, Redis, API, worker, web
```

## Documentation

- `DATABASE.md`: data model, 102 tables, tenant isolation, RLS
- `API.md`: API conventions
- `SECURITY.md`: security model. Read this before touching auth, credentials, permissions, or tenant isolation. This document is not a penetration test or a claim that the product is secure.
- `docs/decisions/`: 13 architecture decision records
- `docs/product/`: product documentation: the 18 dashboard modules, the 8 agents, the OBSERVE to REPORT cycle, the permission model
- `docs/support/`: support guides: getting started, connecting a store, agent permissions, approvals, billing, getting help
- `docs/deployment/`: deployment runbook, backup and restore procedures, production readiness checklist
- `docs/launch/production-readiness-review-1.5.md`: final review, verdict NO-GO, with the 14 open conditions
- `docs/security-audit-v1.5.md`: security self-audit, 14 checks passed

## Configuration

Copy `.env.example` to `.env`. It lists variable names and placeholder values only. It contains no real keys, tokens, passwords, or account identifiers. Never commit a real `.env` file.

## Contributing

See `CONTRIBUTING.md`. The short version: read the existing code and docs first, make small changes, add or update tests with the change, do not invent data or metrics, and do not mark incomplete work complete.

## Security

See `SECURITY.md`. Do not open a public issue for a security problem. Report it privately to the repository owner.

## License

MIT. See `LICENSE`.
