# Changelog

All notable changes to SellerPilot AI are recorded here. The format is based on Keep a Changelog. Versions are in order from v0.1 to v1.5, as set in ROADMAP.md.

## [1.5.0] - 2026-12-11

### Added

- v1.5 Production Scale and Enterprise (partial, 32 of 34 items): team management, custom roles with granular permissions and owner-only `data.delete`, organization settings, advanced audit reports with CSV export, enterprise usage overrides effective only on the enterprise plan, per-provider integration settings, advanced billing profiles and invoice approval, support SLA policies and breach reporting with assignment, monthly AI cost budgets with per-run token caps and enforcement at run start and by daily Celery task, data retention policies with a retention task, owner-only data export and hard deletion with a typed DELETE confirmation and post-delete verification, and the final production-readiness review. Alembic migration 0009: 12 new tables (teams, team_memberships, custom_roles, organization_settings, ai_cost_budgets, data_retention_policies, enterprise_usage_overrides, integration_settings, billing_profiles, support_sla_policies, data_export_requests, production_readiness_reviews), with row level security on all twelve in PostgreSQL, plus 8 composite indexes scoped by organization_id.
- Reliability: local load and stress testing (scripts/load_test.py, 700 requests, 0 errors, no breaking point up to concurrency 80 in TestClient mode; live-server run over real HTTP, 600 requests, 0 errors, breaking point at concurrency 50, single-node measurement only), database optimization (8 new indexes), queue optimization (prefetch 1, max tasks per child 500, per-task rate limits, Beat schedules for retention and budget enforcement; the dead letter queue is declared only, no task routes there, so exhausted tasks do not land in any DLQ), API performance (x-response-time-ms header, slow-request log over 500 ms), AI cost optimization in code with the stub provider only, recovery and backup restoration testing (scripts/backup_restore_test.py, SQLite and live PostgreSQL 16 restores with counts matching exactly).
- Security: self-audit script (scripts/security_audit.py, 14 checks, 14 passed) and a written self-audit (docs/security/self-audit-1.5.md). This is a SELF-AUDIT, never a penetration test. Tenant isolation, OAuth state, permission, and API security checks are automated tests plus a written review of the code.
- Frontend `/enterprise` page (teams, custom roles, organization settings) and `/readiness` page (14 GO conditions, 6 closed checks, verdict NO-GO), plus `/enterprise/settings` (organization settings form), `/enterprise/audit` (filtered audit report with CSV export), and `/support/sla` (SLA policies, breach report, request assignment), with dashboard links, all showing real stored data only.
- Security fixes: chunked request bodies bypassed the 1 MB limit (streaming byte-count enforcement added), login rate limit bypassable via spoofed X-Forwarded-For (limiter now keyed on email alone), placeholder SECRET_KEY/TOKEN_ENCRYPTION_KEY usable in production (startup now refuses), unresolvable pydantic-settings pin fixed (2.7.0 to 2.16.4). PostCSS upgraded 8.4.49 to 8.5.34, fixing 4 advisories. Four new regression tests in tests/test_phase9.py (30 Phase 9 tests total). See docs/security-audit-v1.5.md.
- Documentation: decision record 0013, enterprise features, performance docs (load test, database optimization, queue and worker scaling, AI cost optimization), security self-audit, data retention and deletion, recovery procedures, marketplace limitations, and the final production-readiness review (docs/launch/production-readiness-review-1.5.md).
- CI: pip-audit, security self-audit, and local load test steps added to the prepared workflow in ~/workspace/goals/sellerpilot-ai/hidden_files/ci-workflows/ci.yml (Aqib adds the file through the GitHub web UI; it is not in the repository).

### Known limitations

- Final production-readiness review verdict is NO-GO. All 14 GO conditions are open, all Aqib-only: live LLM key, live marketplace account, live supplier API, live Stripe keys, plan prices set, real mailer, production host, domain and TLS, live backups, live monitoring, lawyer review, real sellers, Docker verified, persistent checkpointer.
- "No unresolved critical security issues" is unticked: pip-audit found 10 advisories (6 langgraph carried from Phase 4, 4 orjson with no fix version published). npm audit could not run: the registry audit endpoint is blocked by the VM network policy, so an OSV batch query of all 420 installed packages was used instead; it found 33 advisory hits, including 25 in Next.js 14.2.35 (2 unauthenticated RCEs; fix needs a major Next.js upgrade to 15.5.28+ or 16.x, not done in this phase).
- "Production monitoring operational" is unticked: monitoring is code only, no live monitoring provider is connected.
- Load and stress results are local single-node measurements on a small VM; production-scale capacity is not claimed. No breaking point was found up to concurrency 80, but that says nothing about production load.
- No live LLM call has been made; agents run with the stub provider. No live Stripe call has been made; no Stripe test key exists. No real email has been sent. Docker builds and Compose remain unverified.
- Background worker scaling is configuration and documentation only; no live scaled deployment exists.

