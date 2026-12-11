# SellerPilot AI Project Status

Version: 1.5.0
Date: 2026-12-11
Repo: mrpythonist/sellerpilot-ai
Status: Phase 9 (v1.5) partial by design, 32 of 34 items, built and verified locally, build and verify only. Nothing has been pushed to GitHub in this phase yet. Remote head is still a9b97070 (Phase 8). Final production-readiness review complete, verdict NO-GO: all 14 GO conditions are open, all Aqib-only.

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

## What is done in v0.7

Product and Catalog Intelligence, 39 of 40 items. The one item not done is product synchronization status (see below):

- Unified product model: products with variants, images, change history, marketplace and supplier mappings, and inventory levels, exposed in the product detail endpoint and the `/products` and `/products/[id]` pages.
- Product identification: GTIN validated with check digit (GTIN-8/12/13/14), UPC and EAN fields, SKU normalized by trimming and uppercasing, SKU uniqueness per organization.
- Product variation handling: variants with SKU, GTIN, attributes, price, and status.
- Product deduplication: duplicate candidates by same GTIN, same SKU, or title similarity at 0.85 or above within the same brand or category, with merge that re-points listings, movements, reviews, and variants and records a history row.
- Marketplace product mapping: mappings created by sync, shown in product detail; supplier product mapping: manual mapping endpoint plus deterministic matching by GTIN (confidence 1.0), SKU (0.9), or normalized title (0.7), and text similarity at 0.6 or above, exposed by the supplier-matches endpoint.
- Product image management: image by URL and image upload (5 MB limit), with a deterministic 8x8 grayscale average hash from Pillow; similar images when the Hamming distance is 10 or less. No AI image understanding is claimed.
- Product search and filtering: search across name, description, SKU, and brand, filters for category, brand, status, GTIN, store, supplier, and watchlist, with sort and pagination.
- Product history: append-only per-field change rows with source `api`, `sync`, or `import`, shown in product detail. Sync upserts record history with source `sync`.
- Product research: runs over all products or a filtered set, one stored result per product with dimension scores, evidence, missing data, confidence, and a ranking row. Category trends are aggregates of the seller's own stored listings and orders, labelled as not a live marketplace feed.
- Research dimensions (all 11): demand, sales velocity, trend momentum, competition, exact supplier match, supplier availability, shipping, profitability, returns risk, compliance completeness (labelled completeness, not legal compliance), and data confidence. Weights sum to 1.00; the total is a weighted mean over available dimensions only; confidence is the share of total weight available. A dimension with no data is null and listed in missing data, never guessed.
- Seven day demand is reported only when orders exist in the last 7 days. With no orders in 30 days, demand, sales velocity, and trend momentum are unavailable. Reviews come from CSV import only.
- Not done: product synchronization status. There is no dedicated per-product sync status field. Sync activity is traceable through product history rows with source `sync` and through store sync runs, but the checklist item stays unticked.

## What is done in v0.8

Profit Intelligence, 20 of 20 items:

- Deterministic profit formula, version 1, settled in docs/decisions/0005-profit-formula.md. Only `app/intelligence/profit.py:calculate_profit` does the arithmetic. Gross profit is selling price minus product cost, marketplace fee, payment fee, shipping, fulfilment, and packaging. Net contribution subtracts tax, advertising, and return allowance. Margin and ROI are in basis points. Break-even price solves net contribution equals zero with percentage fees and tax rate in the denominator, rounded up, and is null when the denominator is zero or negative. Minimum selling price equals the break-even price.
- Fee rules per provider and fee type (percentage in basis points plus a flat amount in minor units), applied only when no explicit fee is given. An explicit fee amount always wins over a fee rule. No fee rate is seeded.
- Tax configuration per organization (rate in basis points). An explicit tax amount wins, then the configured rate, then zero with a recorded assumption.
- Currency conversion from stored rates only. No stored rate means the conversion is unavailable, never estimated.
- Profit history, scenario simulation with the same formulas, supplier comparison sorted by net contribution, and an append-only audit trail: every calculation stores inputs, assumptions, formula version, and `calculated_by` (`system`, `user`, or `agent`, never a language model).
- Verified against hand-computed examples: flat fees (selling 10000, cost 4000, fees 1000 and 300, shipping 500, fulfilment 200, packaging 100, advertising 500, return allowance 200 gives gross 3900, net 3200, margin 32%, ROI 80%, break-even 6800); percentage fees (selling 20000, cost 8000, marketplace 13% plus 30, payment 2.9% plus 30, shipping 1000, packaging 100, tax 1000 gives marketplace fee 2630, payment fee 610, gross 7660, net 6660, break-even 12081); and a loss case (selling 5000, cost 6000 gives net -1000, margin -20%, ROI -16.67%).
- Frontend `/profit` page: calculator with result, assumptions, and inputs, calculation history, fee rules, tax configuration, and currency conversion.

## What is done in v0.9

Inventory and Supplier Intelligence, 18 of 18 items:

- Inventory dashboard: levels with quantity on hand, reserved, and available, velocity, days of inventory, lead time, recommended quantity, and alerts, plus totals for products, units, stockouts, and overstocked products. Frontend `/inventory` page.
- Stock synchronization: sync upserts and CSV inventory imports update levels and write a `sync` movement when the quantity changes.
- Stock movement history: every quantity change is an inventory movement row with reason (`sync`, `sale`, `return`, `adjustment`, `purchase`, `correction`).
- Inventory velocity: units sold per day from order items in the last 30 days. No orders means velocity is unavailable and days of inventory is null.
- Days of inventory: available divided by velocity. Stockout is available 0 or days at or below lead time; overstock is days above 90.
- Reorder recommendations: only when velocity is known, `ceil(velocity * (lead time days + 7 safety days)) - available`, floored at 0. Lead time comes from the best in-stock mapped supplier's shipping estimate, or 7 days when none is mapped, recorded as an assumption.
- Inventory discrepancy alerts: available is not on-hand minus reserved, or a level not synced in 7 days. Alerts are recomputed idempotently (an open alert of the same type, product, and store is reused; it resolves when the condition clears), with a Celery task `recompute_inventory_alerts`.
- Supplier profiles, catalogs, price history, and availability monitoring: built in v0.6, with append-only price and availability history.
- Shipping estimate tracking: shipping estimate changes during CSV imports create supplier alerts.
- Supplier comparison: compare endpoint sorted by price (v0.6) and profit comparison by net contribution (v0.8).
- Supplier reliability scoring: over the last 90 days, availability rate 50%, price stability 30% (100 minus 5 per price increase), shipping stability 20% (100 minus 10 per shipping change alert). Fewer than 5 history records means no score, with reason `insufficient_data`.
- Supplier price change alerts: created during CSV imports by comparing with the previous stored value (price increase and decrease, stock out and restored, shipping change).
- Alternative supplier suggestions: the supplier-matches endpoint lists unmapped supplier products matched by GTIN, SKU, title, or text similarity, sorted by confidence, alongside mapped suppliers.
- Discontinued candidates: a supplier product not checked in 90 days whose latest availability is out of stock is flagged as a candidate on reliability refresh, labelled a candidate, not confirmed.

## What is done in v1.0

AI Agent Infrastructure, 17 of 17 items:

- LangGraph 0.6.7 integration: each workflow agent run is a seven-node state graph (load_context, analyze, decide, approval_gate, execute, verify, finalize) with an in-memory MemorySaver checkpointer shared by the process.
- Agent registry: `app/agents/registry.py` with all eight agents (five LangGraph workflow agents, three deterministic), restrictive default permissions matching ARCHITECTURE.md section 4, and the `agents` table seeded by migration 0004 with the same eight names.
- Agent configuration system: `agent_configs` table with enabled, permission level, schedule, model, token budget, timeout, retry limit, and settings; GET and PATCH `/api/v1/agents/{agent_name}/config` endpoints; defaults come from the registry when no config row exists.
- Agent execution engine: `app/agents/engine.py` runs LangGraph graphs for the five workflow agents and direct deterministic runs for the three deterministic agents.
- Shared state: `AgentState` TypedDict and `new_state`, JSON-serializable so the checkpointer can persist it.
- Business context retrieval: `app/agents/context.py` builds one shared context per organization from counts and stored facts only, with no buyer PII and no marketplace calls.
- Structured AI outputs: `DecisionOutput` Pydantic model; every handler result is validated before it is stored.
- Tool registry: `app/agents/tools.py` with 14 tools wrapping the Phase 3 intelligence modules (research, profit, inventory, supplier reliability and matches, listing quality and draft text, competitor compare and snapshots, support classify and order context and draft reply, order exception detection). Every call is timed and stored as an `agent_tool_calls` row.
- Model routing: `app/agents/model.py` routes through LiteLLM 1.100.4, or the deterministic stub provider when no API key is configured or the model is `stub`. The stub returns template JSON built only from its inputs and labels itself as the stub provider.
- Token tracking: the router accumulates tokens per run, tool calls record their tokens, and the run total is the sum. A run that would exceed its token budget stops with `token_budget_exceeded`.
- Agent timeouts: checked at the start of every graph node; a run that exceeds its timeout is recorded as `timed_out`.
- Retries: handler failures in the analyze node are retried up to the configured retry limit, then recorded with an error code. Celery tasks retry with backoff.
- Execution persistence: `agent_runs`, `agent_run_steps` (one row per graph node), `agent_tool_calls`, `decisions`, `approvals`, and `execution_history` tables, all created by migration 0004 with row level security on the tenant tables in PostgreSQL.
- Agent tracing: run steps, tool calls, and decisions are readable per run through the API and shown on the `/agents` page.
- Human approval interrupts: the approval gate uses a LangGraph interrupt. A run that needs approval pauses with status `waiting_approval` and resumes only when a human approves or rejects it in the Approval Centre. If no checkpoint exists on resume (for example after a process restart), the engine falls back to the stored decision and approval rows.
- Failure recovery: failed and timed out runs can be retried as a new run with the same inputs (`POST /api/v1/agents/runs/{run_id}/retry`); errors are recorded on the run with an error code and message.
- Agent test framework: `tests/test_phase4.py` with 20 tests using the stub provider; no test makes a live model call.

