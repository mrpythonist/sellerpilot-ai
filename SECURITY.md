# SellerPilot AI Security

Version: 0.9
Status: Security model, with the v0.2 to v0.9 controls implemented: Argon2id passwords, JWT access and rotating refresh tokens, hashed email and reset tokens, rate limited login, security middleware, tenant isolation, role checks, audit logging, and the Phase 3 product, profit, inventory, and supplier endpoints with their role checks and upload limits. This document is not a penetration test, a security audit, or a claim that the product is secure.

## 1. Principles

- Multi tenant data isolation is a core requirement, not a later addition.
- Least privilege: a user, an agent, and a service get only the access they need.
- No secret is stored in plain text, logged, or returned in an API response.
- Every controlled action is checked, logged, and verifiable.
- Security failures are recorded and reported, not hidden.

## 2. Multi-tenant isolation

- The tenant is the organization. Every business table has an `organization_id`.
- Every business query includes `organization_id`. A query without it is a bug.
- The organization is taken from the authenticated session and membership, not from a client supplied id.
- Store ownership is checked on every store operation.
- Tenant isolation tests are required in v0.3. They create two organizations and try to read, update, and delete the other organization's records, including through list, search, and direct id access. Every attempt must fail with an authorization error and no data leak.
- PostgreSQL row level security is planned as defence in depth in v0.3, in addition to application level checks. It is not the primary control and is not relied on alone.

## 3. Authentication and sessions

- Registration requires email verification. Login requires email and password.
- Passwords are hashed with Argon2id. Plain passwords are never stored, logged, or sent in an API response.
- Password rules: minimum length 12 characters, checked against a list of common passwords in v0.3. Passwords are not forced to change on a schedule.
- Sessions use short lived JWT access tokens and rotating refresh tokens. Refresh tokens are stored hashed and can be revoked on logout, password change, and account compromise.
- Access tokens expire in 15 minutes. Refresh tokens expire in 30 days, or sooner if revoked.
- Failed login attempts are rate limited per email and per IP. After repeated failures, login is delayed and the attempts are logged. Lockout is time based, not permanent.
- Email verification and password recovery tokens are single use, time limited, and stored hashed.
- Multi factor authentication is not in the MVP. It is recorded as a later addition for v1.5, not as a v0.1 claim.

## 4. Authorization

- Roles: owner, admin, manager, operator, viewer. See ARCHITECTURE.md section 7.2.
- Role checks are enforced in the API. Frontend hiding is not a security control.
- Agent permissions are separate from user roles. An agent cannot do what its permission level does not allow, even if the user who started it has a higher role.
- Permission levels: Observe, Recommend, Draft, Approve, Execute. The most restrictive setting for agent, store, and action applies.
- Spending limits are enforced before execution. An action over its limit requires approval, even if the agent has Execute permission. Workflow actions are re-checked at execution time, so a limit or an emergency stop set after approval still blocks the action. Built in v1.1.
- Approval is required by default for listing publish, customer message send, refund, cancellation, purchase, price change, and supplier switch.
- Automation settings: the auto-execute limit defaults to zero minor units, so no workflow action executes without a human approval. Raising the limit never bypasses the permission engine or the emergency stop. Built in v1.1.
- Emergency stop: an owner or admin can stop all agent execution for an organization immediately. The stop is audit logged. Restarting requires an owner or admin action.
- Revocation: permissions, refresh tokens, marketplace tokens, and store connections can be revoked at any time. Revocation takes effect for new work immediately and cancels queued work for that store or agent.

## 5. Credentials and secrets

