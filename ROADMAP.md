# SellerPilot AI Roadmap

Version: 1.3.1
Date: 2026-12-11

Roadmap from v0.1 to v1.5, in order. Complete versions sequentially. Do not skip phases. Do not mark a version complete without evidence.

## Phase 0: Product Discovery and Architecture

### v0.1 - Product Definition and Technical Architecture

Status: complete, pushed 2026-12-09, head d2d614a2.

Product scope, personas, seller workflows, eight agents, agent responsibilities, interaction contracts, MVP scope, monetization strategy, marketplace API capabilities and restrictions, customer acquisition strategy. System architecture, multi-tenant architecture, database ERD, API conventions, authentication architecture, agent orchestration architecture, permission architecture, background job architecture, integration architecture, observability strategy. README, ARCHITECTURE, DATABASE, API, SECURITY, CONTRIBUTING, CHANGELOG, .env.example.

Acceptance: approved architecture and documented implementation plan.

## Phase 1: Platform Foundation

### v0.2 - Repository and Infrastructure

Status: complete locally, 2026-12-10. Not pushed yet. Celery chosen over Dramatiq. Money settled as integer minor units with a currency code. Docker Compose not run end to end on the build VM (no Docker there).

Monorepo, Next.js frontend, FastAPI backend, Python environment, PostgreSQL, Redis, Celery or Dramatiq, Dockerfiles, Docker Compose, development environments, database migrations, structured logging, health check endpoints, CI pipeline, automated testing, linting and formatting, dependency security checks.

Acceptance: the complete development environment starts reliably with documented commands.

### v0.3 - Authentication and Multi-Tenancy

Status: complete locally, 2026-12-10. Not pushed yet. 32 backend tests passing. Server to server API keys not built; that is a v0.3 follow up.

User registration, login, email verification, password recovery, secure session management, user profiles, organization creation, organization membership, tenant isolation, role based access control, store ownership model, API authentication, security middleware, audit logging, authentication tests, tenant isolation tests.

Acceptance: multiple sellers can use the platform without accessing each other's information.

## Phase 2: Ecommerce Connectivity

### v0.4 - Integration Framework

Status: complete locally 2026-12-10, 13 of 13 items, stub verified. Not pushed yet.

Marketplace adapter interface, OAuth connection framework, secure credential storage, token refresh, integration health monitoring, API rate limit handling, webhook infrastructure, retry mechanism, idempotency, integration logs, connection revocation, CSV import framework, integration capability registry.

Acceptance: the platform can safely connect, authenticate and synchronize data through a tested integration adapter.

### v0.5 - Shopify and eBay Integration

Status: code complete locally 2026-12-10, 20 of 20 items built with stub verification. Live acceptance BLOCKED: no real test accounts exist.

Shopify OAuth, store, product, inventory, and order synchronization, webhook subscriptions, error handling. eBay OAuth, account connection, active listing synchronization, product information retrieval, order and inventory synchronization where supported, rate limit handling, error handling. Store connection dashboard, disconnection, sync status, last synchronization timestamp, integration diagnostics.

Acceptance: real test accounts can connect and synchronize supported data.

### v0.6 - Amazon and Supplier Integration

Status: code complete locally 2026-12-10, 18 of 18 items built with stub verification. Live acceptance BLOCKED: no real test accounts exist. No AliExpress adapter is built; see docs/decisions/0004-aliexpress-feasibility.md.

Amazon SP-API authorization, seller account connection, catalog, listing, inventory, and order synchronization, financial data where authorized, rate limit management, diagnostics. Supplier adapter framework, CSV supplier imports, product catalog, price, and availability imports, supplier mapping, data normalization, AliExpress integration feasibility and permitted access review, supplier API integration where supported.

Acceptance: at least one functioning integration per prioritized marketplace, with verified capabilities and documented limitations.

## Phase 3: Core Business Intelligence

### v0.7 - Product and Catalog Intelligence

Status: complete locally 2026-12-10, 39 of 40 items. Product synchronization status is not done: no dedicated per-product sync status field exists. Not pushed yet.