## What is done in v1.0.1

Product Research Agent, 12 of 12 items:

- Product discovery workflow: the agent evaluates stored products through the research tool and ranks them by total score.
- Trend analysis, demand analysis, competition analysis: the research dimensions trend momentum, demand, sales velocity, and competition, plus the category trends tool.
- Supplier matching: deterministic supplier matches by GTIN, SKU, title, or text similarity through the supplier matches tool.
- Profitability integration: the profitability dimension from the latest stored profit calculation for the product.
- Risk evaluation: returns risk and compliance completeness dimensions, plus the decision risk assessment.
- Explainable ranking: dimension scores, evidence, missing data, and confidence are stored per result; the total is a weighted mean over available dimensions only.
- Research history: every agent run stores a `research_runs` row with `product_research_results` rows; the `/research` page shows them.
- Research reports: the ranked product list is stored in the run output and in research results.
- Product watchlists: `watchlist_product_ids` in the run inputs adds products to `product_watchlists`.
- Scheduled research: Celery task `run_scheduled_research` runs the product research agent for an organization when its config has a schedule. Celery Beat wiring for the schedule is a deployment concern, not a code change here.

## What is done in v1.0.2

Competitor Intelligence Agent, 9 of 9 items:

- Competitor tracking configuration: create and list trackings with provider, provider listing id, product link, and enabled flag.
- Competitor product mapping: a tracking links to a product in the organization.
- Price monitoring: snapshots capture the stored listing price; price increases and decreases are detected.
- Listing comparison: the competitor compare tool lists stored listings for a product across stores with lowest, highest, and spread.
- Availability monitoring: quantity and status are captured in snapshots; availability and quantity changes are detected.
- Review monitoring where supported: snapshots store review count and average rating, but no provider returns review data through a permitted source, so the report records review data as unavailable.
- Competitor change detection: snapshot comparison reports price, title, description, availability, and quantity changes; a missing value is reported as unavailable, never guessed.
- Competitive alerts: `GET /api/v1/competitor-alerts` lists the latest detected changes across enabled trackings.
- Historical reports: `GET /api/v1/competitor-trackings/{tracking_id}/report` returns snapshots, changes, price history, and lowest and highest prices.

## What is done in v1.0.3

Listing Optimization Agent, 11 of 11 items:

- Listing quality analyzer: deterministic score from 0 to 100 with issues, plus a quality endpoint that stores the score.
- Title optimizer: deterministic title from stored brand and name, within the marketplace title limit (Shopify 140, eBay 80, Amazon 200), polished through the model router.
- Description generator: deterministic description from stored product fields.
- Keyword suggestions: keywords from stored name, brand, and category.
- Product attribute analysis: brand, category, GTIN, and SKU attributes from stored fields.
- Listing completeness score: completeness from stored identifier, category, description, and brand.
- Marketplace-specific optimization: title length limits per provider.
- Before-and-after comparison: draft responses include the original listing title, description, and price alongside the draft title and description.
- Draft management: create, list per listing, list all, get, approve, and reject drafts.
- Approval workflow: drafts are approved by a human before publishing; the agent run itself waits at the approval gate.
- Authorized publishing integration: `publish_listing_draft` on `BaseAdapter`, called only after approval and a permission check. No adapter implements it yet; it raises `NotSupportedError`, and the engine records the attempt as not supported with the draft marked `publish_failed`, instead of pretending it was published.

## What is done in v1.0.4

Customer Support Agent, 10 of 11 items. The one item not done is customer message synchronization (see below):

- Message classification: deterministic keyword rules (dispute, refund, complaint, return, shipping, question, other). Sensitive cases (refund, dispute) are always escalated.
- Customer context retrieval: customer, conversation, and order context from stored records.
- Order information retrieval: the support order context tool returns a stored order with items, status, total, tracking number, and carrier.
- Response generation: reply drafts from a template or the deterministic stub provider, using stored order context only.
- Response templates: create and list templates per organization and category, with `{order_number}` placeholders filled from stored data.
- Conversation history: conversations list messages in order, with direction, sender, body, and classification.
- Escalation workflow: sensitive cases are escalated automatically by the agent; a human can escalate any conversation.
- Human approval: sending a reply needs approval in the Approval Centre, or a human sending directly from the conversation.
- Authorized message sending: `send_message` on `BaseAdapter`, called only after approval and a permission check. No adapter implements it yet; it raises `NotSupportedError`, and no outbound message row is created, instead of pretending a message was sent.
- Customer support analytics: counts from stored messages only, by status, classification, and direction.
- Not done: customer message synchronization. No adapter supports listing or syncing customer messages from a marketplace, and no message sync type exists, so conversations are created from stored data only. The checklist item stays unticked.

## What is done in v1.0.5

Order Operations Agent, 12 of 12 items:

- Order monitoring: the agent checks stored orders, and `POST /api/v1/orders/scan` scans stored orders for exceptions.
- Payment issue detection: orders with a payment failure status are flagged as `payment_issue` (critical).
- Fulfillment monitoring: orders unfulfilled for 3 days or more are flagged as `fulfillment_delay`.
- Tracking validation: fulfilled orders with no tracking number stored are flagged as `tracking_issue`.
- Late shipment detection: orders unfulfilled for 7 days or more are flagged as `late_delivery_risk` (critical).
- Supplier stock issue detection: unfulfilled orders whose products have no available stock in any stored level are flagged as `supplier_stock_issue`.
- Cancellation request detection: orders with a cancellation requested status are flagged as `cancellation_request`.
- Order exception classification: seven exception types with severity, stored as `order_exceptions` rows. Scanning is idempotent: an open exception of the same type for the same order is reused, not duplicated.
- Resolution recommendations: deterministic recommendations per exception type.
- Approval workflow: resolutions need approval in the Approval Centre before they run.
- Authorized action execution: after approval, the engine marks exceptions in progress with the approved resolution recorded. Marketplace cancellation and refund actions are not executed by any adapter, because no adapter supports them.
- Resolution verification: the verify node re-reads the exception rows after execution and records whether the state change held.

## What is done in v1.1

Automation and Decision Engine, 16 of 16 items:

- Shared decision engine: `apps/api/app/automation/decisions.py` creates a persistent decision with trigger, evidence, data sources, analysis, recommendation, confidence with its reason, estimated financial impact, risk, required permission, execution status, and verification result, plus an approval when a state change is needed. Financial impact is calculated by the caller with the deterministic profit module; the engine only stores it.
- Business rule engine: `apps/api/app/automation/rules.py` evaluates JSON conditions (`field`, `op`, `value`, with `all`, `any`, and `not`). A missing field never matches. A rule only starts a workflow; it never executes a state change.
- Trigger-based workflows: events are stored first in `automation_events` and deduped on a hash of organization, event type, source, and payload, so the same imported event never starts the same workflow twice. Matching enabled rules start their workflows.
- Scheduled workflows: Celery tasks `run_automation_workflow`, `run_inventory_threshold_check`, `run_scheduled_listing_analysis`, and `process_automation_event_task`. Beat wiring for the schedules is a deployment concern, as in Phase 4.
- Event-driven workflows: `POST /api/v1/automation/events` records and processes an event; `POST /api/v1/automation/events/{id}/process` reprocesses a stored event. An event that matches no rule is marked processed with that noted, not an error.
- Agent collaboration: workflow steps delegate to agents through the Phase 4 engine with trigger `agent_handoff`, and every step in a run shares one correlation id.
- Cross-agent task delegation: the supplier price increase workflow delegates to Supplier Intelligence, Profit Intelligence, and Competitor Intelligence in sequence, then the decision engine evaluates the alternatives.
- Decision confidence: the share of expected evidence that is present; missing evidence lowers confidence and is named in the reason.
- Financial impact estimation: from the deterministic profit module only, for example the 30-day impact of a supplier price change from velocity times the net change per unit. When velocity is unavailable the impact is recorded as not calculable.
- Risk evaluation: deterministic risk text from the missing data and adapter limits, for example a raised price above every tracked competitor price.
- Policy enforcement: the permission check runs again at execution time with approval granted, so a spending limit or an emergency stop still blocks an approved action. Tests prove both.
- Human approval center: the Approval Centre page now routes workflow approvals (no agent run) to the automation approval endpoints, and agent-run approvals to the existing endpoints. Workflow approvals are decided through `POST /api/v1/automation/approvals/{id}/approve|reject`, which executes the workflow's approved action.
- Execution history: every execution, denial, and not supported outcome is written to `execution_history` with its decision and approval.
- Execution verification: `GET /api/v1/automation/workflows/{id}/verify` re-reads the decision and its execution history. A decision that needs no action gets a verified execution history row with result `none_required`, so verification can tell it apart from never executed.
- Emergency stop: the existing emergency stop blocks workflow execution through the permission check, and the `/automations` page shows its state.
- Automation configuration: `GET` and `PATCH /api/v1/automation/config` with a master enabled switch and an auto-execute limit that defaults to zero minor units, meaning nothing executes without a human approval. Raising the limit never bypasses the permission engine or the emergency stop.
- Reference workflow, verified end to end with seeded stored data: supplier price 4000 to 5000, selling price 10000, 2 units a day for 30 days, competitor price 9500. The workflow completes with a keep-supplier decision: old net 6000, new net 5000, 30-day impact -60000 minor units, confidence 1.0, verified. Two more paths are verified: cost 11000 with an alternative supplier at 3800 recommends a switch, and approving it updates the stored supplier mapping, verified by re-reading; cost 11000 with an alternative supplier at 4500 recommends raising the price to 10600, and approving it is recorded as not supported with the listing unchanged.

