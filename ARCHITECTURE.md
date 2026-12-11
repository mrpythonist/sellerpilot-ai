# SellerPilot AI Architecture

Version: 0.3
Status: Approved design for implementation. v0.2 and v0.3 code implements this design. Where code and this document disagree, stop and fix the disagreement before continuing. Do not silently change the design in code.

This document is the implementation plan for the whole platform. Later versions build the code described here. If code and this document disagree, stop and fix the disagreement before continuing. Do not silently change the design in code.

## 1. Product scope

### 1.1 In scope

SellerPilot AI helps a seller run day to day ecommerce operations on eBay, Amazon, Shopify, dropshipping platforms, and wholesale supplier platforms. The product covers:

- Connecting stores through official OAuth and permitted APIs.
- Synchronising products, listings, inventory, orders, and customers.
- Monitoring stores for stock problems, price changes, listing quality, supplier changes, order exceptions, and customer messages.
- Researching products using evidence from permitted sources.
- Calculating profit with deterministic formulas from stored inputs.
- Preparing listing, inventory, supplier, support, and order actions for approval.
- Executing only authorised actions, then verifying the result against the marketplace response.
- Reporting what agents did, what changed, and what financial effect was calculated from real data.

### 1.2 Out of scope

The following are not part of SellerPilot AI:

- Scraping marketplaces, automating marketplace logins, extracting cookies or sessions, rotating proxies, or any method that bypasses marketplace controls.
- Retail arbitrage automation, meaning buying from one marketplace and shipping directly to a buyer on another marketplace. That is a policy violation on the marketplaces involved and is not built.
- Claiming private competitor data, exact seven day sold counts, or sales figures that the APIs used do not provide.
- Guaranteeing sales, ranking, profit, or account standing.
- Acting as a payment processor, tax advisor, legal advisor, or customs broker.
- Replacing a seller's judgment on refunds, disputes, legal issues, and other high impact decisions. The product prepares and recommends. The seller decides, unless a narrow automation policy has been explicitly configured and the action stays inside its limits.

### 1.3 Operating cycle

Every agent workflow follows this cycle:

1. Observe: read current business state from the shared context and from a permitted source.
2. Analyze: compare against history, rules, and other agents' findings.
3. Decide: produce a decision record with trigger, evidence, sources, analysis, recommendation, confidence, estimated financial impact, risk, required permission, and execution status.
4. Approve: stop for seller approval where the permission level or the action requires it.
5. Execute: perform the authorised action through the integration adapter, once, with an idempotency key.
6. Verify: read back the result from the marketplace or supplier source and record whether it matched the expected outcome.
7. Report: write the outcome to execution history, notifications, and the dashboard.

A workflow that cannot verify its result is recorded as unverified. It is not recorded as a success.

### 1.4 MVP scope

The MVP is complete at v1.1.2. It includes:

- v0.2 and v0.3: monorepo, auth, multi-tenancy, RBAC, audit logging.
- v0.4: integration framework, adapter interface, OAuth, secure credential storage, token refresh, rate limits, webhooks, retries, idempotency, CSV import, capability registry.
- v0.5: Shopify and eBay connections and synchronisation of supported data.
- v0.6: Amazon SP-API connection and synchronisation of supported data, plus supplier CSV imports and supplier mapping. Live supplier APIs only where a supported official API exists.
- v0.7: unified product model and product research with explainable ranking.
- v0.8: deterministic profit calculations with audit trail.
- v0.9: inventory and supplier intelligence.
- v1.0: LangGraph agent infrastructure with shared context, persistent execution, tracing, timeouts, retries, and human approval interrupts.
- v1.0.1 to v1.0.5: Product Research, Competitor Intelligence, Listing Optimization, Customer Support, and Order Operations agents as working agents with approval workflows.
- v1.1 to v1.1.2: automation and decision engine with multi-agent workflows, a business rule engine, purchase orders with approval based ordering, and autonomous listing operations.

Post MVP work is v1.3 closed beta, v1.3.1 public launch, v1.4 advanced intelligence and dropshipping intelligence, and v1.5 production scale and enterprise. v1.2 billing and reporting is built in Phase 6: Stripe test mode only with a stub provider when no key is configured, plans as configurable limits only, and no prices set yet. v1.3 and v1.3.1 are built partial in Phase 7: the launch tooling that needs no real sellers (landing page, pricing page, demo environment, onboarding and support workflows, documentation, draft legal documents, monitoring and alerting code, deployment runbook, beta-readiness report). The real-world parts (beta sellers, real stores, production deployment, domain, live billing, lawyer review) stay open and are Aqib only. v1.4 and v1.4.1 are built in Phase 8: transparent statistics forecasting, trend and opportunity alerts, supplier risk prediction, lexicon sentiment, multi-agent planning over the Phase 5 workflows, agent performance and workflow optimization from stored executions, advanced reporting, and dropshipping monitoring with approval-based supplier switching. No machine learning model is involved; forecasting is statistics from stored history only.

Amazon, supplier live APIs, advanced forecasting, beta, and launch are not MVP. They are later versions, and their acceptance depends on real accounts and real sellers, which are Aqib only.

## 2. Target customer personas

These personas are the design target. No interviews have been conducted yet, so these are working assumptions to test in v1.3, not validated facts.

### Persona 1: Solo eBay reseller