## [1.4.1] - 2026-12-11

### Added

- v1.4 Advanced Agent Workforce (13 of 13 items): transparent statistics forecasting only, no machine learning. Moving average, linear trend, and seasonal naive forecasts from stored daily order history, each stored with its method, inputs, 95 percent interval, and confidence; unavailable below 14 days of history with the reason stated. Trend detection (rising, falling, stable) from slope and window change. Product opportunity alerts for demand spikes, demand drops, and opportunities, raised idempotently. Supplier risk prediction as a deterministic rule score from Phase 3 reliability plus recorded price increases, stock-outs, shipping changes, and the discontinued flag. Inventory forecasting reusing Phase 3 velocity with days until stockout, stockout date, and reorder-by date. Customer sentiment as a deterministic lexicon score from stored reviews and messages, documented as such; unavailable with no scored text. Return pattern detection from stored inventory movements versus sold units, with alerts. Advanced competitor intelligence from the latest two stored snapshots. Cross-marketplace analytics per store and per product from stored orders, items, and listings. Multi-agent planning as a layer over Phase 5 workflows: steps run in dependency order with topological validation, and a step waiting for approval pauses the plan. Agent performance evaluation from stored agent runs (success rate, duration, stub token counts, approval outcomes). Workflow optimization from stored workflow runs, generating recommendations that are never applied silently. Advanced reporting combining agent performance, workflow optimization, sentiment, cross-marketplace, trends, decisions, and automation from stored data only.
- v1.4.1 Dropshipping Intelligence (10 of 10 items): product-to-supplier matching reusing the Phase 4 matching tool, enriched with Phase 3 reliability. Supplier stock, price, and shipping monitoring from stored supplier history and CSV data, with price change percentages and shipping change counts. Order fulfillment monitoring from stored orders (fulfillment rate, average fulfillment days, at-risk orders unfulfilled for 3 days or more). Supplier reliability scoring reusing Phase 3. Alternative supplier discovery from matched but unmapped supplier products. Profit impact analysis per supplier from the deterministic Phase 3 profit module, best supplier first. Supplier failure alerts (reliability below 50, latest availability out of stock, or price rise above 20 percent), raised idempotently. Approval-based supplier switching: a request creates a persistent Decision and Approval, the permission check runs again at execution time, and only then does the stored mapping change; it follows the Phase 5 switch path and needs the seller to grant the supplier intelligence agent Execute permission first. Alembic migration 0008: 5 new tables (forecasts, advanced_alerts, agent_plans, optimization_suggestions, supplier_switch_requests), with row level security on all five in PostgreSQL.
- Frontend `/forecasting` page (demand and inventory forecasts with method, inputs, and interval, plus alert scanning and open alerts) and `/dropshipping` page (supplier failure check, fulfillment summary, mapped-products overview, switch requests), with dashboard links, all showing real stored data only.
- Decision record: docs/decisions/0012-advanced-intelligence-transparent-statistics.md.

### Known limitations

- Forecasting is statistics only. It does not model promotions, market shocks, or seasonality beyond the weekday mean, and the confidence interval says so when the series is volatile. No machine learning model exists and no "AI predicts" claim is made anywhere.
- Sentiment is a fixed lexicon score, not NLP understanding and not a live model.
- All monitoring runs on stored, synced, or imported data only. There is no live supplier or dropshipping provider API; the Phase 2 AliExpress decision stands. A supplier with no stored history has no reliability score and no risk prediction.
- In-memory LangGraph checkpointer and in-memory rate limiting remain as in earlier phases. Docker builds and Compose remain unverified. No live LLM call has been made; agents run with the stub provider.

## [1.3.1] - 2026-12-11

### Added