## What is done in v1.1.1

Autonomous Inventory Operations, 8 of 8 items:

- Stock threshold triggers: the workflow checks stored levels with the Phase 3 evaluation, and the Celery task starts one reorder workflow per low level.
- Reorder forecasting: the Phase 3 formula, target stock for lead time plus 7 safety days minus available.
- Supplier comparison: mapped suppliers compared by latest stored price, then reliability. A supplier with no stored price is not listed, never guessed.
- Purchase recommendation: level analysis, forecast, supplier comparison, and expected margin from the deterministic profit module, stored on the workflow decision.
- Purchase request generation: `POST /api/v1/automation/purchase-orders` creates a draft from a recommendation, with unit cost from the stored supplier price.
- Spending limit enforcement: re-checked at execution time. A test sets a 1000 minor unit limit on a 104000 minor unit order and proves the approval does not execute it.
- Approval-based ordering: the agent recommends and prepares, the seller approves, only then is the order marked ordered. An ordered purchase order is a record inside SellerPilot; no adapter contacts a supplier, so the seller sends the order outside the system.
- Purchase status monitoring: draft, pending approval, approved, ordered, received, cancelled, with receiving that records an inventory movement with reason `purchase` and updates the stored level. A test orders 26 units and receives them, taking available stock from 2 to 28.

## What is done in v1.1.2

Autonomous Listing Operations, 7 of 7 items:

- Scheduled listing analysis: the workflow scores listings with the Phase 4 deterministic scorer and stores each score.
- Listing quality monitoring: scores below the threshold of 70 get a change draft built from stored product fields.
- Competitor price comparison: fresh snapshots are captured from stored listings for each enabled tracking and compared with our stored listing price for the same product. A tracking with no stored listing is reported as unavailable.
- Listing change recommendations: drafts with suggested title, description, keywords, and attributes, waiting for approval.
- Approval-based listing updates: an approved publish is attempted through the store adapter. No adapter supports publishing yet, so the attempt is recorded as not supported, the draft is marked `publish_failed`, and the listing is left unchanged. A test proves all three.
- Change verification: the listing is re-scored from stored data after the attempt, and the decision is marked unverified when the publish was not supported, matching the Phase 4 listing agent.
- Rollback or recovery workflows where supported: no provider supports a rollback endpoint, so rollback is a new draft restoring the listing's current title and description, which must be approved and published like any other change. `POST /api/v1/automation/listings/drafts/{id}/rollback` creates it, and the limitation is stated in the response, the docs, and the decision record.

## What is done in v1.2

Subscription and Billing, 18 of 18 items:

- Subscription architecture: one subscription row per organization (`subscriptions` table, migration 0006), with plan, status, Stripe customer and subscription ids, provider mode, current period, cancel at period end, and a scheduled downgrade (`pending_plan_id`, `pending_plan_effective_at`). An organization with no subscription row is treated as the starter plan. Upgrades apply at once; downgrades are scheduled for the end of the current period and applied by the Celery task `apply_pending_downgrades`. A read never persists the downgrade: the effective plan is computed, and the task persists it.
- Stripe integration: stripe-python 17.1.0, test mode only. The client factory refuses a live secret key outright and refuses any non-test mode. With no key configured, a clearly marked stub provider records the same references locally (`stub_cus_...`, `stub_sub_...`, `stub_in_...`, `stub_pi_...`) and simulates the documented Stripe test card behaviour (`pm_card_chargeDeclined` fails with `card_declined`, other `pm_card_*` test methods succeed). No live Stripe call has been made: no test key exists, so live test-mode verification is BLOCKED until Aqib supplies one.
- Starter, Growth, Professional, and Enterprise plans: the four plans seeded by migration 0001, defined by configurable limits only. No prices and no Stripe price ids exist, so a subscription records the plan and the limits only, and an invoice totals zero minor units. The real SDK subscription path raises when no Stripe price id is configured for a plan, instead of inventing a price.
- Subscription upgrades, downgrades, cancellation, and reactivation: `POST /api/v1/billing/subscriptions`, `/change-plan`, `/cancel`, `/reactivate`, all audit logged, each change notified to the organization.
- Payment failure handling: a declined test payment method returns 402, records a failed payment attempt with failure code and message, leaves the subscription `incomplete`, and sends a critical payment_failed notification. The Stripe webhook `invoice.payment_failed` moves the subscription to `past_due`, stores a failed attempt, and notifies. `customer.subscription.deleted` and `customer.subscription.updated` are also handled; unknown event types are ignored, not treated as errors.
- Usage metering: `usage_records` rows per organization, metric, and month (stores, products_monitored, agent_executions, ai_tokens, workflow_executions, orders_processed), written at the point the usage happens. The usage dashboard and enforcement read live counts from the stored business tables as the source of truth. AI token counts come from the stub provider and are labelled as stub counts. Storage is reported unavailable: no per-organization storage accounting exists yet.
- Agent execution limits, store limits, and product monitoring limits: enforced for real. Creating a store, creating a product, starting an agent run, and starting a workflow return 403 with "Plan limit reached" when the stored usage has reached the stored plan limit. The duplicate store check runs before the limit check, so a duplicate still returns 409. Order sync never drops synced data; an orders overage only creates a usage-limit notification.
- Usage dashboard: `GET /api/v1/billing/usage` returns current month usage against the effective plan limits, with per-metric used, limit, unlimited, over, and available flags, plus the token source note.
- Billing history: `GET /api/v1/billing/invoices` and `GET /api/v1/billing/payment-attempts`, plus `GET /api/v1/billing/invoices/{id}`.
- Invoices: `POST /api/v1/billing/invoices/generate` builds an invoice for the current period from metered usage, with lines showing the plan and the usage per metric. Amount due is zero until a price is set, and the invoice is recorded paid for zero due. `POST /api/v1/billing/invoices/{id}/pay` attempts payment through the provider; a failed attempt returns 402 and moves the subscription to past_due.
- Subscription enforcement: see the limits above. Every billing action is persistent, auditable, and tenant-isolated: subscription rows, invoices, payment attempts, usage records, and audit log rows, with row level security on the seven tenant tables in PostgreSQL.
- Frontend `/billing` page: plans with limits and (unset) prices, current subscription with subscribe, change plan, cancel at period end, cancel now, and reactivate, usage table, invoices with generation, and payment attempts. Real stored data only.

## What is done in v1.2.1

Notification and Reporting System, 10 of 10 items:

- In-app notifications: `notifications` table with type, severity, title, body, related record, and read state, plus `GET /api/v1/notifications` with unread count, mark read, and mark all read. Frontend `/notifications` page.
- Email notifications: sent through the existing `send_mail` path, which in development writes to the dev outbox file. No real mailer exists and no real email is sent in development; production with the dev provider raises MailError, which is recorded as a failed delivery, not a delivered one.
- Critical alerts: severity `critical` notifications (payment failures, usage limit breaches) go to email and in-app, with their own preference switch that defaults on.
- Daily summaries and weekly reports: Celery tasks `send_daily_summary` and `send_weekly_report` build the report from stored data and notify only the members whose preferences enable that report. Beat wiring for the schedules is deployment, as in Phases 4 and 5.
- Profit reports, inventory reports, agent activity reports, and automation reports: Celery task `generate_periodic_report` plus `POST /api/v1/reports/generate` for all six types. Every report is computed from stored data only; a section with no data is marked unavailable with a reason, never filled with invented figures. Profit reports reuse the stored deterministic profit calculations; automation reports reuse the stored Phase 5 decision financial impact values.
- Report scheduling and exports: report scheduling is covered by the Celery report tasks above; CSV export is `GET /api/v1/reports/{id}/export.csv`, generated on demand from the same stored rows the report summarised.
- Notification preferences: per-user, per-organization rows (`notification_preferences`) with email, in-app, daily summary, weekly report, critical alerts, and per-type email silencing, through `GET` and `PATCH /api/v1/notifications/preferences`.
- Delivery tracking and notification history: `notification_deliveries` records one row per notification per channel, marked delivered only when the channel actually accepted the message (in-app row written, or email written to the dev outbox or accepted by SMTP). The notification list shows the delivery status for every notification.
- Frontend `/reports` page: generate by type and days, list with summaries, CSV export download.

## What is done in v1.2.2

Analytics Dashboard, 10 of 10 items:

- One endpoint, `GET /api/v1/analytics/overview?days=30`, returning ten sections, each with `available`, `reason`, and `data`. A section with no data is unavailable with a reason, never invented.
- Store performance overview: per store orders, revenue in minor units, listings, status, last synced time, from stored stores, orders, and listings.
- Product performance: top products by revenue from stored order items, with units sold and the latest stored net contribution per product.
- Profit analytics: totals from stored profit calculations in the period (count, gross profit, net contribution).
- Inventory analytics: levels, units on hand and available, stockouts, open alerts, open reorder recommendations.
- Supplier analytics: per supplier reliability score, price changes in the period, latest availability.
- Competitor analytics: per tracking snapshots, detected price changes from consecutive snapshots, lowest and highest stored prices.
- Order exception analytics: counts by exception type and status.
- Customer support analytics: conversations by status, messages by classification, escalated count.
- Agent productivity: runs by agent and status, tokens used (stub source labelled), decisions, pending approvals.
- Financial impact reporting: sum of stored decision `estimated_financial_impact_minor` where calculable, broken down by trigger, with the count of decisions whose impact was not calculable. No invented totals.
- Frontend `/analytics` page: period selector, total financial impact, and all ten sections with their unavailable reasons.