- Sells used and new items on eBay, usually alone, often part time at first.
- Needs: find products that sell, price them sensibly, keep listings complete, avoid stock mistakes.
- Pain: time spent checking listings and prices by hand, unclear profit after fees and shipping.
- Tech level: comfortable with eBay, less comfortable with dashboards and settings.
- What matters: clear profit per item, simple approvals, low cost.

### Persona 2: Small Amazon seller

- Sells a small catalog on Amazon, often with FBA or merchant fulfilled stock.
- Needs: inventory accuracy, fee and profit visibility, order exception alerts.
- Pain: Amazon fees and returns eat margin, stockouts lose ranking, support messages pile up.
- Tech level: comfortable with Seller Central, wants fewer manual checks.
- What matters: accurate profit after Amazon fees, stockout warnings, fast exception handling.

### Persona 3: Shopify store owner

- Runs a direct to consumer store on Shopify, often with dropshipping or wholesale supply.
- Needs: supplier stock and price monitoring, listing quality, customer support help, order tracking.
- Pain: supplier price or stock changes without warning, support replies take time, profit per product is unclear.
- Tech level: comfortable with Shopify admin and apps.
- What matters: supplier reliability, listing quality, support speed.

### Persona 4: Dropshipper

- Lists products sourced from suppliers, holds little or no stock.
- Needs: supplier stock and price monitoring, shipping time tracking, fulfillment monitoring, alternative suppliers.
- Pain: supplier failure shows up as a customer complaint, not as a warning.
- Tech level: comfortable with supplier platforms and CSV files.
- What matters: early supplier failure alerts, profit impact of a supplier change, approval before switching suppliers.

### Persona 5: Multi-channel small business

- Sells the same products on two or more channels, with a small team.
- Needs: one view of products, inventory, orders, and profit across channels, plus roles for team members.
- Pain: inventory and pricing drift between channels, team members need different permissions.
- Tech level: comfortable with tools, wants roles and audit logs.
- What matters: tenant and role control, consistent inventory, audit trail.

## 3. Seller workflows

### 3.1 Onboard and connect a store

1. Seller registers, verifies email, creates an organization.
2. Seller connects a store through OAuth on the marketplace site. SellerPilot AI never asks for marketplace passwords.
3. The platform stores encrypted tokens, runs an initial synchronisation, and shows sync status and last synchronisation time.
4. The seller reviews what synced, what did not sync, and why. Unavailable fields are listed as unavailable, not filled with guesses.

### 3.2 Daily operations loop

1. The dashboard shows connected stores, orders monitored, products monitored, active agents, pending approvals, critical alerts, detected opportunities, and estimated financial impact from real stored data.
2. The seller reviews pending approvals first, then critical alerts.
3. Agents run scheduled and event driven workflows in the background.
4. Every agent action is recorded in execution history with its decision record.

### 3.3 Research a product

1. Product Research Agent discovers a candidate from eBay trends and category data.
2. It checks recent demand, reviews, competition, and supplier exact match.
3. Profit Intelligence calculates profit from stored costs, fees, shipping, and returns allowance.
4. The product is ranked with an explainable score. Each ranking dimension shows its value and its data source.
5. The seller adds the product to a watchlist or dismisses it. No product is listed automatically.

### 3.4 Fix a listing

1. Listing Optimization Agent analyses a listing and scores completeness and quality.
2. It prepares a draft title, description, keywords, and missing attributes.
3. The seller reviews the before and after comparison and approves or rejects the draft.
4. Only after approval does the platform publish the change through the marketplace API.
5. The platform reads back the listing and records whether the change applied.

### 3.5 Reorder stock

1. Inventory Intelligence detects low days of inventory or a stockout risk.
2. Supplier Intelligence compares suppliers on price, availability, shipping estimate, and reliability history.
3. Profit Intelligence recalculates margin for each supplier option.
4. A purchase recommendation is prepared with spending limit checks.
5. The seller approves the purchase request. No purchase is placed automatically unless a narrow automation policy has been explicitly configured and the amount is inside its limit.

### 3.6 Handle a customer message

1. Customer Support Agent synchronises the message through the approved marketplace messaging API.
2. It classifies the message, retrieves order and customer context, and drafts a response.
3. Routine questions use approved templates. Refund, return, dispute, and legal cases are escalated to the seller.
4. The seller approves or edits the draft before it is sent, unless a narrow automation policy covers that exact message type.

### 3.7 Resolve an order exception

1. Order Operations Agent detects a payment issue, fulfillment delay, tracking inconsistency, late delivery risk, supplier stock problem, or cancellation request.
2. It classifies the exception and prepares resolution options.
3. The seller approves a resolution. The platform executes only the authorised action.
4. The platform verifies the outcome and records it. If verification fails, the exception stays open.

## 4. The eight agents

All eight agents are built in v1.0: five LangGraph workflow agents (Product Research, Competitor Intelligence, Listing Optimization, Customer Support, Order Operations) and the three deterministic agents from Phase 3 (Inventory, Profit, Supplier Intelligence), all registered in the same registry and visible through the same configuration, runs, and execution history. See docs/decisions/0008-agent-orchestration.md for the orchestration design.

All agents share the Business Context Engine. No agent keeps its own separate copy of business facts. Each agent has a default permission level. Defaults are restrictive. A seller can raise a permission only by explicit configuration, and every change is audit logged.

### 4.1 Product Research Agent

Purpose: discover trending, profitable, commercially viable products.

Responsibilities:

