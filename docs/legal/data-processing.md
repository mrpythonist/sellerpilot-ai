# Data Processing Disclosures

> DRAFT: requires lawyer review before use. This document is not final, not reviewed by a
> lawyer, and not binding. It is written against what the product actually does today. Do not
> rely on it until a lawyer has reviewed it.

## 1. Roles

The seller is the controller of their store data. SellerPilot AI processes that data as a
processor, only to provide the service the seller configured, and only within the seller's own
organization.

## 2. Sub-processors

- **Marketplace APIs (eBay, Amazon SP-API, Shopify Admin API):** receive only the data needed
  for the operations the seller authorized. No live marketplace account is connected today.
- **Stripe:** processes payments in test mode only during development; no live Stripe key is
  configured. No card data is stored by SellerPilot AI.
- **Language model provider:** none configured today. No seller data is sent to a model
  provider; agents run on a deterministic stub provider.
- **Email provider:** none configured. Email uses a development outbox file; no real email is
  sent.
- **Error tracking provider:** none configured. Errors are recorded in structured logs only.

## 3. Security

Credentials are encrypted at rest with AES-256-GCM. Passwords use Argon2id hashing. Access
uses short-lived JWT access tokens and rotating refresh tokens stored hashed. Tenant isolation
is enforced in the API and by row level security in PostgreSQL. Audit logs record who did
what, when, and with what result.

## 4. Transfers and retention

No production host, region, or data residency is fixed yet; the production deployment,
database, and backups are open items on the production readiness checklist. Data is kept while
the organization exists and is deleted on the owner's request, with the deletion recorded in
the audit log.