## What is done in v1.3

Closed Beta, 1 of 13 items, partial by design. The other 12 items need real sellers, real stores, and real usage, so they stay unticked with a dated note in the checklist.

- Support documentation: `docs/support/` with six guides (getting started, connecting a store, agent permissions, approvals, billing, getting help) and an in-app `/help` page with the same content, all written against what the code actually does.
- Not done: recruit initial beta sellers, onboard real stores, connect real marketplace accounts, verify real synchronization, validate agent decisions, validate approval workflows, monitor AI execution costs, measure task success rates, collect customer feedback, identify operational failures, fix critical issues, validate subscription willingness. No real seller, real store, or live marketplace account exists. The beta-readiness report measures stub runs only and does not validate the product for real sellers.

## What is done in v1.3.1

Public Launch, 11 of 18 items, partial by design. The other 7 items need a production host, a domain, live billing, and a lawyer, so they stay unticked with a dated note in the checklist.

- Landing page: the home page at `/` describes the product honestly: eight agents, the OBSERVE to REPORT cycle, deterministic profit, human approval, and the status "in development, preparing for a closed beta". No customers, no revenue, and no fake metrics are claimed.
- Pricing page: `/pricing` from a public plans endpoint that returns the four plans by their configurable limits only, with prices null and marked not set.
- Demo environment: `/demo` with static sample data (two sample stores, four sample agents, three sample decisions) behind a visible banner that says every figure is invented sample data, with an exit link back to `/`. Demo data never enters an organization's tables.
- Onboarding workflow: five steps (account, organization, store, plan, first_agent_run) with a backend progress record and the `/onboarding` page. A step completes only when the stored record behind it exists; the store step records that real marketplace connection is unavailable and the store is a stub or test connection.
- Customer support workflow: support requests with categories, priorities, statuses, and replies, stored in the database, with the `/support` page. Refund, dispute, and legal categories are escalated at once with high priority and are never auto-answered. There is no support team yet, and the page says requests wait for an owner or admin of the organization.
- Monitoring: a metrics endpoint from stored rows only, structured health checks, and an error tracking hook whose provider is configurable and empty by default, so errors are recorded in the structured log only. No live monitoring provider is connected.
- Error alerting: alert rules evaluated against stored data (failed agent runs, failed syncs, pending approvals, error log events, token usage), notified through the Phase 6 notification engine, plus a Celery `check_alert_rules` task. No live alerting provider is connected.
- Terms of service, privacy policy, and data processing disclosures: DRAFT documents in `docs/legal/` and on `/terms`, `/privacy`, `/data-processing`, each headed DRAFT and requiring lawyer review before use.
- Product documentation: `docs/product/` covering the 18 dashboard modules, the eight agents, the OBSERVE to REPORT cycle, and the permission model.
- Beta-readiness report: an endpoint that computes agent run outcomes, decision confidence, approval outcomes, stub token totals, and operational failures from stored data, with rates null when no data exists and a verdict of `not_ready_for_beta` while the open gaps remain. It is a measurement tool, not a launch approval.
- Production deployment runbook: `docs/deployment/` with the deployment steps, backup and restore procedures, and a production-readiness checklist listing every open item.
- Not done: production deployment, domain configuration, SSL configuration, production database, backups (live), billing verification (live), launch announcement. No host, domain, database, backup, live Stripe key, or announcement exists.

## What is done in v1.4

Advanced Agent Workforce, 13 of 13 items:

- Advanced product demand forecasting: transparent statistics only, no machine learning. Moving average (mean of the last 7 daily unit totals times the horizon), linear trend (least squares fit on the daily totals), and seasonal naive (same-weekday mean) forecasts from stored daily order history. Every forecast is stored with its method, inputs, 95 percent interval from the residual standard deviation, and confidence from the coefficient of variation. Fewer than 14 days with orders in the last 30 days means the forecast is stored unavailable with the reason stated, never with an invented number.
- Advanced trend detection: rising, falling, or stable from the least squares slope and the change between the first and second half of the window; a move counts when the slope is at least 0.05 units per day and the window change is at least 10 percent in the same direction. Needs at least 14 daily points.
- Product opportunity alerts: a scan raises demand spike alerts (rising trend, change at least 50 percent), demand drop alerts (falling, change at most minus 50 percent), and opportunity alerts (rising trend with research total at least 60, or rising with an available forecast and no research run). A re-scan reuses the open alert instead of raising a duplicate.
- Supplier risk prediction: a deterministic rule score from the Phase 3 reliability score (below 60 adds 40, below 75 adds 20), price increases (5 each, capped at 15), stock-outs (10 each, capped at 20), shipping changes (5 each, capped at 10), and the discontinued candidate flag (25). High at 60 or above, medium at 30 or above, otherwise low. Unavailable when the reliability score is missing, which means insufficient stored history.
- Advanced inventory forecasting: reuses the Phase 3 velocity and the stored available stock, giving days until stockout, the stockout date, and the reorder-by date. Unavailable without velocity or a stored level.
- Customer sentiment analysis: a deterministic lexicon score from stored customer reviews and inbound messages only, documented as such in the code and the API. Score is (positive minus negative) divided by (positive plus negative), labelled positive at 0.2 or above, negative at minus 0.2 or below, neutral otherwise. Unavailable when no stored text contains a lexicon word.
- Return pattern detection: return rate from stored inventory movements with reason `return` versus sold units in 90 days; flagged at a rate of 0.10 or above with at least 3 units returned, with an alert raised.
- Advanced competitor intelligence: the latest two stored snapshots per competitor, with price change, position against the seller's own stored listing (competitor below, above, or equal), and change velocity over the window and the last 30 days.
- Cross-marketplace analytics: per-store orders, revenue, and listings, and per-product units, revenue, and price spread, all from stored orders, order items, and listings.
- Multi-agent planning: a planning layer over the Phase 5 workflows, not a new orchestration engine. Steps name a workflow with dependencies; validation is a topological sort that rejects empty steps, duplicate names, unknown workflows, self-dependencies, unknown dependencies, and cycles. Steps run in dependency order through `run_workflow` with one shared correlation id; a step waiting for approval pauses the plan with status waiting_approval, and a failed step stops it failed.
- Agent performance evaluation: per-agent runs, completed, failed, success rate, average duration from started and finished timestamps, stub token totals, and approval outcomes, all from stored agent runs.
- Workflow optimization: per-workflow failure rate, waiting-approval share, and average duration from stored workflow runs. Suggestions are generated idempotently and stored; generating one never changes a rule, a workflow, or a permission.
- Advanced reporting: one endpoint combining agent performance, workflow optimization, sentiment, cross-marketplace, trends, decisions, and automation, all from stored data only, labelled `stored_data_only`.

## What is done in v1.4.1

Dropshipping Intelligence, 10 of 10 items:

- Product-to-supplier matching: reuses the Phase 4 supplier matching tool (GTIN 1.0, SKU 0.9, title 0.7, text similarity at 0.6 or above), enriched with the Phase 3 reliability score.
- Supplier stock monitoring: latest stored availability per mapped supplier product, with the in-stock count and stock-out count over 90 days.
- Supplier price monitoring: latest stored price versus the previous price with the percentage change, plus the price history and change count.
- Shipping time monitoring: latest stored shipping estimate per supplier product and the count of shipping changes in 90 days.
- Order fulfillment monitoring: fulfillment rate, average fulfillment days, and at-risk orders unfulfilled for 3 days or more, from stored orders.
- Supplier reliability scoring: reuses the Phase 3 reliability computation; the score is shown in supplier monitoring and in risk prediction.
- Alternative supplier discovery: matched but unmapped supplier products per product, with price and reliability.
- Profit impact analysis: per-supplier net contribution from the deterministic Phase 3 profit module (supplier price as product cost, selling price from the stored listing when not given), best supplier first.
- Supplier failure alerts: raised when the reliability score is below 50, the latest stored availability is out of stock, or the latest price rise is above 20 percent; a re-check reuses the open alert.
- Approval-based supplier switching: a request creates a persistent Decision and Approval with action type `supplier_switch`, following the Phase 5 switch path. Approving re-checks the permission engine with the supplier intelligence agent and approval granted; the supplier intelligence agent's default permission is Recommend, so a switch needs the seller to grant Execute first. Only then is the stored mapping replaced with a manual mapping at confidence 1.0 and the request marked executed, with an audit log entry. Rejecting leaves the mapping untouched. No adapter contacts a supplier.

## Decisions settled in Phase 8

- Forecasting is transparent statistics only, never machine learning, and no "AI predicts" claim is made. See docs/decisions/0012-advanced-intelligence-transparent-statistics.md.
- Sentiment is a deterministic lexicon score from stored reviews and messages, documented as such. It is not NLP understanding and no live model is involved.
- Multi-agent planning is a layer over the Phase 5 workflows, not a new orchestration engine.
- Optimization suggestions are recommendations only; generating them never changes a rule, a workflow, or a permission.
- Dropshipping monitoring uses stored supplier history and CSV data only. There is no live supplier API, and the Phase 2 AliExpress decision (0004) stands: no AliExpress adapter exists.
- Supplier switching is approval based and follows the Phase 5 switch path: a persistent Decision and Approval, permission re-checked at execution time, mapping changed only after approval.

## Decisions settled in Phase 7