- Discover trending products across eBay categories, starting with eBay trend discovery before wholesale supplier matching.
- Identify newly popular products and products with increasing demand.
- Evaluate recent demand and sales velocity where verified data is available.
- Analyze product reviews and ratings.
- Monitor competition and listing saturation.
- Distinguish sold out inventory from verified sales. A listing that is out of stock is not recorded as a sale.
- Find exact product matches on wholesale platforms by GTIN, UPC, EAN, title, image, and text similarity where data is available.
- Compare supplier availability and prices.
- Calculate estimated profit margins with Profit Intelligence, using deterministic formulas.
- Evaluate shipping, fees, returns, and operational risks.
- Rank products by demand, supplier match, profitability, and risk, with an explainable score.

Limits: no exact seven day sold data is claimed unless the source actually provides it. If data is unavailable, the agent marks it unavailable and reduces confidence. Research history, reports, watchlists, and scheduled research are stored.

Default permission: Observe and Recommend. It does not list products or place orders.

### 4.2 Competitor Intelligence Agent

Purpose: monitor competitor listings from permitted public data and report changes.

Responsibilities:

- Track competitor product listings the seller has configured.
- Track price changes and pricing patterns.
- Compare listing titles and descriptions.
- Monitor availability where data permits.
- Detect new competing products.
- Identify changes in ratings and reviews where supported.
- Generate competitive intelligence reports.
- Alert sellers about important changes.

Limits: never monitor private competitor data. Never claim access to a competitor's sales, inventory, or account data. Only data available through permitted APIs and public listings is used.

Default permission: Observe and Recommend.

### 4.3 Listing Optimization Agent

Purpose: improve listing quality and completeness, as drafts, for seller approval.

Responsibilities:

- Analyze existing listings and score quality and completeness.
- Identify missing product information and attributes.
- Generate optimized titles and improved descriptions.
- Recommend relevant keywords.
- Improve listing structure.
- Generate marketplace specific content.
- Compare before and after listing quality.

Limits: all listing changes must respect marketplace policies and seller permissions. Do not publish or overwrite listings without the required authorization. Drafts are stored until approved.

Default permission: Draft. Publishing requires approval.

### 4.4 Inventory Intelligence Agent

Purpose: monitor inventory levels and warn before stock problems become lost sales.

Responsibilities:

- Monitor inventory levels and stock movement history.
- Track inventory velocity.
- Estimate days of inventory remaining.
- Identify potential stockouts and overstock situations.
- Estimate replenishment requirements.
- Monitor supplier availability.
- Generate restocking recommendations.
- Detect inventory inconsistencies between channels and suppliers.

Limits: estimates are labelled as estimates, with the formula and inputs shown. The agent does not place purchase orders by itself.

Default permission: Observe and Recommend.

### 4.5 Profit Intelligence Agent

Purpose: calculate profit deterministically from stored inputs. This agent does not use a language model to produce profit figures.

Responsibilities:

- Calculate product acquisition costs, marketplace fees, payment processing fees, shipping, taxes where applicable, packaging, fulfillment, advertising allocation, and returns allowance.
- Calculate gross profit, net contribution, ROI, and profit margins.
- Calculate break even price and minimum selling price.
- Compare supplier alternatives on profit.
- Simulate pricing changes with the same formulas and stored inputs.
- Keep a calculation audit trail for every figure shown.

Limits: every calculation must show inputs, assumptions, and formula. If an input is missing, the calculation is marked incomplete and the missing input is named. No figure is filled in by a language model.

Default permission: Observe. It writes calculations and audit records, not marketplace data.

### 4.6 Supplier Intelligence Agent

Purpose: monitor suppliers and warn about price, stock, and reliability changes.

Responsibilities:

- Monitor supplier pricing and stock availability.
- Compare wholesale suppliers.
- Identify price increases and discontinued products.
- Track shipping estimates.
- Evaluate supplier reliability using available historical data.
- Identify alternative suppliers.
- Notify sellers of supplier problems.

Limits: start with permitted APIs, feeds, CSV uploads, and supported supplier integrations. No scraping. Reliability scores use only recorded history. A supplier with no history gets no reliability score, not a guessed score.

Default permission: Observe and Recommend.

### 4.7 Customer Support Agent

Purpose: triage and draft customer support replies, with human control on sensitive cases.

Responsibilities:

- Categorize incoming customer messages.
- Answer common questions from stored order and product data.
- Retrieve order information.
- Draft personalized responses.
- Track unresolved conversations.
- Identify complaints, refund requests, and return requests.
- Escalate sensitive cases.
- Maintain conversation history.

Limits: use approved marketplace messaging APIs. Require human approval for sensitive refunds, disputes, legal issues, and other high impact responses, unless a seller has explicitly configured a narrowly defined automation policy for that exact case type.

Default permission: Draft. Sending requires approval except inside an explicit narrow policy.

### 4.8 Order Operations Agent

Purpose: detect order exceptions and coordinate resolution.

Responsibilities:

- Monitor incoming orders.
- Detect payment issues, fulfillment delays, supplier stock problems, tracking inconsistencies, late deliveries, cancellation requests, and failed fulfillment.
- Create resolution workflows.
- Notify sellers about exceptions.
- Verify the outcome of authorized actions.

Limits: do not automatically cancel, refund, or modify high impact orders without appropriate authorization.

Default permission: Observe and Recommend. Executing a resolution requires approval.