- Marketplace OAuth tokens are stored encrypted with AES-256-GCM, built in v0.4. The encryption key comes from `TOKEN_ENCRYPTION_KEY` in the environment and moves to a managed secret store in production. A placeholder or missing key fails loudly when encryption is used. Tokens are tenant scoped, stored in `store_credentials`, and never returned in API responses.
- OAuth state tokens are HMAC-signed and stateless, with a 15 minute expiry, bound to provider, organization, and store. Built in v0.4.
- Stripe keys, LLM provider keys, email provider keys, and database passwords are stored in environment variables or a managed secret store. They are never committed to the repository.
- `.env` files are never committed. `.env.example` contains placeholder values only.
- Secrets are never logged, never returned in API responses, and never included in error messages.
- Token refresh failures mark the connection as needing reconnection. A failed refresh does not keep retrying forever. Built in v0.4 and v0.5: eBay and Amazon refresh through their token endpoints; Shopify offline tokens do not expire, so refresh raises a needs-reconnection error.
- On store disconnect, stored tokens are deleted and the provider revoke endpoint is called where one exists. Shopify has no REST revoke endpoint, so local credential deletion is the guarantee. Built in v0.5.
- Webhook signatures are verified before processing: Shopify HMAC and eBay challenge-response, built in v0.5. Payloads that fail verification are never stored. Amazon SP-API does not support webhooks, so its webhook endpoint returns 404. Built in v0.6.

## 6. API security

- All API traffic uses HTTPS in production. HTTP is allowed only in local development.
- Input validation uses Pydantic schemas on every endpoint. Unknown fields are rejected or ignored, decided per endpoint in v0.2 and recorded in API.md.
- Output is typed. No internal fields, such as password hashes, token values, or internal ids that are not part of the contract, are returned.
- SQL injection is prevented by using SQLAlchemy with bound parameters. Raw SQL, where unavoidable, uses bound parameters only.
- Cross site scripting is prevented by the frontend framework's escaping and by a content security policy in production.
- Cross site request forgery: the API uses Bearer tokens, not cookies, for authentication, so cookie based CSRF does not apply to API calls. Any cookie based session added later must include CSRF protection.
- Rate limiting is per organization and per user. Exceeding a limit returns `429`.
- Request size limits apply to JSON bodies and to CSV uploads. Uploads are validated by type, size, and row count.
- Product image uploads are limited to 5 MB and to PNG, JPG, and WebP file extensions. The uploaded bytes are hashed, not stored: only the file name, average hash, and content hash are recorded. Image URLs must start with http:// or https://. CSV imports are limited to 5,000 rows and 1 MB, with per-row validation. Built in v0.7.
- Phase 3 endpoints enforce roles in the API: product create, update, delete, and variant creation need manager or above; research runs, alert resolution, alert recompute, reorder requests, and reliability refresh need operator or above. Product, research, profit, and inventory reads are tenant scoped by organization id, and cross tenant access returns 404. Built in v0.7 to v0.9.
- Webhook endpoints verify signatures before processing. Unverified webhooks are rejected and logged.
- Stripe webhooks verify the Stripe signature before processing, built in v1.2 for the real provider. With no key configured, the stub provider accepts only unsigned JSON events outside production, and the endpoint refuses stub events in production. Live Stripe keys are refused by the billing client, so billing runs in test mode only.
- Subscription enforcement is real, built in v1.2: store creation, product creation, agent run start, and workflow start are refused with 403 when the plan limit is reached, based on stored usage against the stored plan limits. Order sync never drops synced data; an orders overage only creates a usage-limit notification.
- Billing data is tenant isolated and auditable, built in v1.2: subscriptions, invoices, payment attempts, and usage records are organization scoped with row level security in PostgreSQL, and every subscription change, invoice, payment attempt, failure, and cancellation is written to the audit log. Only a test payment method token is stored, never card details.
- Error responses use stable codes and human readable messages. No stack trace, no database error, and no secret is returned to the client.

## 7. Data protection