Unified product model, product identification, SKU mapping, GTIN, UPC, and EAN mapping where available, product variation handling, deduplication, marketplace and supplier product mapping, product image management, search, filtering, history, synchronization status. Product research: eBay trend discovery, category trend discovery, popularity analysis, recent demand analysis, verified sales data ingestion where available, seven day demand analysis where data supports it, review and rating analysis, competition analysis, trend momentum, supplier exact match discovery, image and text similarity matching, supplier availability verification, confidence score, risk score, ranking engine. Ranking dimensions: demand, sales velocity, trend momentum, competition, exact supplier match, supplier availability, shipping, profitability, returns risk, compliance risk, data confidence.

Acceptance: a seller can discover and evaluate products using evidence backed research.

### v0.8 - Profit Intelligence

Status: complete locally 2026-12-10, 20 of 20 items. Deterministic formula v1, verified against hand-computed examples. Not pushed yet.

Product cost, marketplace fee, payment fee, shipping, fulfillment, packaging, tax, advertising, and return allowance calculations. Gross profit, net contribution, ROI, profit margin, break even price, minimum selling price, supplier comparison, currency conversion, profit history, scenario simulation, calculation audit trail.

Acceptance: all profit figures are reproducible, transparent and tested against known examples.

### v0.9 - Inventory and Supplier Intelligence

Status: complete locally 2026-12-10, 18 of 18 items. Not pushed yet.

Inventory dashboard, stock synchronization, stock movement history, inventory velocity, days of inventory, stockout detection, overstock detection, reorder recommendations, inventory discrepancy alerts. Supplier profiles, catalogs, price history, availability monitoring, shipping estimate tracking, supplier comparison, reliability scoring, price change alerts, alternative supplier suggestions.

Acceptance: inventory and supplier information can be monitored with reliable historical records.

## Phase 4: AI Workforce

### v1.0 - AI Agent Infrastructure

Status: done, 2026-12-10 (17 of 17 items).

LangGraph integration, agent registry, agent configuration system, agent execution engine, shared state, business context retrieval, structured AI outputs, tool registry, model routing, token tracking, agent timeouts, retries, execution persistence, agent tracing, human approval interrupts, failure recovery, agent test framework.

Acceptance: multiple agents can execute persistent, traceable workflows using shared business context.

### v1.0.1 - Product Research Agent

Status: done, 2026-12-10 (12 of 12 items).

Product discovery workflow, trend analysis, demand analysis, competition analysis, supplier matching, profitability integration, risk evaluation, explainable ranking, research history, research reports, product watchlists, scheduled research.

Acceptance: the agent can independently discover and evaluate opportunities using available evidence.

### v1.0.2 - Competitor Intelligence Agent

Status: done, 2026-12-10 (9 of 9 items; review monitoring records review data as unavailable because no provider returns it).

Competitor tracking configuration, competitor product mapping, price monitoring, listing comparison, availability monitoring, review monitoring where supported, competitor change detection, competitive alerts, historical reports.

Acceptance: a seller receives useful competitor intelligence from permitted data sources.

### v1.0.3 - Listing Optimization Agent

Status: done, 2026-12-10 (11 of 11 items; authorized publishing integration exists as adapter methods and approval, but no adapter supports publishing yet, so approved attempts are recorded as not supported).

Listing quality analyzer, title optimizer, description generator, keyword suggestions, product attribute analysis, listing completeness score, marketplace specific optimization, before and after comparison, draft management, approval workflow, authorized publishing integration.

Acceptance: the agent can prepare and safely publish approved listing improvements.

### v1.0.4 - Customer Support Agent

Status: partial, 2026-12-10 (10 of 11 items). Customer message synchronization is NOT done: no adapter supports syncing customer messages and no message sync type exists. The agent works on stored conversations only.

Customer message synchronization, message classification, customer context retrieval, order information retrieval, response generation, response templates, conversation history, escalation workflow, human approval, authorized message sending, customer support analytics.

Acceptance: the agent can handle supported routine inquiries with escalation for sensitive cases.

### v1.0.5 - Order Operations Agent

Status: done, 2026-12-10 (12 of 12 items; marketplace cancellation and refund actions are not executed by any adapter).

Order monitoring, payment issue detection, fulfillment monitoring, tracking validation, late shipment detection, supplier stock issue detection, cancellation request detection, order exception classification, resolution recommendations, approval workflow, authorized action execution, resolution verification.

Acceptance: the agent can detect and coordinate resolution of order exceptions.