- Phase 7 is partial by design: only the items buildable in code and docs are built and ticked; every item needing the real world stays unticked with a dated note. See docs/decisions/0011-beta-launch-partial.md.
- The notification type check constraint was widened in migration 0007 to allow `alert_rule`, because alert rules notify through the notification engine and the v1.2.1 constraint did not allow that type. The widening follows the migration 0003 batch pattern.

## Decisions settled in Phase 6

- Stripe test-mode billing: test mode only with live keys refused, stub provider when no key is configured, no prices and no Stripe price ids until Aqib supplies them, invoices of zero until a price exists, upgrades at once with downgrades scheduled, real enforcement with 403 at the limit, order sync never drops data. See docs/decisions/0010-stripe-test-mode-billing.md.

## Decisions settled in Phase 5

- Automation and decision engine: workflows delegate through the Phase 4 engine with a shared correlation id; the shared decision engine stores financial impact calculated by the caller with the deterministic profit module and never invents it; rules only start workflows; events are deduped; a supplier switch changes our own stored mappings; a decision that needs no action still gets a verified execution history row; workflow approvals are separate from agent-run approvals; the auto-execute limit defaults to zero. See docs/decisions/0009-automation-decision-engine.md.

## Decisions settled in Phase 4

- Agent orchestration with LangGraph and LiteLLM: seven-node state graph per workflow agent, in-memory checkpointer with a database resume fallback, stub provider when no key is configured, deterministic agents running Phase 3 modules directly, `agent_id` storing the registered agent name, permission check order (emergency stop, permission level, spending limit, approval), and adapter publish/send methods raising NotSupportedError until a live test account verifies them. See docs/decisions/0008-agent-orchestration.md.
- The eight-agent count is honest: five LangGraph workflow agents (product research, competitor intelligence, listing optimization, customer support, order operations) plus the three deterministic intelligence agents from Phase 3 (inventory, profit, supplier), all registered in the same registry and visible through the same configuration, runs, and execution history.

## Decisions settled in Phase 3

- Profit formula v1: deterministic, integer minor units, basis points, break-even with tax and percentage fees in the denominator, no seeded fee rate, stored rates only for currency conversion. See docs/decisions/0005-profit-formula.md.
- Research and ranking: stored data only, missing inputs give null dimension scores listed in missing data, text similarity by token Jaccard (duplicate at 0.85, supplier match at 0.6), image similarity by 8x8 average hash (similar at Hamming distance 10 or less), GTIN check digit validation, ranking weights summing to 1.00 with renormalization over available dimensions. See docs/decisions/0006-research-ranking.md.
- Inventory and supplier intelligence: velocity from the last 30 days of orders, days of inventory from available divided by velocity, stockout and overstock thresholds, reorder formula with 7 safety days, idempotent alerts, reliability over 90 days with a 5 record minimum, change alerts on CSV import. See docs/decisions/0007-inventory-supplier-intelligence.md.

## Decisions settled in Phase 2

- Integration transport and stub verification: adapters use a transport object (httpx in production, fake transport in tests), and a capability is marked `supported` only when verified by a local test needing no external account or by a live test account. See `docs/decisions/0003-integration-transport-and-stub-verification.md`.
- AliExpress feasibility: no adapter is built in v0.6; the registry records it `not_supported`. See `docs/decisions/0004-aliexpress-feasibility.md`.
- The production HTTP transport ignores environment proxy variables (`trust_env=False`), because a malformed proxy variable on the build VM crashed adapter construction before any request was made. A deployment that needs a proxy must configure it explicitly.

## Decisions settled in Phase 1

- Celery over Dramatiq, see docs/decisions/0001-celery-vs-dramatiq.md.
- Money in integer minor units with a currency code, see docs/decisions/0002-money-minor-units.md.
- Plan prices are not set in Phase 1. Plans are configurable limits only, seeded in the migration as starter, growth, professional, and enterprise, with no prices and no Stripe price ids until v1.2.
- Row level security is enabled in the migration on organizations, organization_memberships, stores, and audit_logs in PostgreSQL, as defence in depth. The application level organization filter is the primary control. The app sets the session variable to system for system operations and to the organization id for organization scoped requests.

## Verification actually run in Phase 8

- Backend test suite: 31 new tests in `tests/test_phase8.py`, all passing against SQLite. They cover the three forecast methods with exact values (flat 2 units per day: moving average 14.0 units over 7 days with bounds 14.0 and 14.0 and confidence 1.0; linear trend slope 0.0, intercept 2.0, forecast 14.0; seasonal naive weekday mean 2.0, forecast 14.0), the unavailable forecast below 14 days of history, inventory forecasting (velocity 2 per day, 10 available, 5.0 days until stockout), trend detection (rising with 200.0 percent change, flat stable at 0.0 percent), sentiment (5 positive words against 4 negative words, score 0.11, label neutral; no reviews means unavailable), return patterns (20 sold, 5 returned, rate 0.25, flagged), supplier risk (score 75, level high), competitor position (10000 to 9500, change minus 5.0 percent, competitor below), cross-marketplace (5 orders, revenue 100000, 10 units), agent performance (2 completed and 1 failed runs, success rate 0.6667, 900 stub tokens, average duration 10.0 seconds), workflow optimization (3 of 4 failed inventory reorder runs, failure rate 0.75, suggestions in workflow and rule areas), plan validation (cycle and unknown workflow rejected), plan execution (price rise step completes, reorder step pauses waiting for approval), dropshipping matching (GTIN match, 2 matches at confidence 1.0), monitoring (price 4000 versus previous 3800, plus 5.3 percent, in stock, shipping 7 days), fulfillment (2 orders, 1 fulfilled, rate 0.5, average 2.0 days, 1 at risk), alternatives (1 unmapped, supplier B, 4200), profit impact (supplier A cost 4000, net 6000; supplier B cost 4200, net 5800; A first), failure alert idempotency, switch approval replacing the mapping with supplier B, switch rejection leaving the mapping unchanged, and a second pending request rejected with 400.
- Full clean run after the ruff format pass: backend pytest 212 passed, 0 failed, in 571.48s against SQLite (test file database per session), including the 31 Phase 8 tests. The migration test covers the same upgrade and downgrade path.
- Alembic migration 0008: upgrade to head and downgrade to 0007 and back, run against a live PostgreSQL 16 database (`sellerpilot_test` on localhost). After upgrade: 90 tables, revision 0008, and row level security enabled with the `tenant_isolation` policy on all 5 Phase 8 tenant tables. Downgrade to 0007 left 85 tables with the Phase 8 tables gone, then upgrade back to head returned to 0008 with 90 tables. The SQLite migration test in the suite covers the same upgrade and downgrade path and the 5 new table names. Note: the Alembic CLI in this environment defaults to the psycopg2 driver, which is not installed; the round trip was run with `postgresql+psycopg://` URLs against the same database, authenticating as a local superuser role over the Unix socket.
- Frontend typecheck passed with no errors, ESLint passed with no warnings or errors, and the production build passed with 31 routes, including the new `/forecasting` (1.75 kB) and `/dropshipping` (1.58 kB) pages.
- Ruff: check and format both pass on the backend (app and tests), including the new advanced package, routers, migration, and Phase 8 tests.
- Five real bugs were found by the new tests and fixed during verification: the forecast endpoints returned a stored row without the `available` field the tests and the frontend expect; naive versus aware datetime comparisons crashed the competitor and fulfillment endpoints on SQLite; the test helpers returned the wrong body shape for error responses; a supplier failure test seeded the latest availability as in stock so no failure fired; and the switch approval test did not grant the supplier intelligence agent Execute permission first, so the permission check correctly denied the switch. One real frontend bug was found by typecheck: the forecasting page passed the paginated product list object to `setProducts` instead of its `data` array.
- PostgreSQL 16 and Redis 7 were confirmed running (PostgreSQL accepting connections, Redis PING returned PONG) before the live migration round trip. They had been reinstalled via apt earlier in this phase after a VM replacement removed them.
- Docker is not installed on the VM, so no Docker build or Compose run was attempted.

## Verification actually run in Phase 7

- Backend test suite: 17 new tests in `tests/test_phase7.py`, all passing against SQLite. They cover the public plans endpoint (four plans, prices null, price status not set), onboarding progress from stored records (account and organization done, store pending, then done after a store is added with the unavailable note, plan done after choosing growth), onboarding rejection of an unknown step and an unknown plan, the first agent run step needing a stored run, the support request flow (create, reply as staff, resolve, list), sensitive category escalation (refund goes to escalated with high priority), rejection of an unknown category and status, support request tenant isolation (404 across organizations), alert rule creation and check with a notification recorded, a rule below threshold not notifying, rejection of an unknown metric, the `check_alert_rules` Celery task through `.apply()`, the metrics endpoint from stored data (3 runs, 2 completed, 1 failed, 900 stub tokens, 2 decisions, 1 pending approval), the beta-readiness report on an empty organization (all rates null, verdict not ready for beta, open gaps listed) and on seeded stub runs (3 runs, success rate 0.6667, average decision confidence 0.65, approval rate 1.0, 900 stub tokens, 1 failed run), beta-readiness tenant isolation, and the error tracking hook reporting provider none.
- Full clean run after the ruff format pass: backend pytest 181 passed, 0 failed, in 484.74s against SQLite (test file database per session), including the 17 Phase 7 tests. The migration test covers the same upgrade and downgrade path.
- Alembic migration 0007: upgrade to head and downgrade to 0006 and back, run against a live PostgreSQL 16 database (`sellerpilot_test` on localhost). After upgrade: 85 tables, revision 0007, 4 plans, 8 agents, 31 capability rows, and row level security enabled with the `tenant_isolation` policy on all 5 Phase 7 tenant tables. Downgrade to 0006 left 80 tables with the Phase 7 tables gone, then upgrade back to head returned to 0007 with 85 tables. The SQLite migration test in the suite covers the same upgrade and downgrade path and the 5 new table names. Note: the Alembic CLI in this environment defaults to the psycopg2 driver, which is not installed; the round trip was run with `postgresql+psycopg://` URLs against the same database.
- Frontend typecheck passed with no errors, ESLint passed with no warnings or errors, and the production build passed with 31 static pages, including the new `/pricing`, `/demo`, `/onboarding`, `/support`, `/help`, `/terms`, `/privacy`, and `/data-processing` pages.
- Ruff: check and format both pass on the backend (app and tests), including the new launch package, router, migration, and Phase 7 tests.
- Three real bugs were found by the new tests and fixed during verification: the onboarding code read `user.email_verified`, but the User model stores `email_verified_at`; the onboarding plan step was wiped because rebuilding `steps_json` dropped the stored plan choice (now preserved per step); and the notification type check constraint did not allow `alert_rule`, so alert notifications failed with a constraint error (the constraint is widened by migration 0007, following the migration 0003 batch pattern).
- PostgreSQL 16 and Redis 7 were reinstalled via apt during this phase after a VM replacement removed them, and both were confirmed running (PostgreSQL accepting connections, Redis PING returned PONG) before the live migration round trip.
- Docker is not installed on the VM, so no Docker build or Compose run was attempted.

