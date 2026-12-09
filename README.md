# SellerPilot AI

SellerPilot AI is an agentic ecommerce operations platform for sellers on eBay, Amazon, Shopify, dropshipping platforms, and wholesale supplier platforms. It watches connected stores, finds problems and opportunities, prepares decisions, and carries out only the actions a seller has authorised.

This repository is at version 0.1. This version contains product definition and technical architecture documents only. There is no application code, no running service, and no live marketplace connection in v0.1.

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

Planned layout for v0.2 onward. These folders do not exist yet in v0.1.

```text
apps/
  web/              Next.js frontend, TypeScript, Tailwind CSS, shadcn/ui
  api/              FastAPI backend, Python, Pydantic, SQLAlchemy
packages/
  shared/           Shared types and contracts used by web and api
docs/
  decisions/        Architecture decision records, added as decisions are made
```

In v0.1 the architecture documents live in the repository root, not in docs/. See the file list below.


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

Background processing: Celery or Dramatiq. The choice is recorded in ARCHITECTURE.md and will be settled in v0.2. The design does not depend on which of the two is chosen.

Infrastructure: Docker, Docker Compose, AWS ready deployment.

Testing: Pytest, Playwright, integration tests, contract tests.

Architecture style: modular monolith first. Background workers run separately where appropriate. No unnecessary microservices at the MVP stage.

## Documentation map

Start with `ARCHITECTURE.md` for the system design. Read `DATABASE.md` for the data model. Read `API.md` for API conventions. Read `SECURITY.md` before touching auth, credentials, permissions, or tenant isolation. Read `PROJECT_STATUS.md` for what is done in the current version and what is still blocked.

## Status and honesty

Current version: 0.1, Product Definition and Technical Architecture.

Status in v0.1:

- Done: product scope, personas, seller workflows, eight agent definitions, agent interaction contracts, MVP scope, monetization strategy, marketplace API capabilities and restrictions, customer acquisition strategy, system architecture, multi-tenant architecture, database ERD, API conventions, authentication architecture, agent orchestration architecture, permission architecture, background job architecture, integration architecture, observability strategy, and the eight documentation files listed above.
- Not done: all application code, all integrations, all agents as running code, billing, and production deployment. Those are later versions in ROADMAP.md.
- Customers: 0. Interviews conducted: 0. Paying customers: 0. Pilot sellers: 0. No validation is claimed.
- Live integrations: none. No eBay, Amazon SP-API, Shopify, supplier, Stripe, or LLM account is connected in this repository.

See `PROJECT_STATUS.md` for the full list of limits and blockers.

## Getting started

There is nothing to run in v0.1. Do not try to start the application from this version.

From v0.2 onward, setup will be documented here with the exact commands, required environment variables, and how to run the test suite. The v0.2 acceptance test is that the complete development environment starts reliably with documented commands.

## Environment variables

Copy `.env.example` to `.env` when application code exists. In v0.1 the file lists variable names and placeholder values only. It contains no real keys, tokens, passwords, or account identifiers. Never commit a real `.env` file.

## Contributing

See `CONTRIBUTING.md`. The short version: read the existing code and docs first, make small changes, add or update tests with the change, do not invent data or metrics, and do not mark incomplete work complete.

## License

No license file is present in v0.1. Add a license before any public release or open source distribution. Do not assume a license.