## 5. Agent interaction contracts

Agents do not call each other directly with free text. They communicate through stored records and a shared state schema.

### 5.1 Shared business context

The Business Context Engine holds, per organization:

- Seller profile and organization settings.
- Connected stores and their sync status.
- Products, listings, inventory, orders, customers, suppliers.
- Pricing rules, fee rules, tax configuration, shipping rules.
- Historical performance and agent execution history.
- Active approvals, permissions, spending limits, and emergency stop state.

Context is retrieved by organization id and store id. An agent receives only the context its task needs. Context retrieval is logged.

### 5.2 Decision record

Every significant decision is stored as a decision record with these fields:

- Trigger: what started the decision.
- Evidence: the stored facts used.
- Data sources: which APIs, files, or records provided the evidence.
- Analysis: the reasoning steps taken.
- Recommendation: what is proposed.
- Confidence: a score from 0 to 1 with the reason for that score, including which data was missing.
- Estimated financial impact: calculated from stored inputs, or marked as not calculable with the reason.
- Risk assessment: what could go wrong and how likely it is.
- Required permission: the permission level needed to execute.
- Execution status: pending, approved, rejected, executed, failed, or verified.
- Verification result: the read back result, or marked unverified.

### 5.3 Agent events

Agents emit typed events, not free text messages. Event types include:

- `product.researched`
- `competitor.price_changed`
- `listing.draft_created`
- `inventory.low_stock`
- `profit.recalculated`
- `supplier.price_changed`
- `support.message_received`
- `order.exception_detected`
- `decision.created`
- `approval.requested`
- `approval.granted`
- `approval.rejected`
- `action.executed`
- `action.verified`
- `action.failed`

Each event carries organization id, store id where relevant, agent name, timestamp, correlation id, and a reference to the stored record it concerns.

### 5.4 Handoff format

When one agent hands work to another, the handoff is a stored record with:

- Source agent and target agent.
- Decision record id.
- The specific question or task.
- The evidence and data sources.
- The deadline or timeout.
- The permission context, so the target agent cannot gain a permission the source agent did not have.

Example, supplier price increase:

1. Supplier Intelligence Agent detects the change and emits `supplier.price_changed`.
2. Profit Intelligence Agent recalculates margins and emits `profit.recalculated`.
3. Competitor Intelligence Agent checks market prices and emits `competitor.price_changed` if relevant.
4. Decision Engine evaluates alternatives and creates a decision record.
5. Seller receives a recommendation in the Approval Center.
6. Authorised actions are executed.
7. Results are verified and reported.

## 6. System architecture

### 6.1 Style

Modular monolith first. One backend application with clear module boundaries, one frontend application, one database, one queue system. Background workers run as separate processes from the same codebase. No unnecessary microservices at the MVP stage.

Modules inside the backend:

- `auth`: registration, login, sessions, password recovery, email verification.
- `organizations`: organizations, memberships, roles.
- `stores`: store connections, sync state, diagnostics.
- `integrations`: adapter interface, OAuth, tokens, webhooks, rate limits, capability registry.
- `products`: unified product model, mapping, deduplication, search.
- `listings`: listing data, quality scoring, drafts.
- `inventory`: stock levels, movements, velocity, reorder logic.
- `orders`: orders, exceptions, fulfillment, tracking.
- `customers`: customers, messages, conversations.
- `suppliers`: supplier profiles, catalogs, prices, availability, reliability.
- `profit`: deterministic calculations, audit trail, simulations.
- `agents`: agent registry, configuration, execution engine, tracing.
- `decisions`: decision records, approvals, execution history.
- `permissions`: permission checks, spending limits, emergency stop, audit log.
- `billing`: plans, usage metering, Stripe integration, enforcement.
- `notifications`: in app and email notifications, summaries, reports.

Each module owns its own tables, services, and API routes. Modules communicate through service interfaces, not by reading each other's tables directly, except for the shared context read path which is tenant scoped.

### 6.2 Component diagram

```text
Seller browser
    |
    v
Next.js frontend (apps/web)
    | HTTPS, JSON
    v
FastAPI backend (apps/api)
    |-- auth, organizations, RBAC, permissions
    |-- stores, integrations, adapters (Shopify, eBay, Amazon, suppliers, CSV)
    |-- products, listings, inventory, orders, customers, suppliers, profit
    |-- agents, decisions, approvals, notifications, billing
    |
    |-- PostgreSQL (business data, LangGraph checkpoints, audit log)
    |-- Redis (queues, cache, rate limit counters, idempotency keys)
    |-- Celery or Dramatiq workers (sync, agent runs, notifications, reports)
    |
    v
Marketplace APIs (eBay, Amazon SP-API, Shopify Admin API)
Supplier APIs and CSV imports
Stripe (billing, test mode first)
Email provider (notifications, verification)
LLM provider through LiteLLM (agent reasoning only, never profit figures)
```

### 6.3 Request flow

1. Browser calls the API with a Bearer access token.
2. Auth middleware validates the token and loads the user and organization.
3. Permission middleware checks the route, the role, and the tenant.
4. The service loads data scoped to the organization id. Every query includes the organization id.
5. The service validates input with Pydantic, runs the business logic, writes an audit record where required, and returns a typed response.
6. Errors return a structured error body with a stable error code. No stack trace is returned to the client.

### 6.4 Agent execution flow