## Phase 5: Autonomous Operations

### v1.1 - Automation and Decision Engine

Status: done, 2026-12-11 (16 of 16 items).

Shared decision engine, business rule engine, trigger based workflows, scheduled workflows, event driven workflows, agent collaboration, cross agent task delegation, decision confidence, financial impact estimation, risk evaluation, policy enforcement, human approval center, execution history, execution verification, emergency stop, automation configuration. Example automation: supplier price increase, profit recalculation, competitor price check, decision, seller recommendation, authorized execution, verification.

Acceptance: multiple agents can collaborate to resolve real business situations through controlled workflows.

### v1.1.1 - Autonomous Inventory Operations

Status: done, 2026-12-11 (8 of 8 items).

Stock threshold triggers, reorder forecasting, supplier comparison, purchase recommendation, purchase request generation, spending limit enforcement, approval based ordering, purchase status monitoring.

### v1.1.2 - Autonomous Listing Operations

Status: done, 2026-12-11 (7 of 7 items).

Scheduled listing analysis, listing quality monitoring, competitor price comparison, listing change recommendations, approval based listing updates, change verification, rollback or recovery workflows where supported.

## Phase 6: SaaS Business Engine

### v1.2 - Subscription and Billing

Status: complete locally, 2026-12-11, 18 of 18 items. Not pushed yet. Stripe test mode only with a stub provider when no key is configured; no prices set, so invoices total zero and no charge is recorded. Live test-mode verification BLOCKED: no Stripe test key exists (Aqib-only).

Subscription architecture, Stripe integration, Starter, Growth, Professional, and Enterprise plans, subscription upgrades, downgrades, cancellation, payment failure handling, usage metering, agent execution limits, store limits, product monitoring limits, usage dashboard, billing history, invoices, subscription enforcement.

Acceptance: customers can purchase, manage and cancel subscriptions without manual intervention.

### v1.2.1 - Notification and Reporting System

Status: complete locally, 2026-12-11, 10 of 10 items. Not pushed yet. Email goes through the dev outbox in development; no real mailer exists. Delivery tracking and notification history built as part of the system; report scheduling through Celery tasks with CSV export.

In app notifications, email notifications, critical alerts, daily summaries, weekly reports, profit reports, inventory reports, agent activity reports, automation reports, notification preferences.

### v1.2.2 - Analytics Dashboard

Status: complete locally, 2026-12-11, 10 of 10 items. Not pushed yet. All figures from stored data only; unavailable sections are marked as such, never invented.

Store performance overview, product performance, profit analytics, inventory analytics, supplier analytics, competitor analytics, order exception analytics, customer support analytics, agent productivity, financial impact reporting.

Acceptance: sellers can understand what their AI workforce has done and the measurable value it has delivered.

## Phase 7: Beta and Commercial Launch

### v1.3 - Closed Beta

Status: partial, 2026-12-11, 1 of 13 items. Support documentation is done (docs/support and /help). The other 12 items are Aqib only: real sellers, real stores, real accounts, real validation.

Recruit initial beta sellers, onboard real stores, connect real marketplace accounts, verify real synchronization, validate agent decisions, validate approval workflows, monitor AI execution costs, measure task success rates, collect customer feedback, identify operational failures, fix critical issues, validate subscription willingness, prepare support documentation (done).

Acceptance: real sellers can use the platform for real business operations with measurable value. Not met: no real seller exists yet.

### v1.3.1 - Public Launch

Status: partial, 2026-12-11, 11 of 18 items. Done in code and docs: monitoring, error alerting, terms of service (draft), privacy policy (draft), data processing disclosures (draft), product documentation, landing page, demo environment, pricing page, onboarding workflow, customer support workflow. Still open, Aqib only: production deployment, domain configuration, SSL configuration, production database, backups, billing verification, launch announcement.

Production deployment, domain configuration, SSL configuration, production database, backups, monitoring (code done, no live provider connected), error alerting (code done, no live provider connected), billing verification, terms of service (draft, lawyer review required), privacy policy (draft, lawyer review required), data processing disclosures (draft, lawyer review required), product documentation (done), landing page (done), demo environment (done), pricing page (done), onboarding workflow (done), customer support workflow (done), launch announcement.