## Verification actually run in Phase 6

- Backend test suite: 29 new tests in `tests/test_phase6.py`, all passing against SQLite. They cover the plans list (no prices), the starter default for an organization with no subscription, subscribe with `pm_card_visa` (stub ids, notification recorded), declined card returning 402 with an incomplete subscription, a failed payment attempt, and a critical notification, upgrade at once, downgrade scheduled for period end, cancel at period end and reactivate, cancel immediately, the usage dashboard with real counts (stores 1 of 1 over, products 1 of 100, storage unavailable), store limit 403, product limit 403, agent execution limit 403 (limit set to 0), workflow execution limit 403 (limit set to 0), zero invoice generation (`INV-YYYY-0001`, amount 0, paid, stub), the Stripe webhook `invoice.payment_failed` moving the subscription to past_due with a failed attempt and notification, an unknown webhook event ignored, a live key refused, the real SDK client raising "No Stripe price id is configured" with no network call, an end to end billing flow (subscribe, create a store, hit the store limit, generate an invoice, cancel), tenant isolation 404s, notifications list, mark read, and preferences, email off suppressing email delivery, all six report types generated (profit unavailable with a reason when no data exists), CSV export, the daily summary Celery task through `.apply()` (report plus 1 notification), the weekly task respecting the preference (0 notifications), delivery never faked (the outbox contains the subscription email; 0 pending deliveries), analytics for an empty organization (all 10 sections unavailable with reasons), and analytics with real stored data (store revenue 10000, product units 2, revenue 20000, net 3200, profit gross 3900, net 3200, matching the hand-computed Phase 3 example, agent productivity with stub tokens labelled).
- Alembic migration 0006: upgrade from 0003 to 0004 to 0005 to 0006 and downgrade to 0005 and back, run against a live PostgreSQL 16 database (`sellerpilot_test` on localhost). After upgrade: 80 tables, revision 0006, 4 plans, all 8 Phase 6 tables present, row level security enabled with the `tenant_isolation` policy on all 7 tenant tables. Downgrade to 0005 left 72 tables, then upgrade back to head returned to 80 tables at revision 0006. The SQLite migration test in the suite covers the same upgrade and downgrade path and the 8 new table names.
- Full clean run after the final store-check reorder fix: backend pytest 164 passed, 0 failed, in 415.74s against SQLite (test file database per session), including the 29 Phase 6 tests. The run before the fix was 163 passed, 1 failed (the duplicate store test, fixed by checking the duplicate before the plan limit so a duplicate still returns 409); the two affected files were rerun at 36 passed before this final full run.
- Frontend typecheck passed with no errors, ESLint passed with no warnings or errors, and the production build passed with 23 static pages, including the new /analytics, /billing, /notifications, and /reports pages.
- Ruff: check and format both pass on the backend (app and tests), including the new billing package, notification, report, and analytics modules, routers, migration, and Phase 6 tests. No TODOs, placeholders, or em dashes in the new files.
- pip-audit: 6 known vulnerabilities, all the same pre-existing langgraph-stack advisories from Phase 4 (PYSEC-2026-83, PYSEC-2026-1527, PYSEC-2026-2573, PYSEC-2026-2574, PYSEC-2026-2575, PYSEC-2026-4240). stripe 17.1.0 has no advisory.
- Six real bugs were found by the new tests and fixed during verification: `write_audit` takes `details=`, not `details_json=`; the `PaymentAttempt` model had a provider mode check constraint but no `provider_mode` column; naive versus aware datetime comparison on SQLite in `get_plan_for_org` and `apply_pending_plan` (fixed with `as_aware`); the financial impact unavailable branch returned fewer keys than the available branch; the store limit check ran before the duplicate check, turning a duplicate into a 403; and the Phase 6 tests shared one email address and collided on the session-scoped test database (now unique per test).
- Live Stripe test-mode verification is BLOCKED: no Stripe test key exists, so no live Stripe API call was made. The real SDK path is verified only to the point of refusing live keys and raising on a missing price id, without network.
- Docker is not installed on the VM, so no Docker build or Compose run was attempted.

## Verification actually run in Phase 5

- Backend test suite: 15 new tests in `tests/test_phase5.py`, all passing against SQLite. They cover the rule condition operators (`all`, `any`, `not`, missing field, unknown operator), rule CRUD with an unknown workflow rejected, automation config defaults and update, the supplier price increase reference workflow end to end on seeded stored data (keep supplier at cost 5000 with old net 6000, new net 5000, competitor price 9500, 30-day impact -60000, confidence 1.0, verified, and duplicate event deduped), the switch path at cost 11000 with an alternative supplier at 3800 (approved, mapping updated, verified by re-reading), the raise price path at cost 11000 with an alternative supplier at 4500 (approved, recorded as not supported, listing unchanged), approval rejection stopping the action, unknown workflow rejected, the inventory reorder workflow (26 units at 4000 minor units, total 104000, approved, ordered, received, available stock 2 to 28), a spending limit of 1000 blocking a 104000 order at execution, purchase order cancel rules, an emergency stop blocking purchase execution, the listing optimization workflow (draft prepared for a score of 45, approved publish recorded as not supported with the draft marked `publish_failed` and the listing unchanged, rollback draft restoring the current title), no listing changes needed, and workflow cancel rejecting the pending approval.
- Alembic migration 0005: upgrade to head and downgrade to 0004 and back, run against a live PostgreSQL 16 database (`sellerpilot_test` database on localhost). After upgrade: 72 tables, revision 0005, with the 7 new Phase 5 tables, and row level security enabled on all five Phase 5 tenant tables (`automation_rules`, `automation_events`, `automation_settings`, `workflow_runs`, `purchase_orders`). Downgrade to 0004 left 0 Phase 5 tables, then upgrade back to head returned to 0005 with 72 tables. The SQLite migration test in the suite covers the same upgrade and downgrade path and the 7 new table names.
- Full clean run after the ruff format pass: backend pytest 135 passed, 0 failed, in 389.72s against SQLite (test file database per session), including the 15 Phase 5 tests. Frontend typecheck passed with no errors, ESLint passed with no warnings or errors, and the production build passed with 19 static pages, including the new /automations and /purchase-orders pages. Note: an earlier full-suite run was discarded because a second pytest session started by mistake shared test.db and polluted the results; the clean run above was a single session only.
- Ruff: check and format both pass on the backend (app and tests), including the new automation package, router, tasks, schemas, models, migration, and Phase 5 tests.
- Four real bugs were found by the new tests and fixed during verification: the `Approval` model field is `action_payload_json`, not `action_payload`, and it has no `requested_by_user_id` column, so the decision engine now uses the correct field names; `Product` has no `currency_code` column, so purchase order currency comes from the listing; the workflow executor read `approval.action_payload` instead of `action_payload_json`; and a not supported publish was first recorded as verified because the listing was unchanged, which contradicted the Phase 4 publish endpoint, so it is now recorded as unverified, matching Phase 4.

## Verification actually run in Phase 4

- Backend test suite: 120 passed, 0 failed, against SQLite, run with scripts/test.sh (100 tests from Phases 0 to 3 plus 20 new tests in `tests/test_phase4.py`). The new tests cover the registry (8 agents, 5 LangGraph and 3 deterministic), config update and read, a product research run completing with a decision, steps, tool calls, and a stored research run, watchlists, competitor price change detection with snapshots, alerts, and historical reports, competitor data unavailable, the listing agent approval flow ending in a verified `not_supported` publish with the draft marked `publish_failed`, approval rejection stopping the publish, the listing quality endpoint and manual draft flow with before-and-after fields, support classification with sensitive escalation and a verified `not_supported` send, support templates and analytics, order scan idempotency and resolution, the order agent approval flow marking exceptions in progress, the three deterministic agents, permission upsert with a spending limit check, emergency stop blocking runs, token budget exceeded failing a run with retry, cross tenant 404s, and the stub model router.
- Alembic migration 0004: upgrade to head and downgrade to 0003 and back, run against a live PostgreSQL 16 database (`sellerpilot_test` database on localhost). After upgrade: 65 tables, revision 0004, 8 seeded agents, 4 plans, 31 capability rows, 0 live marketplace operations seeded `supported`, and row level security enabled on the Phase 4 tenant tables including `agent_runs`. Downgrade to 0003 left 46 tables with the Phase 4 tables gone, then upgrade back to head returned to 0004 with 65 tables and 8 agents. The SQLite migration test in the suite covers the same upgrade and downgrade path and the 8 seeded agent names.
- Frontend: typecheck, lint, and production build all run on this VM and all passed. Build produced 17 static pages, including the new `/agents` (AI agent workforce dashboard with execution history and run detail) and `/approvals` (Approval Centre) pages, showing real stored data only.
- Ruff: check and format both pass on the backend (app and tests). Two real bugs were found by the new tests and fixed during verification: `AgentEngine.run` was shadowed by the `self.run` attribute holding the AgentRun row, so starting a run raised `TypeError: 'AgentRun' object is not callable`; the method is now `execute`. The `AgentRun` model has no `updated_at` column (it has `started_at` and `finished_at`), so the run serializer now returns those.
- pip-audit: 97 known vulnerabilities were reported at first (pillow 11.3.0, cryptography 46.0.3, litellm 1.80.17, langgraph 0.6.7 and its checkpoint and sdk packages). Upgrading cryptography to 50.0.0, pillow to 13.0.0, and litellm to 1.100.4 cleared 91 of them; the Phase 4 and integration tests were re-run after the upgrades (58 passed). 6 advisories remain, all in the langgraph stack (PYSEC-2026-83, PYSEC-2026-1527, PYSEC-2026-2573, PYSEC-2026-2574, PYSEC-2026-2575, PYSEC-2026-4240), whose fixes need langgraph 1.x (currently a release candidate) and checkpoint 3.x/4.x, so they are recorded as a known limitation, not upgraded in this phase.