1. A trigger arrives: schedule, webhook, event, or manual run.
2. The orchestrator loads the agent configuration, the shared context, and the permission state.
3. LangGraph runs the workflow as a state graph. State is persisted after each step.
4. If the workflow reaches a human approval interrupt, execution pauses and an approval is created. The seller approves or rejects it in the Approval Center.
5. On approval, execution resumes from the persisted state. It does not restart from the beginning.
6. Tool calls go through the tool registry. Each tool call is logged with inputs, outputs, duration, and token use.
7. On timeout or failure, the workflow retries inside its configured limits, then marks the run failed and writes the error to execution history. Failed runs go to the dead letter queue for inspection.
8. On success, the workflow verifies its result and writes a decision record and execution record.

### 6.5 Data flow for synchronisation

1. A sync job is queued per store, with an idempotency key.
2. The worker calls the marketplace API through the adapter, respecting rate limits.
3. The adapter normalises the response into the unified product, listing, inventory, and order models.
4. Changes are written in a transaction, with sync state and last synchronisation time updated in the same transaction.
5. Sync errors are recorded per store with the error code, the failed operation, and the retry count. The sync does not silently skip failures.

## 7. Multi-tenant architecture

### 7.1 Tenancy model

One database, one schema, tenant column on every business table. The tenant is the organization. A user belongs to one or more organizations through memberships. A store belongs to exactly one organization.

Rules:

- Every business query includes `organization_id`. A query without it is a bug, not a feature.
- The API never accepts an organization id from the client as the authority. The organization is taken from the authenticated session and membership. A user can only act inside organizations they belong to.
- Store ownership is checked on every store operation. A user cannot read, sync, disconnect, or act on a store that belongs to another organization.
- Credentials and tokens are stored per store, encrypted, and never returned in API responses.
- Audit logs record organization id, user id, action, resource, and result.

PostgreSQL row level security is planned as defence in depth in v0.3, in addition to application level checks, not as a replacement for them. The application checks are the primary control. Row level security is not relied on alone.

### 7.2 Roles

Roles inside an organization:

- Owner: full control, including billing, members, permissions, emergency stop, and deletion.
- Admin: manage stores, agents, permissions, and members except billing and owner transfer.
- Manager: approve actions, manage listings, inventory, suppliers, and support, no billing or permission changes.
- Operator: run approved workflows, draft listings and replies, no approvals, no permission changes.
- Viewer: read only, no actions, no drafts, no approvals.

Roles are enforced in the API and in the frontend. Frontend hiding is not a security control. The API check decides.

### 7.3 Data isolation checks

Tenant isolation is tested in v0.3 with tests that:

- Create two organizations with stores, products, orders, and approvals.
- Try to read, update, and delete the other organization's records from each organization.
- Try to use another organization's store id, product id, and approval id.
- Verify that every attempt fails with an authorization error and that no data leaks in list responses, search results, or error messages.

## 8. Database

Full detail is in `DATABASE.md`. Summary here:

- PostgreSQL is the only system of record for business data.
- Tables are grouped by module: auth, organizations, stores, integrations, products, listings, inventory, orders, customers, suppliers, profit, agents, decisions, permissions, billing, notifications.
- Every business table has `id`, `organization_id`, `created_at`, `updated_at`, and a soft delete or archive field where deletion must be auditable.
- Migrations are version controlled with Alembic. No manual schema changes in production. Every migration has an up and a down path, and is tested against a fresh database.
- pgvector stores embeddings for product matching and support context retrieval. Embeddings are an aid to matching. They do not replace GTIN, SKU, or exact supplier matching, and they do not invent a match.
- Redis stores queues, cache, rate limit counters, and idempotency keys. Redis is not a system of record. If Redis data is lost, business data in PostgreSQL is still correct, and jobs can be requeued from stored state.

## 9. API conventions

Full detail is in `API.md`. Summary:

- Base path `/api/v1`. Version in the path. Breaking changes get a new version.
- JSON only. Dates in UTC, ISO 8601. Money in integer minor units with a currency code, settled in v0.2 and recorded in API.md and in docs/decisions/0002-money-minor-units.md. No decimal money representation is used.
- Auth: Bearer JWT access token, short lived, plus a refresh token. API keys for server to server access are planned in v0.3.
- Pagination: cursor or offset with a limit, consistent across list endpoints.
- Errors: structured body with `code`, `message`, and `details`. Stable codes, for example `unauthorized`, `forbidden`, `not_found`, `validation_error`, `rate_limited`, `conflict`.
- Idempotency: clients send an `Idempotency-Key` header for POST actions that change state. The server stores the key and the result, and returns the same result on retry.
- Rate limiting: per organization and per user, with `429` and a retry hint.
- Webhooks from marketplaces are verified by signature before any processing, and are stored raw before normalisation.

## 10. Authentication architecture

Full detail is in `SECURITY.md`. Summary:

- Registration with email verification. Login with email and password. Password recovery through a time limited token sent by email.
- Passwords are hashed with Argon2id. Plain passwords are never stored or logged.
- Sessions use short lived JWT access tokens and rotating refresh tokens. Refresh tokens are stored hashed and can be revoked.
- Email verification and password recovery require a real mail provider. In v0.2 and v0.3 the mail provider is a configuration item. Without it, verification emails cannot be sent, and that is recorded as a blocker, not worked around with fake verification.
- OAuth is used for marketplace connections, not for marketplace passwords. SellerPilot AI never stores marketplace passwords.
- API authentication for the frontend uses the same JWT flow. Server to server API keys are planned in v0.3.
- Failed login attempts are rate limited and logged. Account lockout is time based, not permanent, and is recorded in the audit log.

