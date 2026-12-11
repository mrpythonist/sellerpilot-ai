# SellerPilot AI v1.5 security self-audit

Date: 2026-12-11
Auditor: build agent (code and tests only)
Type: **self-audit. This is not a penetration test.** No external
tester has reviewed the code, no attack was attempted against a
running deployment (none exists), and this document must never be
described as a penetration test or a security certification.

## Method

- `scripts/security_audit.py` was run against the app in-process
  with a fresh SQLite database: 14 checks, 14 passed, 0 failed.
- The Phase 9 pytest suite covers tenant isolation on the new
  enterprise tables, the permission audit, the OAuth state checks,
  and the API security controls.
- `pip-audit` was run against the backend dependencies. `npm audit`
  could not run: the registry audit endpoint is blocked by the VM
  network policy (403 policy_denied). That is recorded, not worked
  around.

## Checks that passed (14)

| Check | Result |
| --- | --- |
| Security headers (nosniff, DENY frame options, response time header) | Passed |
| Authentication required, no token | 401 |
| Authentication required, bad token | 401 |
| Tenant isolation, enterprise teams (outsider) | 404 |
| Tenant isolation, readiness (outsider) | 404 |
| Login rate limiting (5 failures, then 429) | 429 on the 6th and 7th attempts |
| Oversized request body rejected | 413 over 1 MB |
| OAuth state valid | Accepted |
| OAuth state tampered | Rejected |
| OAuth state wrong provider | Rejected |
| OAuth state expired | Rejected |
| OAuth state garbage | Rejected |
| Token encryption key configured | Set |
| No live keys in source (sk_live, rk_live, AKIA, xoxb patterns) | None found |

## Tenant isolation audit

Tenant isolation is enforced the same way on the new enterprise
tables as on every other table: every query is scoped by
`organization_id` taken from the authenticated session and
membership, a caller outside the organization gets 404, and
PostgreSQL row level security is enabled on all 12 new tables in
migration 0009. Tests prove cross-tenant reads return 404 for
teams, custom roles, settings, audit reports, readiness, AI cost
budgets, and integration settings. The audit did not find a
tenant isolation failure.

## OAuth security audit

OAuth state is a signed payload, not a database row: it binds the
provider, organization, and store, carries a nonce, and expires
after 15 minutes. Verification checks the HMAC signature, the
provider, the expiry, and the presence of organization and store
ids. A state that fails any check is rejected. The audit verified
all five rejection cases above. What the audit did not verify: a
real OAuth flow against a real provider, because no OAuth app
credentials exist. `provider_configured` returns false for Shopify,
eBay, and Amazon until Aqib configures them.

## Permission audit

Permissions are per agent, store, and action, with the most
restrictive setting applying, and the emergency stop blocks every
agent action until released. The v1.5 audit adds the granular
permission keys: each built-in role grants a fixed set, a custom
role adds keys on top, and owner-only keys (`data.delete`) are
stripped from non-owners even when a custom role grants them. Tests
prove the strip, prove a viewer cannot create a team or assign a
support request, and prove the effective-permissions endpoint
returns the union. The audit did not find a permission escalation.

## API security testing

- Bearer JWT on every protected endpoint: 401 for missing or
  invalid tokens, 403 for insufficient role, 404 (not 403) for a
  resource outside the caller's organization, so the response does
  not reveal whether the resource exists.
- Request body limit 1 MB, enforced in middleware, returning 413.
- Login rate limiting: 5 failures in 15 minutes per email and IP,
  then 429. The limiter is in memory; a restart resets it, and two
  processes do not share it. A Redis-backed limiter is the
  production follow-up.
- Security headers on every response, plus `x-correlation-id` and,
  new in v1.5, `x-response-time-ms`.
- No passwords, tokens, or secrets are logged. Structured logs
  carry timestamp, level, service, correlation id, and message.

## Dependency vulnerability audit

`pip-audit` run 2026-12-11 against the pinned backend
dependencies: **10 advisories**. No advisory is hidden, and zero
vulnerabilities are not claimed.

| Package | Version | Advisory | Fix |
| --- | --- | --- | --- |
| langgraph | 0.6.7 | PYSEC-2026-83 | 1.0.10rc1 |
| langgraph-checkpoint | 2.1.2 | PYSEC-2026-1527 | 3.0.0 |
| langgraph-checkpoint | 2.1.2 | PYSEC-2026-2573 | 4.1.1 |
| langgraph-checkpoint | 2.1.2 | PYSEC-2026-2574 | 4.0.0 |
| langgraph-sdk | 0.2.15 | PYSEC-2026-2575 | 0.3.15 |
| langgraph-sdk | 0.2.15 | PYSEC-2026-4240 | 0.4.4 |
| orjson | 3.13.0 | PYSEC-2026-4403 | none published |
| orjson | 3.13.0 | PYSEC-2026-4404 | none published |
| orjson | 3.13.0 | PYSEC-2026-4405 | none published |
| orjson | 3.13.0 | PYSEC-2026-4406 | none published |

The 6 langgraph advisories are carried from Phase 4. Their fixes
need langgraph 1.x (a release candidate) and matching checkpoint
and SDK majors, so the upgrade is still not done: it is a major
version change, and the agent graphs are the core of the product.
The 4 orjson advisories are new in this audit. They concern
`orjson.loads` key-cache collisions (PYSEC-2026-4403, which can
assign a value to the wrong field and bypass field-level checks),
`orjson.dumps` buffer handling (PYSEC-2026-4404, PYSEC-2026-4406),
and `orjson.loads` on a released memoryview (PYSEC-2026-4405). No
fix version is published for any of them, so there is nothing to
upgrade to yet. orjson reaches the code through FastAPI and
LangGraph dependencies, not through a direct import in the app.

`npm audit` did not run. The registry audit endpoint returned 403
policy_denied from the VM network policy. The frontend dependency
vulnerabilities are therefore unknown, and that is recorded here
instead of claimed as clean.

## Findings (no critical issue found in the self-audit)

1. **10 dependency advisories remain**, listed above. None was
   found to be actively exploitable through the app's own code, but
   that is an assessment of the code paths, not a proof.
2. **In-memory checkpointer and rate limiting remain.** A process
   restart loses LangGraph checkpoints and login rate-limit state.
   The persistent checkpointer is an open GO condition.
3. **Tokens in localStorage.** The frontend stores the access and
   refresh tokens in localStorage (pre-existing, all phases). An
   XSS vulnerability would expose them. Moving to httpOnly cookies
   is a future change, not a v1.5 item.
4. **Test secret key is short.** The key used in tests is 30 bytes
   and triggers an insecure-key warning. Production requires a long
   random `SECRET_KEY`; the test value must never be used there.

## What this audit does not cover

- No penetration test, no external review, no fuzzing, no review
  of the hosting environment (none exists).
- No live OAuth flow, no live Stripe flow, no live marketplace
  call, because no live account exists.
- No review of the legal documents beyond noting they are drafts
  requiring lawyer review.