## Verification actually run in Phase 3

- Backend test suite: 100 passed, 0 failed, against SQLite, run with scripts/test.sh. The 31 new tests in `tests/test_phase3.py` cover GTIN check digits, SKU normalization, text and image similarity, the three hand-computed profit examples plus fee rules, tax configuration, and currency conversion, product create/update/search/duplicates/merge/variants/images/CSV imports/watchlist, research runs with stored orders and with no data, trends, profit calculate/history/simulate/compare, inventory dashboard/adjust/alerts/velocity/reorder, and supplier price change alerts and reliability scoring, plus cross tenant 404s for the new endpoints.
- Alembic migration 0003: upgrade to head and downgrade to 0002 and to base, run against a live PostgreSQL 16 database (`sellerpilot` database on localhost). After upgrade: 46 tables, revision 0003, 4 plans, 31 capability rows, 5 `supported` rows (all supplier CSV import operations, verified by tests; 0 live marketplace operations seeded `supported`), and row level security enabled on the Phase 3 tenant tables. Downgrade to 0002 left 29 tables with the Phase 3 tables gone and the CSV import type constraint reverted (without `reviews`), downgrade to base left 1 table (alembic_version), then upgrade back to head returned to 0003 with 46 tables. The SQLite migration test in the suite covers the same upgrade and downgrade path.
- Frontend: typecheck, lint, and production build all run on this VM and all passed. Build produced 15 static pages, including the new `/products`, `/products/[id]`, `/research`, `/profit`, and `/inventory` pages, and the extended `/suppliers` page.
- Ruff: check and format both pass on the backend (app and tests).
- Two real bugs were found by the new tests and fixed during verification: the `reviews` CSV import type was missing from the `ck_csv_import_type` check constraint, so review imports failed with a 500; the constraint is now widened by migration 0003 in both the model and the migration, with the downgrade restoring the old constraint. The inventory test first assumed a CSV import to zero stock would record a movement; it does not, because a zero change is not a movement, and the test was corrected to assert the single adjustment movement.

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
- No live LLM run. The agents run with the stub provider only; no LLM API key exists, so no real model call has been made. Live agent runs are BLOCKED until Aqib supplies a key.
- No billing, no production deployment, no beta sellers, no public launch.
- Phase 7 is partial by design (v1.3 1 of 13, v1.3.1 11 of 18). No real seller, real store, live marketplace account, production deployment, domain, SSL certificate, production database, live backup, live Stripe verification, or lawyer review exists. The beta-readiness report measures stub runs only and does not validate the product for real sellers.
- No license file. A license is added before any public release or open source distribution.

## Honest counts

- Customers: 0
- Interviews conducted: 0
- Pilot sellers: 0
- Paying customers: 0
- Revenue: 0
- Live marketplace connections: 0
- Real stores synchronised: 0

## What is done in v1.5

Production Scale and Enterprise, 32 of 34 items, partial by design. Reliability 9 of 9, security 8 of 8, enterprise 8 of 8, final release 7 of 9. The two unticked items are "No unresolved critical security issues" (10 pip-audit advisories remain) and "Production monitoring operational" (no live monitoring provider is connected). The final production-readiness review is ticked only as "review completed, verdict NO-GO". See docs/launch/production-readiness-review-1.5.md and docs/decisions/0013-production-scale-enterprise.md.

Reliability:

- Load testing: scripts/load_test.py, in-process TestClient against a fresh SQLite database, 700 requests across 7 phases (concurrency 1 to 80), 0 errors. p95 49.1 ms at concurrency 1, about 1200 ms at concurrency 50 to 80. No breaking point found up to concurrency 80. Live-server run over real HTTP (uvicorn, fresh SQLite): 600 requests, 0 errors, breaking point at concurrency 50 (p95 2186.5 ms). Local single-node measurements only; production-scale capacity is not claimed. See docs/performance/load-test-1.5.md and docs/performance/load-stress-testing-1.5.md.
- Stress testing: same script, concurrency raised until the error rate passed 5 percent or p95 passed 2000 ms; neither happened by concurrency 80 in TestClient mode. The live-server run found the breaking point at concurrency 50.
- Database optimization: migration 0009 adds 8 composite indexes (agent runs, sync runs, products, orders, integration logs, notifications, decisions, usage records, all scoped by organization_id). All 8 verified present on live PostgreSQL 16. See docs/performance/database-optimization-1.5.md.
- Queue optimization: prefetch 1, worker max tasks per child 500, task time limits (soft 1500 s, hard 1800 s), per-task rate limits, daily Beat schedules for retention and budget enforcement. Correction: the dead letter queue is declared only; no task routes there and no failure handler exists, so exhausted tasks do not land in any DLQ. The docstrings in celery_app.py and tasks.py that claim otherwise are wrong and are recorded here as a known limitation. See docs/performance/queue-worker-scaling-1.5.md.
- Background worker scaling: per-queue worker configuration and scaling guidance in code and docs. Configuration and documentation only; no live scaled deployment exists and no worker was run under load.
- API performance optimization: `x-response-time-ms` header on every response, slow-request log over 500 ms, 8 new database indexes. No query rewrite: no slow query was measured on test data.
- AI cost optimization: monthly token budgets, per-run token caps, spend-cap estimates, model routing, enforcement at run start (403 when over budget) and by daily Celery task (disables over-budget agent configs), verified with the stub provider only. No live LLM cost exists. See docs/performance/ai-cost-optimization-1.5.md.
- Recovery testing and backup restoration testing: scripts/backup_restore_test.py. SQLite backup (1,839,104 bytes) restored with counts matching exactly; live PostgreSQL 16 pg_dump backup (224,664 bytes) restored with counts matching exactly (1 organization, 1 store, 1 product, 1 order, 1 invoice). No production backup exists. See docs/deployment/recovery-procedures-1.5.md.

Security:

- Security audit: self-audit in code and tests, scripts/security_audit.py, 14 checks, 14 passed. This is a SELF-AUDIT, never a penetration test. See docs/security/self-audit-1.5.md.
- Tenant isolation audit: cross-tenant reads return 404 on the new enterprise tables; row level security enabled on all 12 new tables in migration 0009.
- OAuth security audit: state valid, tampered, wrong-provider, expired, and garbage cases verified. No real OAuth flow verified: no OAuth app credentials exist.
- Permission audit: granular keys, custom-role union, owner-only `data.delete` stripped from non-owners, viewer cannot create teams or assign support requests.
- API security testing: 401 without and with a bad token, 404 cross-tenant, 413 over 1 MB, login rate limit 429 after 5 failures, security headers on every response.
- Security fixes in v1.5: four real bugs found by probing and fixed with regression tests (4 new tests in tests/test_phase9.py, 30 Phase 9 tests total): chunked request bodies bypassed the 1 MB limit (streaming byte-count enforcement added, multipart limit 6 MB so the intended 5 MB image upload still works); the login rate limit was bypassable with a spoofed X-Forwarded-For (limiter now keyed on email alone); a placeholder SECRET_KEY/TOKEN_ENCRYPTION_KEY was usable with APP_ENV=production (startup now refuses); requirements.txt was unresolvable (pydantic-settings pin raised 2.7.0 to 2.16.4, the version already installed). PostCSS upgraded 8.4.49 to 8.5.34, fixing 4 advisories. See docs/security-audit-v1.5.md.
- Dependency vulnerability audit: pip-audit ran for real, 10 advisories recorded (6 langgraph carried from Phase 4, 4 new orjson with no fix published). npm audit itself is blocked by the VM network policy (403 policy_denied); an OSV batch query of all 420 installed frontend packages found 33 advisory hits: Next.js 14.2.35, 25 including 2 unauthenticated RCEs (14.2.35 is the latest stable 14.2.x; the fix needs a major upgrade to Next 15.5.28+ or 16.x); PostCSS 8.4.49, 4, fixed by the upgrade to 8.5.34 (the copy nested under Next, 8.4.31, still carries them; build-time only, trusted input); glob 10.3.10, 3, dev-only transitive. Zero vulnerabilities are not claimed.
- Data retention policies: per-organization policies for audit_logs and integration_logs, retention task and manual run endpoint, log rows only, business records never touched.
- Data deletion verification: owner-only hard delete requiring an export first and a typed DELETE confirmation, verified by a test that checks every tenant table is empty afterwards.