## 11. Agent orchestration architecture

- Framework: LangGraph. Workflows are state graphs with named nodes, edges, and conditional branches.
- State: typed Pydantic state per workflow, persisted in PostgreSQL through LangGraph checkpoints. A workflow can resume after a restart or an approval pause.
- Registry: agents are registered by name, version, configuration schema, default permission, and allowed tools. An unregistered agent cannot run.
- Configuration: per organization agent settings, including enabled or disabled, schedule, model, token budget, timeout, retry limits, and permission level.
- Tools: tools are registered functions with a typed input and output schema. Agents call tools, they do not call marketplace APIs directly. Tool calls are logged.
- Model routing: LiteLLM routes model calls, applies per organization token budgets, and records token use per run. If the token budget is reached, the run stops and records that it stopped for budget, it does not silently continue.
- Structured outputs: agent outputs are validated against Pydantic schemas. Invalid output is retried inside limits, then recorded as a failure.
- Timeouts: per node and per run. A timed out run is recorded as timed out, not as a success.
- Retries: bounded retries with backoff for transient failures. Permanent failures are not retried.
- Tracing: every run has a trace id, node timings, tool calls, token use, and errors. Traces are stored and viewable in execution history.
- Human approval interrupts: LangGraph interrupts pause the graph before a controlled action. Approval or rejection resumes or ends the run. The interrupt state is persisted.
- Failure recovery: failed runs are recorded with the error, the last good state, and the retry count. A failed run can be resumed or retried by an operator with the right permission. It cannot be marked complete without a successful verified run.

## 12. Permission architecture

Permission levels, from lowest to highest:

1. Observe: read only monitoring.
2. Recommend: generate suggestions and reports.
3. Draft: prepare changes without publishing.
4. Approve: request seller approval. This is a workflow step, not a permission to execute.
5. Execute: perform explicitly authorised actions.

Rules:

- Permissions are set per agent, per store, and per action. The most restrictive setting applies.
- Spending limits are set per organization, per agent, and per action type. An action over its limit requires approval, even if the agent has Execute permission.
- Approval requirements are set per action type. Listing publish, customer message send, refund, cancellation, and purchase are approval required by default.
- Audit logs record every permission change, every approval, every rejection, every execution, and every emergency stop.
- Emergency stop: an owner or admin can stop all agent execution for an organization immediately. Running workflows are cancelled at the next safe point, no new workflows start, and the stop is audit logged. Restarting requires an owner or admin action.
- Revocation: permissions, tokens, and store connections can be revoked at any time. Revocation takes effect for new work immediately and cancels queued work for that store or agent.

Permission check order for an action:

1. Is the emergency stop active? If yes, deny.
2. Does the user or agent have the required role?
3. Does the agent have the required permission level for this agent, store, and action?
4. Is the amount inside the spending limit?
5. Is approval required, and has it been granted for this specific action?
6. Is the action inside the plan limits and usage quota?

If any check fails, the action is denied and the denial is logged.

## 13. Background job architecture

- Queue system: Celery, backed by Redis. The choice was settled in v0.2, see docs/decisions/0001-celery-vs-dramatiq.md. Jobs are plain functions with typed inputs, idempotency keys, and bounded retries, so the choice can be revisited without rewriting the jobs.
- Queues: `default` for general work, `sync` for marketplace synchronisation, `agents` for agent runs, `notifications` for email and in app notifications, `reports` for daily and weekly reports.
- Every job has an idempotency key, a maximum retry count, a backoff policy, and a timeout. Jobs are safe to retry: they check stored state before acting, so a retry does not duplicate an action.
- Dead letter queue: jobs that exhaust retries are moved to the dead letter queue with the error, inputs, and retry history. They are inspected by an operator, not silently dropped.
- Scheduled jobs: product research schedules, inventory checks, supplier checks, daily summaries, and weekly reports run on a schedule stored in the database, not only in code.
- Workers scale by adding worker processes. Queue depth, worker errors, and job duration are monitored.
- Long running agent runs do not block API requests. The API queues the run and returns a run id. The frontend polls or receives the result through the execution history endpoint.

## 14. Integration architecture

### 14.1 Adapter interface

Every marketplace and supplier integration implements the same adapter interface. The interface defines:

- `connect`: start OAuth, store tokens.
- `refresh_token`: refresh an expired token.
- `sync_products`, `sync_listings`, `sync_inventory`, `sync_orders`: synchronise supported data.
- `get_product`, `get_listing`, `get_order`: read a single record.
- `publish_listing_draft`: publish an approved draft, where the marketplace supports it.
- `send_message`: send an approved customer message, where the marketplace supports it.
- `disconnect`: revoke tokens and stop sync.
- `health`: report connection health, last sync, last error, and rate limit state.
- `capabilities`: return the capability registry entry for this provider.

An adapter that does not support an operation returns a clear not supported result. It does not fake the operation.

### 14.2 OAuth and tokens

