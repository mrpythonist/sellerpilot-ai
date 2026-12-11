# 0011. Phase 7 is partial by design

Date: 2026-12-11

## Decision

Phase 7 (v1.3 Closed Beta, v1.3.1 Public Launch) is delivered partial. Most of its checklist
items need the real world and are Aqib-only, so they stay unticked with a dated note. Only the
items that are genuinely buildable in code and docs are built and ticked, and only with
evidence.

## What was built and ticked

- Support documentation (docs/support, in-app `/help`).
- Product documentation (docs/product).
- Landing page (`/`), honest about beta preparation status, no customers or metrics claimed.
- Pricing page (`/pricing`) from the public plans endpoint, prices null and marked not set.
- Demo environment (`/demo`) with static sample data, a visible banner, and an exit link.
  Demo data never enters an organization's tables.
- Onboarding workflow (backend progress + `/onboarding`), where each step completes only
  when the stored record behind it exists.
- Customer support workflow (backend requests and replies + `/support`), with refund,
  dispute, and legal cases escalated at once.
- Monitoring code: a metrics endpoint from stored rows, structured health checks, and an
  error tracking hook whose provider is configurable and empty by default.
- Error alerting code: alert rules evaluated against stored data, notified through the
  notification engine.
- Terms of service, privacy policy, and data processing disclosures as DRAFT documents, in
  docs/legal and on `/terms`, `/privacy`, `/data-processing`, each headed DRAFT and requiring
  lawyer review.

## What stays unticked and why

- Recruit beta sellers, onboard real stores, connect real marketplace accounts, verify real
  synchronization, collect customer feedback, validate subscription willingness: no real
  sellers, stores, or accounts exist.
- Validate agent decisions, validate approval workflows, monitor AI execution costs, measure
  task success rates, identify operational failures, fix critical issues: the beta-readiness
  report measures stub runs only. Real validation needs real sellers, so these stay unticked
  even though the report tooling exists.
- Production deployment, domain, SSL, production database, backups, billing verification,
  launch announcement: no host, domain, database, backup, live Stripe key, or announcement
  exists. The deployment runbook documents the steps; it is not a deployment.
- Monitoring and error alerting are ticked for the code, with the explicit note that no live
  provider is connected. The production readiness checklist keeps the provider items open.

## Supporting tooling

- The beta-readiness report (`POST /api/v1/launch/beta-readiness/run`) computes agent run
  outcomes, decision confidence, approval outcomes, stub token totals, and operational
  failures from stored data, with rates null when no data exists and a verdict of
  `not_ready_for_beta` while the open gaps remain. It is a measurement tool, not a launch
  approval.
- The notification type check constraint was widened in migration 0007 to allow
  `alert_rule`, because alert rules notify through the notification engine and the v1.2.1
  constraint did not allow that type. The widening follows the migration 0003 batch pattern.