Enterprise:

- Team management: teams with members, admin-only create and delete, member must already belong to the organization.
- Advanced role permissions: custom roles with granular keys, effective-permissions endpoint, owner-only key stripping, support assignment checks `support.assign`.
- Organization settings: one settings row per organization (currency, timezone, language, support and notification email, weekly report day).
- Advanced audit reports: filtered audit report endpoint with per-action counts and CSV export (admin-only).
- Enterprise usage limits: per-organization overrides, effective only on the enterprise plan, expiry honoured, verified on starter and enterprise plans.
- Integration management: per-provider enabled, rate limit, webhooks, auto-sync settings; disabling stops new syncs, never deletes data.
- Advanced billing: billing profile (billing email, name, tax id, purchase-order flag, invoice-approval gate, dunning retry days) and invoice approve endpoint. No prices set, so no real charge.
- Support workflows: SLA policies per category, breach report from stored rows, assignment of support requests with status move to in progress. Targets are recorded, not enforced: no support team exists.

Final release:

- All critical tests passing: full backend suite (see verification below), frontend typecheck, lint, and build passed (35 routes, 38 static pages generated, including new /enterprise, /enterprise/settings, /enterprise/audit, /readiness, and /support/sla).
- No unresolved critical security issues: NOT DONE. 10 pip-audit advisories remain unresolved.
- Production monitoring operational: NOT DONE. No live monitoring provider is connected.
- Documentation complete: decision 0013, enterprise features, performance docs, security self-audit, retention and deletion, recovery procedures, marketplace limitations, final readiness review; README, CHANGELOG, PROJECT_STATUS, ROADMAP, API, DATABASE, SECURITY updated.
- Recovery procedures documented: docs/deployment/recovery-procedures-1.5.md with local test results.
- Marketplace integration limitations documented: docs/marketplace-limitations.md, complete list of adapter limits and unavailable data.
- Customer onboarding tested: onboarding flow test in tests/test_phase9.py.
- Billing tested: subscribe, invoice generation, invoice approval, and pay flow tested in tests/test_phase9.py; zero invoice recorded paid at generation because no prices are set.
- Final production-readiness review: complete, verdict NO-GO. 14 open GO conditions, all Aqib-only (live LLM key, live marketplace account, live supplier API, live Stripe keys, plan prices, real mailer, production host, domain and TLS, live backups, live monitoring, lawyer review, real sellers, Docker verified, persistent checkpointer).

Verification in v1.5:

- Backend pytest: full suite, 242 passed, 0 failed, in 857.14 s on the working copy, single session (30 new Phase 9 tests; 212 from Phase 8 plus 30 new). Coordinator re-run after the security fixes and ruff format pass. A sibling run earlier the same day also passed 242 from a copy of the backend on tmpfs (/dev/shm), because the VM's overlay filesystem returned intermittent SQLite disk I/O errors on the working copy after a runtime restart; the copy was verified byte-identical to the working copy for app/ and tests/. Standalone Phase 9 run on the working copy also passed (30 passed) before the I/O errors began, and again (30 passed, 110.70 s) after the ruff format fix to middleware.py.
- Alembic migration 0009: upgrade and downgrade round trip passed on live PostgreSQL 16 (102 tables at head, 90 at 0008), and the SQLite migration test passes with the 12 new tables and the 0009 to 0008 downgrade. RLS policies exist on the new tables in PostgreSQL.
- Frontend: typecheck, lint, and build passed (35 routes, 38 static pages generated, including /enterprise/settings, /enterprise/audit, and /support/sla). Ruff passes on the new Phase 9 files; pre-existing long lines in migrations 0001 to 0004 remain.
- npm audit could not run (registry endpoint blocked by VM policy); the OSV fallback query of all 420 installed packages found 33 advisory hits (Next.js 25, PostCSS 4 fixed by the 8.5.34 upgrade, glob 3 dev-only). PostCSS 8.4.49 upgraded to 8.5.34; build and typecheck re-verified after the upgrade. requirements.txt pydantic-settings pin fixed (2.7.0 to 2.16.4).
- Live API smoke test against PostgreSQL 16 and Redis 7: /health/ready reports database ok and redis ok; register, verify, organization, team, readiness (no_go), and AI budget all work against the live database. PostgreSQL 16 and Redis 7 were reinstalled via apt during this phase after another VM replacement removed them, and the cluster was started by hand.
- Load test, backup and restore test, security audit script, and pip-audit results are recorded above and in their documents. npm audit did not run (registry endpoint blocked by VM policy).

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
- The langgraph stack has 6 known pip-audit advisories (PYSEC-2026-83, PYSEC-2026-1527, PYSEC-2026-2573, PYSEC-2026-2574, PYSEC-2026-2575, PYSEC-2026-4240) whose fixes need langgraph 1.x, currently a release candidate, and checkpoint 3.x/4.x. They are not upgraded in this phase; see docs/decisions/0008-agent-orchestration.md. In v1.5, pip-audit found 4 more advisories in orjson 3.13.0 (PYSEC-2026-4403, PYSEC-2026-4404, PYSEC-2026-4405, PYSEC-2026-4406) with no fix version published, so there is nothing to upgrade to yet. Total: 10 advisories. The frontend has 25 known Next.js 14.2.35 advisories including 2 unauthenticated RCEs; the fix needs a major Next.js upgrade to 15.5.28+ or 16.x, not done in this phase. The dead letter queue is declared only: no task routes there and no failure handler exists, so exhausted tasks do not land in any DLQ; the celery_app.py and tasks.py docstrings claiming otherwise are wrong.
- The agent checkpointer is in-memory per process. The database rows are the durable record, and resume falls back to them when no checkpoint exists, but the fallback path is not covered by a restart test.
- Customer message synchronization is not built (v1.0.4): no adapter supports listing or syncing customer messages from a marketplace, so conversations exist only from stored data. Publishing a listing draft and sending a customer message are also not supported by any adapter yet; approved attempts are recorded as not supported.
- No adapter contacts a supplier (v1.1.1): an ordered purchase order is a record inside SellerPilot, and the seller sends the order outside the system. No adapter supports price updates either, so an approved price change is recorded as not supported.
- Rollback is a restoring draft only (v1.1.2): no provider supports a rollback endpoint.
- No Stripe test key exists (v1.2): no live Stripe API call has been made, so live test-mode verification is BLOCKED until Aqib supplies a test key. Live keys are refused by design. Plan prices are not set, so invoices total zero minor units and no charge is ever recorded, and the real SDK subscription path raises until a Stripe price id is configured. These are Aqib-only.
- No real mailer exists (v1.2.1): email notifications use the dev outbox file in development; no real email was sent.
- Per-organization storage accounting is not implemented (v1.2): storage usage is reported unavailable, not guessed. AI token counts are stub counts; no live model call has been made.
- Report scheduling and pending downgrade application need Celery Beat wiring in deployment (v1.2, v1.2.1): the tasks are defined and tested through `.apply()`, but no Beat schedule exists in this repository.
- Monitoring and error alerting are code only (v1.3.1): no live monitoring provider, alerting provider, or error tracking provider is connected. The error tracking hook records to the structured log only. Alert rules notify through the in-app notification engine.
- The legal documents are drafts (v1.3.1): terms, privacy policy, and data processing disclosures are not final and not lawyer reviewed.
- The demo environment shows invented sample data, clearly labelled as such on the page. No demo figure is stored in any organization and none appears in a real dashboard.

## Next version

None. v1.5 is the final phase in the roadmap. The remaining work is Aqib-only: real marketplace, supplier, LLM, and Stripe accounts; a production host with a domain, TLS, and a managed database; scheduled production backups; a live monitoring provider; lawyer review of the legal documents; real beta sellers; and a Docker build on a machine with Docker.

Phase 9 is partial by design: v1.5 32 of 34, with evidence above. The unticked items are "No unresolved critical security issues" (10 pip-audit advisories remain) and "Production monitoring operational" (no live monitoring provider is connected). The final production-readiness review is complete with verdict NO-GO.

Phase 8 is complete: v1.4 13 of 13, v1.4.1 10 of 10, all with evidence above. No Phase 8 item is left unticked.

The live acceptance parts of v0.5 and v0.6 stay open until real test accounts exist: real test accounts can connect and synchronize supported data (v0.5), and at least one functioning integration per prioritized marketplace with verified capabilities (v0.6). Until then, the v0.7 to v0.9 intelligence features work only from synced or imported data.

Phase 7 is partial by design: v1.3 1 of 13, v1.3.1 11 of 18, all with evidence above. The unticked items are Aqib-only real-world steps, recorded in the checklist with dated notes.

Phase 9 is the final phase and is partial by design (v1.5 32 of 34). The final production-readiness review verdict is NO-GO: all 14 GO conditions are open, all Aqib-only. Production monitoring is not operational, 10 dependency advisories remain unresolved, no live marketplace connection, live LLM call, live Stripe call, or real email has ever happened, and Docker builds remain unverified. There is no next version; v1.5 is the last phase in the roadmap. What remains is Aqib-only: real accounts, a production host, a lawyer review, real sellers, and a Docker build on a machine with Docker.

Phase 5 is complete: v1.1 16 of 16, v1.1.1 8 of 8, v1.1.2 7 of 7, all with evidence above. No Phase 5 item is left unticked.

The one unticked Phase 4 item is customer message synchronization (v1.0.4): no adapter supports listing or syncing customer messages from a marketplace, so conversations exist only from stored data.

The one unticked Phase 3 item is product synchronization status (v0.7): no dedicated per-product sync status field exists. Sync activity is traceable through product history rows with source `sync` and store sync runs.