- OAuth flows run on the marketplace site. SellerPilot AI stores the resulting access and refresh tokens encrypted.
- Token encryption: AES-256-GCM with a key from the environment in v0.2, moving to a managed secret store in production. Keys are never committed, never logged, and never returned in API responses.
- Token refresh runs before expiry, with retries and error logging. A failed refresh marks the connection as needing reconnection and notifies the seller. It does not keep retrying forever.
- Token revocation on disconnect deletes the stored tokens and calls the provider revoke endpoint where one exists.

### 14.3 Rate limits, retries, webhooks, idempotency

- Rate limits: each adapter tracks the provider's limits and applies a token bucket per store. When a limit is near, sync slows down. When a limit is hit, the job backs off and retries later. Rate limit errors are logged, not treated as data errors.
- Retries: bounded retries with backoff for transient errors. Permanent errors, such as a deleted listing or a revoked token, are not retried.
- Webhooks: each provider webhook is verified by signature, stored raw, then normalised. Duplicate webhook deliveries are deduplicated by event id.
- Idempotency: every outbound marketplace action carries an idempotency key stored in PostgreSQL. A retry with the same key returns the stored result instead of repeating the action.

### 14.4 Capability registry

The capability registry is a stored record per provider and version. It lists every operation, whether it is supported, partially supported, or not supported, and what data it returns. Example entries:

- Shopify: OAuth supported, product sync supported, inventory sync supported, order sync supported, webhooks supported, listing publish through Admin API supported where the store allows it.
- eBay: OAuth supported, active listing sync supported, product information retrieval supported, order sync where supported, inventory sync where supported. Exact seven day sold data: not claimed, because the APIs used do not provide an exact seven day sold count as a field. This is recorded in the registry, not assumed.
- Amazon SP-API: authorisation through SP-API, catalog sync supported, listing sync supported, inventory sync supported, order sync supported, financial data where authorised. PII access requires Amazon approval and is recorded as a restriction.
- Suppliers: CSV import supported, product catalog import supported, price and availability import supported. Live supplier APIs only where a supported official API exists. AliExpress feasibility and permitted access are reviewed in v0.6, not assumed in v0.1.

The registry is updated when an integration is built and verified. A capability is not marked supported until it has been tested against a real test account or a documented permitted sandbox.

### 14.5 CSV import

CSV import is the fallback where an API does not support an operation. Imports are validated row by row, with errors reported per row. A failed row does not block the whole file silently, and a successful import records the source file, the row count, the error count, and the user who imported it.

## 15. Observability strategy

- Structured logging: JSON logs with timestamp, level, service, organization id where relevant, correlation id, trace id, and message. No passwords, tokens, or full customer data in logs.
- Correlation ids: every API request and every agent run gets a correlation id. The id flows through jobs, tool calls, and marketplace calls where the provider accepts it.
- Metrics: request count, latency, error rate, sync success rate, agent run success rate, approval time, token use, queue depth, job duration, and usage against plan limits. Metrics are per organization where useful, and are never shown as business metrics on the seller dashboard unless they come from stored business data.
- Tracing: OpenTelemetry traces for API requests, agent runs, and sync jobs, with span names for each node and tool call.
- Error monitoring: errors are sent to an error monitoring service with the trace id and correlation id, without sensitive data.
- Health endpoints: `/health` for liveness and `/health/ready` for readiness, checking database and Redis. Health endpoints return no business data.
- Alerts: critical alerts for failed syncs, failed agent runs, dead letter queue growth, token refresh failures, and billing failures. Alerts go to the seller in app and by email, and to operators through the monitoring service.
- Audit trail: audit logs are append only. They record who did what, when, to which resource, and with what result. Audit logs are not editable through the API.

## 16. Monetization strategy

Plans are defined by configurable limits, not by hardcoded restrictions in code. Limits are stored in the database and can be changed without a code release.

Planned plans:

- Starter: one store, basic monitoring, limited agent executions.
- Growth: multiple stores, more monitoring, advanced analytics, more agent executions.
- Professional: higher store and order limits, advanced workflows, more automation permissions, priority processing.
- Enterprise: custom limits, advanced permissions, dedicated support, custom integrations.

Usage tracked per organization:

- Connected stores.
- Orders processed.
- Products monitored.
- Agent executions.
- AI tokens consumed.
- Workflow executions.
- Storage usage.

Enforcement: when a limit is reached, the platform stops the metered action, tells the seller which limit was reached, and offers an upgrade path. It does not silently degrade data or invent usage.

Pricing: no prices are set in v0.1, and none were set in v1.2 either: plan prices are deferred by design until Aqib supplies them, based on costs and pilot feedback, and will be recorded in the billing documentation. No price is invented in this document. See docs/decisions/0010-stripe-test-mode-billing.md.

AI cost control: budgets, quotas, and model routing through LiteLLM. Per organization token budgets, per run token limits, and alerts when usage approaches a budget. A run that would exceed its budget stops and records that reason.

## 17. Marketplace API capabilities and restrictions

This section is a design summary. Exact endpoints, fields, and limits must be verified against official documentation and a real test account in v0.5 and v0.6. Nothing in this section is a claim that an integration has been tested.

### eBay

- Developer APIs include Browse, Sell, and related APIs for search, inventory, listings, orders, and account data.
- OAuth is required. Tokens expire and must be refreshed.
- Active listing synchronisation is supported in design. Product information retrieval is supported in design.
- Order and inventory synchronisation are marked where supported, because availability depends on the API version and the account type. This is verified in v0.5.
- Exact seven day sold data: not claimed. The design does not rely on an exact seven day sold count field. Demand analysis uses verified sales data where available, recent demand signals, and review data, and marks missing data as unavailable with reduced confidence.
- Rate limits apply per application and per account. The adapter must respect them.