- v1.3 Closed Beta (partial, 1 of 13 items): support documentation in `docs/support/` (getting started, connecting a store, agent permissions, approvals, billing, getting help) and an in-app `/help` page with the same content. The other 12 items need real sellers, real stores, and real usage, so they stay unticked; see docs/decisions/0011-beta-launch-partial.md.
- v1.3.1 Public Launch (partial, 11 of 18 items): an honest landing page at `/` (in development, preparing for a closed beta, no customers or metrics claimed), a pricing page at `/pricing` from a public plans endpoint that returns prices as null with price status not set, a demo environment at `/demo` with static sample data behind a visible banner and an exit link (demo data never enters an organization's tables), a guided onboarding workflow (five steps, each completing only when the stored record behind it exists) with the `/onboarding` page, a product support workflow (requests, replies, escalation of refund, dispute, and legal cases, status changes) with the `/support` page, product documentation in `docs/product/` (overview of the 18 modules, the eight agents, the OBSERVE to REPORT cycle, the permission model), draft legal documents in `docs/legal/` and on `/terms`, `/privacy`, `/data-processing` (each headed DRAFT, requiring lawyer review), monitoring code (a metrics endpoint from stored rows, structured health checks, an error tracking hook with no provider connected by default), error alerting code (alert rules evaluated against stored data, notified through the notification engine, plus a Celery `check_alert_rules` task), a production deployment runbook with backup and restore procedures and a production-readiness checklist listing every open item, and a beta-readiness report endpoint computed from stored data only (agent run outcomes, decision confidence, approval outcomes, stub token totals, operational failures, open gaps, verdict `not_ready_for_beta`). Alembic migration 0007: 5 new tables (onboarding_progress, support_requests, support_request_replies, alert_rules, beta_readiness_reports), with row level security on all five in PostgreSQL, and the notification type check constraint widened to allow `alert_rule`.
- Frontend `/pricing`, `/demo`, `/onboarding`, `/support`, `/help`, `/terms`, `/privacy`, and `/data-processing` pages, with dashboard and navigation links, all showing real stored data only except `/demo`, which is labelled sample data.
- Decision record: docs/decisions/0011-beta-launch-partial.md.

### Known limitations

- Phase 7 is partial by design. No real seller, real store, live marketplace account, production deployment, domain, SSL certificate, production database, live backup, live Stripe verification, or lawyer review exists. Those items stay unticked.
- The beta-readiness report measures stub runs only. It does not validate agent decisions, approval workflows, AI costs, or task success for real sellers; those checklist items stay unticked until real sellers exist.
- Monitoring and error alerting are code only: no live monitoring or alerting provider is connected, and the error tracking hook records to the structured log only.
- The legal documents are drafts. They are not final and not lawyer reviewed.
- No live LLM call has been made; agents run with the stub provider. No live Stripe call has been made; no Stripe test key exists.

## [1.2.2] - 2026-12-11

### Added

- v1.2 Subscription and Billing: Stripe integration in test mode only through the stripe-python SDK (17.1.0), with a clearly marked stub provider when no key is configured; Starter, Growth, Professional, and Enterprise plans as configurable limits only (no prices, no Stripe price ids); subscribe, upgrade at once, downgrade scheduled for period end, cancel at period end or immediately, reactivate; payment failure handling through stored payment attempts, past_due status, and critical notifications; usage metering from real stored counts (stores, monitored products, agent executions, AI tokens as stub counts, workflow executions, orders); usage dashboard; billing history with invoices and payment attempts; real subscription enforcement (store creation, product creation, agent run start, and workflow start return 403 at the plan limit; order sync never drops data and only flags an overage). Alembic migration 0006: 8 new tables (subscriptions, invoices, payment_attempts, usage_records, notifications, notification_deliveries, notification_preferences, reports), with row level security on the seven tenant tables in PostgreSQL.
- v1.2.1 Notification and Reporting System: in-app notifications with per-channel delivery tracking (delivered only when the channel actually accepted the message), email notifications through the existing dev outbox in development (no real mail sent), critical alerts, daily summaries and weekly reports through Celery tasks (Beat wiring is deployment), profit, inventory, agent activity, and automation reports computed from stored data only, report CSV export generated from the same stored rows, and per-user notification preferences (email, in-app, daily summary, weekly report, critical alerts, per-type email silencing).
- v1.2.2 Analytics Dashboard: store performance, product performance, profit analytics, inventory analytics, supplier analytics, competitor analytics, order exception analytics, customer support analytics, agent productivity, and financial impact reporting, all from stored data only, with unavailable sections marked as such instead of invented. Profit analytics reuse the deterministic Phase 3 profit calculations; financial impact reuses the stored Phase 5 decision values.
- Frontend `/billing` page (plans, current subscription with subscribe/change/cancel/reactivate, usage table, invoices with generation, payment attempts), `/notifications` page (list with delivery status, mark read, read-all, preferences), `/reports` page (generate, list with summaries, CSV export), and `/analytics` page (ten sections with unavailable reasons), all showing real stored data only.
- Decision record: docs/decisions/0010-stripe-test-mode-billing.md.

### Known limitations

- No Stripe test key exists, so no live Stripe call has been made; live test-mode verification is BLOCKED until Aqib supplies one. Live keys are refused by design.
- Plan prices are not set, so invoices total zero minor units and no charge is ever recorded. The real SDK subscription path raises until a Stripe price id is configured for the plan.
- No real mailer exists; email notifications use the dev outbox file in development.
- Per-organization storage accounting is not implemented, so storage usage is reported unavailable, not guessed.
- AI token counts are stub counts; no live model call has been made.
- Report scheduling and pending downgrade application need Celery Beat wiring in deployment.

## [1.1.2] - 2026-12-11

### Added

- v1.1 Automation and Decision Engine: shared decision engine that creates a persistent decision with trigger, evidence, data sources, analysis, recommendation, confidence with its reason, estimated financial impact, risk, required permission, execution status, and verification result, plus an approval when a state change is needed; business rule engine with JSON conditions (`field`, `op`, `value`, `all`, `any`, `not`) where a missing field never matches; trigger based, scheduled, and event driven workflows with a shared correlation id across delegated agent runs; agent collaboration and cross-agent task delegation through the Phase 4 engine; decision confidence from the share of expected evidence present; financial impact estimation from the deterministic profit module only; risk evaluation; policy enforcement through the permission engine at execution time; human approval centre extended to workflow approvals; execution history and execution verification; emergency stop enforcement; automation configuration with an auto-execute limit that defaults to zero. Reference workflow: supplier price increase, with supplier detection, profit recalculation, competitor price check, decision with alternatives (keep, switch, raise price), recommendation, approved execution, and verification.
- v1.1.1 Autonomous Inventory Operations: stock threshold triggers from the Phase 3 evaluation, reorder forecasting with the Phase 3 formula, supplier comparison by stored price then reliability, purchase recommendations with expected margin from the deterministic profit module, purchase order generation, spending limit enforcement re-checked at execution, approval based ordering, and purchase status monitoring with receiving that records an inventory movement and updates stored levels. An ordered purchase order is a record inside SellerPilot; no adapter contacts a supplier.
- v1.1.2 Autonomous Listing Operations: scheduled listing analysis with the Phase 4 deterministic scorer, listing quality monitoring with stored scores, competitor price comparison from stored snapshots, listing change recommendations as drafts, approval based listing updates, change verification by re-scoring, and rollback as a restoring draft (no provider supports a rollback endpoint).
- Alembic migration 0005: 7 new tables (automation_rules, automation_events, automation_settings, workflow_runs, workflow_steps, purchase_orders, purchase_order_items), with row level security on the five tenant tables in PostgreSQL.
- Celery tasks: `run_automation_workflow`, `run_inventory_threshold_check` (one reorder workflow per low level), `run_scheduled_listing_analysis`, and `process_automation_event_task`. Beat wiring for the schedules is deployment, as in Phase 4.
- Frontend `/automations` page (workflow runs with steps, rule management, events, automation settings, emergency stop state) and `/purchase-orders` page (order list with submit, receive, and cancel), plus dashboard links. The Approval Centre now routes workflow approvals (no agent run) to the automation approval endpoints. All pages show real stored data only.
- Decision record: docs/decisions/0009-automation-decision-engine.md.

### Known limitations

- No LLM API key exists, so workflows run with the stub provider only; no live model call has been made.
- No adapter supports listing publishing, price updates, message sending, or marketplace cancel and refund actions, so approved attempts are recorded as not supported and the listing is left unchanged.
- No adapter contacts a supplier, so an ordered purchase order must be sent by the seller outside the system.
- Rollback is a restoring draft only; no provider supports a rollback endpoint.
- The LangGraph checkpointer is in-memory per process; the database rows are the durable record.

## [1.0.5] - 2026-12-10

### Added

- v1.0 AI agent infrastructure: LangGraph 0.6.7 and LiteLLM 1.100.4, agent registry with all eight agents (five LangGraph workflow agents, three deterministic), agent configuration with schedules and token budgets, execution engine with a seven-node state graph (load context, analyze, decide, approval gate, execute, verify, finalize), shared business context from stored facts only, structured `DecisionOutput` validation, tool registry with 14 tools wrapping the Phase 3 intelligence modules, stub model provider for testing with no live key, token tracking with per-run budgets, timeouts, bounded retries, persistent runs, steps, tool calls, decisions, approvals, and execution history, tracing per run, human approval interrupts with database resume fallback, failure recovery by retry, and an agent test framework. Frontend `/agents` page (AI agent workforce dashboard with execution history and run detail) and `/approvals` page (Approval Centre), both showing real stored data only.
- v1.0.1 Product Research Agent: discovery workflow, trend, demand, and competition analysis, supplier matching, profitability integration, risk evaluation, explainable ranking, research history and reports, product watchlists, and scheduled research through a Celery task (Beat wiring is deployment).
- v1.0.2 Competitor Intelligence Agent: tracking configuration, product mapping, price monitoring, listing comparison, availability monitoring, change detection, competitive alerts, and historical reports. Review data is recorded as unavailable because no provider returns it through a permitted source.
- v1.0.3 Listing Optimization Agent: deterministic quality scoring (0 to 100), title optimizer with per-provider limits, description generator, keyword suggestions, attribute analysis, completeness score, before-and-after comparison, draft management, approval workflow, and authorized publishing integration. No adapter supports publishing yet, so approved attempts are recorded as not supported with the draft marked `publish_failed`.
- v1.0.4 Customer Support Agent: message classification with sensitive-case escalation, customer and order context retrieval, response generation, templates, conversation history, escalation workflow, human approval, authorized message sending, and support analytics. Customer message synchronization is NOT built (no adapter supports it); the agent works on stored conversations only. No adapter supports sending yet, so approved sends are recorded as not supported.
- v1.0.5 Order Operations Agent: order monitoring, payment issue, fulfillment delay, tracking issue, late delivery risk, supplier stock issue, and cancellation request detection, exception classification with idempotent scanning, resolution recommendations, approval workflow, authorized action execution (approved resolutions mark exceptions in progress with the resolution recorded), and resolution verification.
- Alembic migration 0004: 19 new tables for agents, runs, steps, tool calls, decisions, approvals, permissions, emergency stops, listing drafts and quality scores, order exceptions, customers, conversations, messages, competitor tracking and snapshots, and support templates, seeding the eight agents, with row level security on the tenant tables in PostgreSQL.
- Permissions engine: per-agent/store/action levels with Observe, Recommend, Draft, Approve, and Execute, most-restrictive check order (emergency stop, permission level, spending limit, approval), spending limits, and an emergency stop that blocks runs.
- Dependencies: cryptography 46.0.3 to 50.0.0, pillow 11.3.0 to 13.0.0, litellm 1.80.17 to 1.100.4.

### Known limitations

- No LLM API key exists, so agents run with the stub provider only; no live model call has been made.
- The langgraph stack has 6 known pip-audit advisories whose fixes need langgraph 1.x (a release candidate) and checkpoint 3.x/4.x; see docs/decisions/0008-agent-orchestration.md.
- The LangGraph checkpointer is in-memory per process; the database rows are the durable record.
- Customer message synchronization is not built in v1.0.4.
- No per-product synchronization status field; see 0.9.0.

## [0.9.0] - 2026-12-10

### Added

- Inventory intelligence: dashboard with stock levels, velocity, and days of inventory, manual stock adjustment with movement history, stockout, overstock, and discrepancy detection with idempotent alert recompute, reorder recommendations from velocity, lead time, and safety days, and a Celery task for alert recompute. Frontend `/inventory` page with levels, alerts, resolve, recompute, and reorder recommendations.
- Supplier intelligence: reliability scoring over the last 90 days of price and availability history (availability 50%, price stability 30%, shipping stability 20%), with no score below 5 records; price, availability, and shipping change alerts created during CSV imports by comparing with the previous stored value; discontinued candidates flagged when a supplier product has not been checked in 90 days and is out of stock; price and availability history endpoints. Reliability and alerts added to the `/suppliers` page.
- CSV import types `products`, `inventory`, and `reviews` added to the import type check constraint by migration 0003 (the constraint in 0002 did not include `reviews`, which made review imports fail with a 500; fixed and covered by tests).

### Not in this version

- No live marketplace or supplier connection. Inventory and supplier intelligence work only from synced or imported data; velocity is unavailable with no orders in 30 days, and reliability is unavailable with fewer than 5 history records.
- No per-product synchronization status field. Sync activity is traceable through product history rows with source `sync` and store sync runs, but there is no dedicated sync status per product.
- No agents as running code, no billing, no production deployment.

### Known limitations

- Reorder recommendations need a known sales velocity; with no orders they are not created.
- Customers: 0. Interviews: 0. Paying customers: 0. Pilot sellers: 0.

## [0.8.0] - 2026-12-10

### Added

- Deterministic profit intelligence: one formula (decision 0005) in `app/intelligence/profit.py`. Gross profit is selling price minus product cost, marketplace fee, payment fee, shipping, fulfilment, and packaging; net contribution subtracts tax, advertising, and return allowance. Margin and ROI are in basis points. Break-even price solves net contribution equals zero, rounded up, and is null when percentage fees and tax eat the whole price. Minimum selling price equals the break-even price.
- Fee rules per provider and fee type (percentage in basis points plus a flat amount), applied only when no explicit fee is given; tax configuration per organization; currency conversion from stored rates only, with no rate meaning unavailable, never estimated. No fee rate is seeded.
- Profit history, scenario simulation with the same formulas, supplier comparison sorted by net contribution, and an append-only audit trail: every calculation stores inputs, assumptions, formula version, and who calculated it (`system`, `user`, or `agent`, never a language model).
- Frontend `/profit` page: calculator with result, assumptions, and inputs, calculation history, fee rules, tax configuration, and currency conversion.

### Not in this version

- No live marketplace or supplier connection. Profit is computed only from the seller's own inputs and stored fee rules, tax configuration, and supplier prices.
- No agents as running code, no billing, no production deployment.

### Known limitations

- Verified against hand-computed examples: flat fees (gross 3900, net 3200, margin 32%, ROI 80%, break-even 6800 on a 10000 price), percentage fees (marketplace fee 2630, payment fee 610, gross 7660, net 6660, break-even 12081 on a 20000 price), and a loss case (net -1000, margin -20%, ROI -16.67%).
- Customers: 0. Interviews: 0. Paying customers: 0. Pilot sellers: 0.

## [0.7.0] - 2026-12-10

### Added

- Unified product model with variants, images, change history, marketplace and supplier mappings, and inventory levels. GTIN validated with check digit, SKUs normalized by trimming and uppercasing, duplicate detection by GTIN, SKU, or title similarity with merge, product search and filters, and watchlist.
- Product CSV imports for products, inventory, and reviews, with per-row validation and GTIN check digit rejection. Image upload with deterministic 8x8 grayscale average hash (Pillow) for similarity matching; text similarity by token Jaccard.
- Explainable product research from stored data only: research runs, per-dimension scores, evidence, missing data, confidence, and rankings. Weights sum to 1.00 across 11 dimensions (demand, sales velocity, trend momentum, competition, exact supplier match, supplier availability, shipping, profitability, returns risk, compliance completeness, data confidence). A dimension with no data is null and listed as missing, never guessed. Category trends are aggregates of the seller's own stored listings and orders, labelled as not a live marketplace feed.
- Alembic migration 0003: 17 new tables (product variants, images, history, reviews, research runs, research results, rankings, watchlists, fee rules, tax configs, currency rates, profit calculations, profit scenarios, inventory alerts, reorder recommendations, supplier alerts, supplier reliability scores), with row level security on the tenant tables in PostgreSQL.
- Frontend pages `/products`, `/products/[id]`, and `/research` with real stored data only.

### Not in this version

- No live marketplace connection. Trend, demand, review, and competition data come only from synced or imported data. Exact seven day sold data is not claimed.
- No per-product synchronization status field; see 0.9.0.
- No agents as running code, no billing, no production deployment.

### Known limitations

- Research with no orders, listings, reviews, mappings, or profit calculation for a product returns only the data completeness dimension (for example 50.0 when brand and category are present and GTIN and description are absent), with confidence 0.03.
- Customers: 0. Interviews: 0. Paying customers: 0. Pilot sellers: 0.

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
