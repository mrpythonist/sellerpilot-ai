# 0010 - Stripe test-mode billing

Date: 2026-12-10
Status: Accepted
Version: v1.2

## Context

Phase 6 adds subscription and billing. Plan prices are not set yet, and no real Stripe keys exist. The billing code must be buildable and testable now without ever recording a live charge or inventing a price.

## Decision

- Billing runs in Stripe test mode only. The client factory refuses a live secret key (`sk_live_...`) outright and refuses any non-test mode setting. A test key returns the real Stripe SDK client (stripe-python 17.1.0, `StripeClient.v1` services).
- With no key configured, a clearly marked stub provider records the same references locally: `stub_cus_...`, `stub_sub_...`, `stub_in_...`, `stub_pi_...`. The stub simulates the documented Stripe test card behaviour: `pm_card_chargeDeclined` (and the other declined test methods) fails with `card_declined`; other `pm_card_*` test methods succeed. No money ever moves.
- Plans stay configurable limits only, as seeded by migration 0001. No prices and no Stripe price ids exist, so an invoice totals zero minor units and is recorded paid for zero due, with lines showing the plan and the metered usage. The real SDK client cannot create a subscription without a configured Stripe price id: it raises instead of inventing a price. That path is therefore blocked until Aqib supplies prices and price ids.
- An organization with no subscription row is treated as the starter plan for enforcement. Upgrades apply at once; downgrades are scheduled for the end of the current period (`pending_plan_id`, `pending_plan_effective_at`) and applied by a Celery task. A read never persists the downgrade: the effective plan is computed, and the task persists it.
- Usage metering counts real stored usage: stores, monitored products, agent runs, AI tokens (stub counts, labelled as such), workflow runs, and orders created this month. Storage is reported unavailable because no per-organization storage accounting exists yet.
- Enforcement refuses the action with 403 when a plan limit is reached: store creation, product creation, agent run start, workflow start. The duplicate check runs before the limit check, so a duplicate store still returns 409. Order sync never drops synced data; an orders overage only creates a usage-limit notification.
- Every billing action is persistent and auditable: subscription rows, invoices, payment attempts (successful and failed), usage records, and audit log rows. Only a test payment method token is stored, never card details.
- Webhooks: the real provider verifies the Stripe signature against the webhook secret. The stub provider accepts only unsigned JSON events outside production and refuses stub events in production. Handled events: `invoice.payment_failed` (subscription to past_due, failed attempt stored, critical notification), `customer.subscription.deleted`, `customer.subscription.updated`. Unknown events are ignored, not treated as errors.
- Email notifications reuse the existing dev outbox in development; no real email is sent. A delivery is marked delivered only when the channel actually accepted the message.

## Consequences

- No live Stripe call has been made from this codebase. Live test-mode verification is BLOCKED until Aqib supplies a Stripe test key, and live billing is BLOCKED until prices and price ids exist. Both are Aqib-only.
- The stub provider makes the full billing flow testable end to end (subscribe, meter, hit a limit, invoice, fail a payment) without any external account.
- Invoices of zero are honest records of "no price set", not charges. They must not be presented to a seller as a bill for money owed.
- The scheduled downgrade task and the report tasks need Celery Beat wiring in deployment; the code only defines the tasks.