### Amazon

- Selling Partner API is the official API. It requires developer registration, app authorisation, and role based access.
- Catalog, listings, inventory, orders, reports, feeds, and finances are separate SP-API sections with separate permissions.
- PII access, including buyer names and addresses, requires Amazon approval and is restricted. The design does not assume PII access.
- Financial data is included only where authorised.
- Rate limits are strict and vary by operation. The adapter must use the documented limits and back off correctly.
- Amazon policies on automation, messaging, and data use must be followed. No action is taken that Amazon's policies forbid.

### Shopify

- Shopify Admin API, GraphQL and REST, is the official API for store data.
- OAuth is required. Scopes are requested per store, and only the scopes needed are requested.
- Product, inventory, order, and customer synchronisation are supported in design.
- Webhooks are supported for product, inventory, and order changes.
- Shopify app review and approval are required before a public app can be installed by other stores. That review is an Aqib only step in v1.3.1.

### Suppliers

- Supplier integrations start with permitted APIs, feeds, and CSV uploads.
- No supplier integration is assumed to exist until its official API or feed is checked.
- AliExpress integration feasibility and permitted access are reviewed in v0.6. No AliExpress integration is claimed in v0.1.
- Supplier data is normalised into the unified product and supplier models. Supplier names, prices, and availability are stored as received, with the source and timestamp.

## 18. Customer acquisition strategy

Honest starting point: 0 customers, 0 interviews, 0 pilot sellers, 0 revenue. No validation is claimed.

Strategy, in order:

1. Build the MVP to v1.0.5 with real, working integrations and deterministic profit. Do not recruit beta sellers before the product can sync a real store and show real profit.
2. Run seller interviews before v1.3. Interview target: sellers from the five personas, starting with solo eBay resellers and Shopify store owners who are easiest to reach. Record what they do today, what takes time, and what they would pay for. Do not lead them to a wanted answer. Record interviews that contradict the product idea as well as interviews that support it.
3. Recruit a small closed beta in v1.3: a small number of real sellers, with real stores, who agree to use the product weekly and give feedback. Beta sellers are not paid to say the product works. Their feedback, including failures, is recorded.
4. Content and outreach based on real work: write about profit calculation, inventory mistakes, supplier changes, and listing quality, using only real examples from the product and from the builder's own experience. No invented case studies, no invented customer quotes, no invented results.
5. Channels to test, in order: direct outreach to sellers in seller communities, content on the builder's own site, and a waitlist on the landing page in v1.3.1. Paid ads are not in the first plan, because the product has no validated message yet.
6. Kill and continue rules: if interviews show sellers do not have the problem, or will not pay, or will not connect a store, stop and record that. If beta sellers use the product weekly and ask to keep using it after the beta, continue to public launch.

## 19. Decisions and open questions

Decisions made in v0.1:

- Modular monolith first, no unnecessary microservices.
- PostgreSQL as system of record, Redis for queues and cache.
- LangGraph for orchestration, LiteLLM for model routing.
- Deterministic profit, never LLM invented profit.
- Permission levels Observe, Recommend, Draft, Approve, Execute, with approval required by default for publishing, sending, refunding, cancelling, and purchasing.
- Official APIs and CSV imports only. No scraping or login automation.

Decisions settled in v0.2:

- Celery over Dramatiq, see docs/decisions/0001-celery-vs-dramatiq.md.
- Money in integer minor units with a currency code, see docs/decisions/0002-money-minor-units.md.
- Plan prices are not set in Phase 1, and were not set in v1.2 either. Plans are configurable limits only, with no prices and no Stripe price ids until Aqib supplies them, see docs/decisions/0010-stripe-test-mode-billing.md.

Open questions to settle in later versions:

- v0.3 follow up: API key design for server to server access. Row level security is implemented in the v0.2 migration as defence in depth, with the application level organization filter as the primary control.
- v0.5 and v0.6: exact marketplace endpoints and fields, verified against test accounts.
- v0.5 and v0.6: exact marketplace endpoints and fields, verified against test accounts.
- v0.6: AliExpress feasibility and permitted access.
- v1.2 follow up: plan prices, Stripe product and price ids, and billing email templates. v1.2 built the billing engine without prices; setting them is Aqib only.
- v1.3: beta seller recruitment criteria and support process.
- v1.3.1: production host, domain, and legal review.

## 20. Risks

- Marketplace API changes, policy changes, or approval delays. Mitigation: adapter interface, capability registry, CSV fallback, and no reliance on a single provider.
- LLM cost and reliability. Mitigation: token budgets, model routing, structured outputs, deterministic profit, and no LLM in the profit path.
- Token and credential handling. Mitigation: encryption, refresh, revocation, audit logs, and no credentials in logs or responses.
- Tenant isolation failure. Mitigation: organization id on every query, permission checks in the API, and isolation tests in v0.3.
- Fake data or invented metrics. Mitigation: dashboard metrics from stored data only, unavailable data marked unavailable, and decision records with sources.
- No validation yet. Mitigation: interviews before beta, beta before launch, and kill rules recorded in section 18.

## 21. References

- `README.md`
- `DATABASE.md`
- `API.md`
- `SECURITY.md`
- `PROJECT_STATUS.md`
- `ROADMAP.md`