Acceptance: a new customer can discover, register, connect a store, subscribe and use the product. Not met: no production deployment, no real store connection, and no live billing exist yet.

## Phase 8: Advanced Intelligence

### v1.4 - Advanced Agent Workforce

Status: complete locally, 2026-12-11, 13 of 13 items. Forecasting is transparent statistics only (moving average, linear trend, seasonal naive), with method, inputs, interval and confidence stored on every forecast. Sentiment is a deterministic lexicon score from stored reviews and messages. Planning is a layer over the Phase 5 workflows, not a new orchestration engine. Performance and optimization measure stored executions only.

Advanced product demand forecasting, advanced trend detection, product opportunity alerts, supplier risk prediction, advanced inventory forecasting, customer sentiment analysis, return pattern detection, advanced competitor intelligence, cross marketplace analytics, multi agent planning, agent performance evaluation, workflow optimization, advanced reporting.

### v1.4.1 - Dropshipping Intelligence

Status: complete locally, 2026-12-11, 10 of 10 items. Monitoring runs on stored supplier history and CSV data only; there is no live supplier API. Switching is approval based and follows the Phase 5 switch path.

Product to supplier matching, supplier stock monitoring, supplier price monitoring, shipping time monitoring, order fulfillment monitoring, supplier reliability scoring, alternative supplier discovery, profit impact analysis, supplier failure alerts, approval based supplier switching.

Acceptance: dropshipping sellers can monitor product, supplier and fulfillment risks from one platform. Met in code against stored data; no live supplier connection exists to monitor in production.

## Phase 9: Enterprise Readiness

### v1.5 - Production Scale and Enterprise

Status: partial by design, 2026-12-11, 32 of 34 items. Reliability 9 of 9, security 8 of 8, enterprise 8 of 8, final release 7 of 9. Done in code, tests, and docs: local load and stress tests (700 requests, 0 errors, no breaking point to concurrency 80, single-node VM only), 8 database indexes, queue and worker scaling configuration, AI cost budgets with enforcement, local backup and restore tests (SQLite and live PostgreSQL 16, counts match), security self-audit (14 checks, 14 passed, not a penetration test), tenant isolation, OAuth, permission, and API security audits, dependency audit (pip-audit: 10 advisories; npm audit blocked by the VM network policy, OSV fallback query found 33 advisory hits including 25 in Next.js 14.2.35), data retention and verified deletion, teams, custom roles, organization settings, advanced audit reports, enterprise usage limits, integration management, advanced billing, support workflows, and the final production-readiness review. Not done: "No unresolved critical security issues" (10 advisories remain) and "Production monitoring operational" (no live monitoring provider is connected). The final production-readiness review is complete and its verdict is NO-GO: all 14 GO conditions are open, all Aqib-only.

Reliability: load testing, stress testing, database optimization, queue optimization, background worker scaling, API performance optimization, AI cost optimization, recovery testing, backup restoration testing.

Security: security audit (self-audit, not a penetration test), tenant isolation audit, OAuth security audit, permission audit, API security testing, dependency vulnerability audit, data retention policies, data deletion verification.

Enterprise: team management, advanced role permissions, organization settings, advanced audit reports, enterprise usage limits, integration management, advanced billing, support workflows.

Final release: all critical tests passing, no unresolved critical security issues (not done: 10 advisories remain), production monitoring operational (not done: no live provider), documentation complete, recovery procedures documented, marketplace integration limitations documented, customer onboarding tested, billing tested, final production readiness review (complete, verdict NO-GO).

Acceptance: SellerPilot AI is a reliable, commercially usable multi tenant ecommerce operations platform. Not met: the final review verdict is NO-GO. The platform is reliable in local tests and has enterprise features in code, but it has no live marketplace connection, no live LLM, no live billing, no production host, no live monitoring, no lawyer review, and no real customers, so it is not commercially usable yet.

## Final project completion criteria

The project is not complete just because all screens exist. The final product must demonstrate: real marketplace connections, real business data synchronization, eight functioning agents, shared agent context, persistent agent workflows, real supplier monitoring through supported sources, accurate deterministic profit calculations, controlled execution permissions, human approval workflows, verified action results, subscription billing, usage metering, multi tenant security, monitoring and error recovery, real customer usage, documented production deployment.