- Personal data is collected only where the product needs it: user account data, organization data, store data from marketplaces, customer data from marketplaces where authorised, and supplier data.
- Buyer PII from Amazon requires Amazon approval and is restricted. The product does not assume PII access.
- Data is stored in PostgreSQL with encryption at rest where the host provides it. Backups are encrypted where the host provides it.
- Data export: a seller can export their organization data in v1.5. Export includes products, orders, and records the seller owns, in a documented format.
- Data deletion: a seller can request deletion of their account and organization data in v1.5. Deletion is audit logged. Business records needed for billing and audit are retained for the period required by law and by the data retention policy below, then deleted.
- Data retention: audit logs are retained for 2 years. Sync logs are retained for 90 days. Agent run traces are retained for 1 year. Usage records are retained for the billing period plus 2 years. These periods are defaults and are reviewed before public launch.
- No sensitive customer or seller information is exposed across tenants. List, search, and error responses are checked for cross tenant leakage in tests.

## 8. Audit trails

- Audit logs are append only. They record organization id, user id, agent id where relevant, action, resource type, resource id, result, details, and IP address.
- Audit logs are not editable through the API. No endpoint deletes or changes an audit log.
- Audited actions include: login, logout, permission change, approval granted, approval rejected, action executed, emergency stop activated and released, store connected and disconnected, token revoked, subscription changed, and data export or deletion request.
- Automation actions are audit logged: workflow started, supplier switch, purchase order ordered, purchase order received, purchase order cancelled, and listing publish attempt. Built in v1.1.
- Audit logs are stored in PostgreSQL and are included in backups.

## 9. Background jobs and idempotency

- Every job has an idempotency key. A retry with the same key returns the stored result instead of repeating the action. Built in v0.4: sync starts accept an `Idempotency-Key` header backed by the `idempotency_keys` table with a 24 hour expiry, and sync upserts never duplicate on re-run.
- Jobs are safe to retry. They check stored state before acting.
- Failed jobs that exhaust retries go to the dead letter queue with the error, inputs, and retry history. They are inspected, not silently dropped. Dead letter queue handling is not built yet.
- Agent runs that fail are recorded with the error and the last good state. A failed run cannot be marked complete without a successful verified run. Agents are built in v1.0; see docs/decisions/0008-agent-orchestration.md.

## 10. Dependencies and supply chain

- Dependencies are pinned in lock files from v0.2 onward.
- Dependency security checks run in CI from v0.2 onward. A known critical vulnerability in a dependency blocks a release until it is fixed or a documented exception is recorded.
- No dependency is added without a reason and a check that it is maintained.
- The frontend and backend use only packages from the official registries for their language, unless a documented exception is recorded.

## 11. Infrastructure security

- Production runs on AWS ready infrastructure, with the database in a private network, no public database port, and access only from the application and worker hosts.
- Secrets are stored in a managed secret store in production, not in environment files on disk.
- Backups are daily in production, with point in time recovery where the host supports it. Backup restoration is tested in v1.5: `scripts/backup_restore_test.py` restored a SQLite backup and a live PostgreSQL 16 `pg_dump` backup with row counts matching exactly. No production backup exists; the test is local only.
- Monitoring and error alerting code exists in v1.3.1: a metrics endpoint from stored rows, structured health checks, an error tracking hook whose provider is configurable and empty by default, and alert rules evaluated against stored data and notified through the notification engine. No live monitoring or alerting provider is connected yet; wiring one is an Aqib only deployment step. Production monitoring is therefore not operational in v1.5, and the checklist item stays unticked. Critical alerts cover failed syncs, failed agent runs, token refresh failures, and billing failures. (An earlier draft also listed dead letter queue growth; there is no working dead letter queue in v1.5, so no such alert exists.)
- Domain and SSL configuration, including TLS certificates, are Aqib only steps in v1.3.1.
- Advanced intelligence in v1.4 and v1.4.1 adds no new trust boundary: forecasts, alerts, risk scores, sentiment, plans, and switch requests are computed from stored organization data only, are scoped by organization_id like every other business record, and have row level security on their five tables in PostgreSQL. A supplier switch is a state change: it needs a persistent Decision and Approval, the permission check runs again at execution time, and the supplier intelligence agent's default permission is Recommend, so a switch needs the seller to grant Execute first. Optimization suggestions never change a rule, a workflow, or a permission. Forecasting code computes statistics only; it never calls an external model, so no new credential or network egress is introduced.
- Enterprise features in v1.5 add no new trust boundary: teams, custom roles, settings, audit reports, usage overrides, integration settings, billing profiles, SLA policies, export requests, and readiness reviews are tenant scoped by organization_id with row level security on all 12 tables in PostgreSQL. A custom role can only add granular keys, never remove a built-in role key and never grant owner-only keys to a non-owner. Data deletion is owner-only, needs an export first and a typed DELETE confirmation, and is verified by a test that checks every tenant table is empty afterwards. Retention deletes log rows only, never business records.

