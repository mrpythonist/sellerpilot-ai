# Privacy Policy

> DRAFT: requires lawyer review before use. This document is not final, not reviewed by a
> lawyer, and not binding. It is written against what the product actually collects and stores
> today. Do not rely on it until a lawyer has reviewed it.

## 1. Data collected

- **Account data:** name, email address, hashed password (Argon2id), email verification and
  password reset tokens (stored hashed, single use, expiring).
- **Organization data:** organization name, members, roles, membership changes.
- **Store data:** provider, store identifiers, listings, products, inventory levels, orders,
  and supplier data synchronized or imported by the seller.
- **Agent data:** agent runs, decisions, approvals, tool calls, execution history, and audit
  logs.
- **Billing data:** subscription, invoices, payment attempts, usage records. No payment card
  data is stored; payments go through Stripe.

## 2. Data not collected

Buyer personally identifying information is never requested from the Amazon SP-API. No data is
collected by scraping, browser automation, or cookie extraction. No tracking pixels or
advertising identifiers are used.

## 3. How data is used

Data is used to operate the seller's own stores: research, listing optimization, inventory and
profit tracking, supplier monitoring, customer support drafts, and order operations. Data from
one organization is never shown to another; tenant isolation is enforced in the API and by row
level security in the database.

## 4. AI processing

Agent reasoning and draft text go through the configured language model provider. No language
model provider is configured today, so agents run on a deterministic stub provider and no
seller data leaves the system for model calls. Profit figures are never produced by a language
model.

## 5. Retention and deletion

Audit logs are append-only. A seller can request export or deletion of their organization's
data; deletion is an owner action and is recorded in the audit log. Backups, retention periods,
and the production region are open items on the production readiness checklist, not settled
facts.