## 12. Threats and handling

Threats considered in this design:

- Cross tenant data access through a missing organization filter. Handling: organization id on every query, permission checks in the API, isolation tests in v0.3, row level security as defence in depth.
- Stolen or leaked marketplace token. Handling: encrypted storage, refresh, revocation on disconnect, audit log, and notification to the seller.
- Stolen user credentials. Handling: Argon2id hashing, rate limiting, refresh token revocation, and audit log.
- Agent executing an unauthorised action. Handling: permission checks before execution, approval workflow, spending limits, emergency stop, idempotency, and verification.
- Marketplace webhook forgery. Handling: signature verification before processing, raw storage, and deduplication.
- LLM prompt injection through marketplace data. Handling: tool calls are typed and validated, agent outputs are validated against schemas, profit is deterministic and never comes from a language model, and no marketplace data is executed as code.
- Fake data shown as real. Handling: dashboard metrics from stored data only, unavailable data marked unavailable, decision records with sources.

## 13. Security testing

- Authentication tests and tenant isolation tests are required in v0.3.
- API security testing is required in v1.5, covering auth, roles, permissions, rate limiting, and input validation.
- Tenant isolation audit, OAuth security audit, permission audit, and dependency vulnerability audit are required in v1.5.
- v1.5 results, recorded in `docs/security/self-audit-1.5.md`: the self-audit script ran 14 checks with 14 passing (security headers, auth required, tenant isolation on enterprise tables, login rate limiting, oversized body rejection, five OAuth state cases, token encryption key configured, no live keys in source). The Phase 9 test suite covers the same controls plus the permission audit and the deletion verification. `pip-audit` found 10 advisories (6 langgraph carried from Phase 4, 4 orjson with no fix published); `npm audit` could not run because the registry audit endpoint is blocked by the VM network policy. No critical issue was found in the app's own code by the self-audit, but the 10 advisories are unresolved, so the checklist item "No unresolved critical security issues" stays unticked.
- This document is not a penetration test. A penetration test, if commissioned, is an Aqib only step and its results are recorded separately. No penetration test is claimed in v0.1.

## 14. Disclosure

- Security issues should be reported to the repository owner through a private channel, not through a public issue. The contact address and process are added in v0.2 when the repository has a maintainer contact.
- A reported issue is acknowledged, investigated, fixed, and disclosed to affected sellers where their data is involved. The timeline is recorded in the changelog.
- Do not publish a security issue publicly before a fix is available, unless the owner has agreed to the disclosure.

## 15. What is not in v0.1

The v0.2 and v0.3 controls in sections 2, 3, 4, 6, 8, and 9 are implemented and tested. The v0.4 to v0.6 controls in sections 5 and 9 (OAuth token encryption, OAuth state signing, token refresh, webhook signature verification, disconnect revocation, idempotency keys) are implemented and tested with stub providers only, not against real marketplace accounts. The v0.7 to v0.9 controls in section 6 (product, research, profit, inventory, and supplier endpoint role checks, image upload and CSV limits, tenant scoped reads with cross tenant 404s) are implemented and tested against SQLite and live PostgreSQL. The v1.2 controls in section 6 (Stripe webhook signature verification for the real provider, live key refusal, subscription enforcement, tenant isolated billing records) are implemented and tested with the stub provider only; no live Stripe call has been made. Controls for later versions (data export and deletion) are not implemented yet. Audits are in v1.5. Do not treat this document as evidence that any later control exists.
