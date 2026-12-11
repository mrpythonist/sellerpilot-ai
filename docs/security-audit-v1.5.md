# SellerPilot AI v1.5 Security Self-Audit

Date: 2026-12-11. Scope: the whole SellerPilot AI codebase at v1.5
(Phase 9, final phase), backend `apps/api` and frontend `apps/web`.

**This is a structured self-audit in code and tests. It is not a
penetration test, and it must never be described as one.** No external
tester has reviewed the code. What was checked, what was found, and
what remains open are all recorded below, with the evidence for each
claim.

## What ran

| Check | Result |
|---|---|
| `scripts/security_audit.py` (before fixes) | 14/14 checks passed |
| `scripts/security_audit.py` (after fixes) | 14/14 checks passed |
| `pip-audit` against `apps/api/requirements.txt` + `requirements-dev.txt` | 10 known vulnerabilities in 4 packages (see §6) |
| `pip-audit` against the installed venv | Same 10 vulnerabilities in the same 4 packages |
| `npm audit` in `apps/web` | **Blocked**: the VM policy proxy returns `403 Forbidden — policy_denied` for `POST https://registry.npmjs.org/-/npm/v1/security/audits/quick`. Not run; see the OSV fallback below. |
| OSV batch query of all 420 installed npm packages (same GHSA data `npm audit` uses) | 33 advisory hits in 3 packages (see §6) |
| `apps/api/tests/test_phase9.py` (after fixes) | 30/30 passed, including 4 new regression tests for the fixes in §7 |

The full pytest suite was not run here; the coordinator runs it at the
end of Phase 9. The Phase 9 file was run once, on its own, after the
fixes. Two earlier attempts to run it failed with SQLite `disk I/O
error` at test setup: sibling builders were running pytest against the
same shared `test.db` at the same time (one run was observed live,
PID 39487, running the same file). That is an environment hazard, not
a code failure; the file passes cleanly when it has the database to
itself.

## 1. Security audit: auth, sessions, passwords, tokens, rate limiting, headers

### 1.1 Authentication and sessions

- Access tokens are JWTs, HS256, 15-minute expiry
  (`apps/api/app/security.py: create_access_token`,
  `apps/api/app/config.py: jwt_access_token_expire_minutes = 15`).
  `decode_access_token` rejects any token whose `type` is not
  `access`, so a refresh token cannot be used as an access token.
- Refresh tokens rotate on every use: the old record is revoked and a
  new one issued (`apps/api/app/routers/auth.py: refresh`). Refresh
  tokens are stored hashed (SHA-256 of the value,
  `security.py: hash_token`), 30-day expiry.
- Access tokens cannot be revoked; logout only revokes the refresh
  token. With a 15-minute access lifetime that is the standard
  trade-off, recorded as LOW in §8.
- Refresh-token reuse is detected only as "invalid" (401). A replayed
  revoked refresh token does **not** revoke the rest of the token
  family, so a stolen refresh token that is rotated by its thief
  stays usable until it expires. LOW/MEDIUM, open, §8.
- Login requires a verified email
  (`auth.py: login` returns 403 otherwise). Registration and password
  reset send tokens through the dev outbox in development; no token is
  written to application logs.
- Password reset revokes **all** refresh tokens for the user, so old
  sessions end on password change (`auth.py: reset_password`).
  Password reset and email verification tokens are random values
  stored hashed, single use, time limited (24 h verification, 2 h
  reset, `config.py`). The reset-request endpoint always returns
  success so it does not reveal whether an email has an account.

### 1.2 Password rules

- Minimum 12 characters plus a blocklist of 30 common passwords
  (`security.py: password_is_acceptable`). Passwords are hashed with
  Argon2id (`security.py: hash_password`); plain passwords are never
  stored or logged.
- No complexity rules beyond length, and no breach-database
  (HaveIBeenPwned) check; the blocklist is documented in the code as
  a first check, not a full breach database. LOW, open, §8.

### 1.3 Token storage

- Marketplace OAuth tokens are encrypted at rest with AES-256-GCM,
  key from `TOKEN_ENCRYPTION_KEY` (32 bytes, base64)
  (`apps/api/app/integrations/crypto.py`). Plaintext tokens are never
  logged and never returned in API responses. The key is validated on
  load: non-base64 or wrong-length keys raise a clear error.
- Stored in `IntegrationCredential.access_token_encrypted` /
  `refresh_token_encrypted` (`app/models.py`), written by
  `app/integrations/sync.py: save_tokens`, read by
  `ensure_fresh_token` in the same file.
- Frontend tokens live in `localStorage`
  (`apps/web/src/lib/api.ts:551-561`, keys
  `sellerpilot_access_token` / `sellerpilot_refresh_token`). Any XSS
  on the frontend can read them. This is pre-existing in all phases,
  not introduced in v1.5. MEDIUM, open, §8. (Moving to httpOnly
  cookies is a frontend + backend change, not a Phase 9 fix.)
- **Fixed in this audit:** the placeholder `SECRET_KEY`
  (`"change-me-to-a-long-random-secret"`, `app/config.py`) is a public
  string from this repository, and nothing stopped the app running in
  production with it. With the default key anyone can forge JWTs and
  OAuth state signatures. `app/main.py: require_production_secrets()`
  now raises at startup when `APP_ENV=production` and either
  `SECRET_KEY` or `TOKEN_ENCRYPTION_KEY` is still the placeholder.
  Test: `test_production_requires_real_secrets` in
  `apps/api/tests/test_phase9.py`. MEDIUM, fixed, §7.
- The default database URL in `config.py` also carries a placeholder
  password (`sellerpilot:change-me@localhost`), but it points at
  localhost only. LOW, open, noted in §8.

### 1.4 Rate limiting

- Login: 5 failed attempts per email in 15 minutes, then 429
  (`app/routers/auth.py: _login_blocked`, `_record_login_failure`).
  Verified live by `scripts/security_audit.py`:
  attempt statuses `[401, 401, 401, 401, 401, 429, 429]`.
- **Fixed in this audit:** the limiter was keyed on `(email, ip)`,
  and the IP came from `X-Forwarded-For`, which anyone can spoof.
  Probed before the fix: 5 failures from spoofed IP `1.2.3.4` were
  blocked, but the 6th attempt from spoofed IP `9.9.9.9` returned
  401 — the counter reset with every new spoofed header, so an
  attacker had unlimited login attempts against one email. The key is
  now the email alone. Test:
  `test_login_rate_limit_cannot_be_bypassed_by_spoofed_ip`.
  MEDIUM, fixed, §7. Trade-off recorded in the code: a deliberate
  lockout of one email for 15 minutes is possible, bounded and
  visible in the audit log.
- The limiter is in-memory per process; a restart clears it and a
  multi-instance deployment would have per-instance limits. The
  readiness condition `persistent_checkpointer` (Redis-backed rate
  limiting) is open and Aqib-only. MEDIUM, open, §8.
- No general per-endpoint rate limiting beyond login. LOW, open, §8.

### 1.5 Security headers

Set on every response by `app/middleware.py: SecurityMiddleware`:

- `x-content-type-options: nosniff`
- `x-frame-options: DENY`
- `referrer-policy: no-referrer`
- `cache-control: no-store`
- `x-correlation-id` (echoed or generated) and `x-response-time-ms`

Verified live by `scripts/security_audit.py` (`security_headers`
check) and by `test_api_security_headers_and_auth_required`
(`test_phase9.py:638`). Missing: `Content-Security-Policy` and
`Strict-Transport-Security`. The API returns JSON only, so CSP is
low value here; HSTS only matters once the production host and TLS
exist (both Aqib-only). LOW, open, §8.

CORS (`app/main.py`): origins are exactly `settings.app_url` and
`http://localhost:3000`, credentials allowed, methods limited to
`GET, POST, PATCH, DELETE, OPTIONS`, headers limited to
`Authorization, Content-Type, Idempotency-Key, X-Correlation-Id`.
No wildcard origin. No finding.

### 1.6 Findings — security audit

| # | Finding | Severity | Status |
|---|---|---|---|
| S1 | Placeholder `SECRET_KEY` usable in production | MEDIUM | **Fixed** — startup guard, §7 |
| S2 | Login rate limit bypassable by spoofing `X-Forwarded-For` | MEDIUM | **Fixed** — email-only key, §7 |
| S3 | Tokens in frontend `localStorage` (XSS can read them) | MEDIUM | Open — needs httpOnly-cookie rework |
| S4 | In-memory rate limiting and checkpointer | MEDIUM | Open — Aqib-only (Redis, production host) |
| S5 | Refresh-token reuse does not revoke the token family | LOW | Open |
| S6 | Access tokens not revocable (15-min lifetime) | LOW | Open by design |
| S7 | No CSP / HSTS headers | LOW | Open — HSTS needs production TLS |
| S8 | Password rules: length + blocklist only, no breach check | LOW | Open |
| S9 | Placeholder DB password in default config (localhost only) | LOW | Open |

## 2. Tenant isolation audit

- Every organization-scoped request goes through
  `app/deps.py: get_membership`, which loads the caller's membership
  for the organization or returns **404, not 403**, so the response
  does not reveal whether the organization exists to an outsider.
  `get_organization` also 404s soft-deleted organizations. The
  organization id is always taken from the authenticated session and
  membership, never from a client-supplied id as the authority.
- `get_membership` also sets the PostgreSQL RLS session variable
  (`app/rls.py: set_org_context`, Postgres only; no-op on SQLite).
  RLS is documented as defence in depth only; the application-level
  organization filter is the primary control.
- Cross-tenant checks, live, from `scripts/security_audit.py`:
  `tenant_isolation_enterprise_teams` 404,
  `tenant_isolation_readiness` 404.
- Test evidence (`apps/api/tests/test_phase9.py:585`,
  `test_enterprise_endpoints_return_404_for_outsiders`): an outsider
  gets 404 on all seven enterprise endpoints (teams, custom-roles,
  settings, audit-report, readiness, ai-cost-budget,
  integration-settings). The pre-existing tenant isolation suite
  (`apps/api/tests/test_tenant_isolation.py`) covers the older tables;
  it was not re-run here (coordinator runs the full suite).
- No cross-tenant leak was found in the Phase 9 enterprise tables.
  The enterprise logic reads memberships and custom roles only after
  the membership check, and `effective_permissions` verifies a custom
  role belongs to the same organization before using its keys
  (`app/enterprise.py: effective_permissions`).

| # | Finding | Severity | Status |
|---|---|---|---|
| T1 | No cross-tenant leak found on enterprise tables | — | Verified by tests + live audit script |

## 3. OAuth security audit

State handling (`apps/api/app/integrations/oauth.py`):

- State is a signed payload, not a database row. It binds provider,
  organization, and store, carries a random nonce
  (`secrets.token_urlsafe(16)`), and expires after 15 minutes
  (`STATE_TTL_SECONDS = 900`).
- Signature is HMAC-SHA256 over the canonical JSON payload, keyed by
  `SECRET_KEY`, compared with `hmac.compare_digest` (constant time).
- Verification rejects tampered signatures, wrong provider, expired
  states, missing organization/store, and garbage input (returns
  `None`, never raises).
- Test evidence (`test_phase9.py:605`,
  `test_oauth_state_valid_tampered_wrong_provider_and_expired`) and
  the audit script's five OAuth checks (valid, tampered,
  wrong-provider, expired, garbage) — all passed.
- The state signature uses `SECRET_KEY`, so the placeholder-key fix
  in §1.3 also protects OAuth state.

Credential storage and refresh (`app/integrations/sync.py`,
`app/integrations/crypto.py`):

- OAuth tokens are stored AES-256-GCM encrypted (§1.3). Provider app
  credentials (client id/secret) come from the environment; all are
  empty placeholders until Aqib registers the OAuth apps — no real
  marketplace account is connected.
- Token refresh (`ensure_fresh_token`): refreshes when expiry is
  near, uses the stored encrypted refresh token, and on failure marks
  the store `needs_reconnection` instead of retrying forever. Tokens
  with no expiry (Shopify offline tokens) are used as-is.
- OAuth is not a login mechanism here: marketplace OAuth connects
  stores, it does not authenticate users. No finding on that front.

| # | Finding | Severity | Status |
|---|---|---|---|
| O1 | OAuth state: HMAC, expiry, provider/organization binding all verified | — | Verified by tests + live audit script |
| O2 | No live marketplace OAuth app is configured | — | Open — Aqib-only (register apps, supply credentials) |

## 4. Permission audit

Roles and effective permissions (`app/deps.py`, `app/enterprise.py`,
`app/models.py`):

- Role hierarchy: viewer (1) < operator (2) < manager (3) < admin (4)
  < owner (5). `require_role` and `require_min_role` enforce it per
  endpoint and return 403 on failure. Verified by
  `test_viewer_cannot_create_team` (viewer POST to teams → 403,
  `test_phase9.py:114`).
- `BASE_ROLE_PERMISSIONS` maps each built-in role to its permission
  keys; `owner` gets all `CUSTOM_PERMISSION_KEYS`
  (`app/models.py:2404-2426`). The only owner-only key is
  `data.delete` (`OWNER_ONLY_KEYS`).
- `effective_permissions(db, membership)` = built-in role keys +
  custom-role keys that exist in `CUSTOM_PERMISSION_KEYS` (unknown
  stored keys are ignored, never granted), minus owner-only keys
  unless the member is an owner. A custom role is only used when its
  `organization_id` matches the membership's organization.
- Custom roles: owner-only creation (test
  `test_custom_role_grants_extra_key_and_owner_only_key_is_stripped`,
  `test_phase9.py:126`), unknown keys rejected, duplicate names
  conflict (`test_phase9.py:154`). Owner effective permissions
  include `data.delete` (`test_phase9.py:177`).
- Last-owner protection (`app/routers/organizations.py:191-242`):
  the last owner cannot be demoted or removed, and an owner cannot
  demote themselves (400). Membership changes are audit logged.

| # | Finding | Severity | Status |
|---|---|---|---|
| P1 | Roles, custom roles, effective permissions, last-owner protection all as designed | — | Verified by Phase 9 tests |

## 5. API security testing

- **401:** no token → 401, bad token → 401
  (`test_api_security_headers_and_auth_required`, `test_phase9.py:638`;
  also the audit script's `auth_required_no_token` /
  `auth_required_bad_token` checks). Every protected endpoint depends
  on `get_current_user`, which also rejects users that do not exist
  or are inactive.
- **403:** wrong role → 403 (`test_viewer_cannot_create_team`).
  Cross-tenant access returns 404 by design (§2), not 403.
- **Body-size limit:** 1 MB for JSON and other bodies, enforced in
  `app/middleware.py: SecurityMiddleware`.
  - **Fixed in this audit:** the limit was only checked against the
    `Content-Length` header. A chunked body (no `Content-Length`)
    bypassed it entirely. Probed before the fix: a 1.2 MB chunked
    body to `/api/v1/auth/register` returned 422 (JSON decode error)
    — the body had been read and parsed, not rejected. The middleware
    now counts bytes as they arrive and, past the limit, makes the
    downstream app see a disconnect, so no handler runs on a partial
    body and no partial upload is stored; the client gets 413.
    Multipart uploads get a 6 MB limit (5 MB file + overhead) so the
    intended 5 MB image upload still works; the upload handler still
    enforces 5 MB per file. Tests:
    `test_chunked_oversized_body_is_rejected`,
    `test_multipart_upload_between_1mb_and_5mb_is_accepted`
    (a real ~1.9 MB PNG uploads with 201).
    MEDIUM, fixed, §7.
  - Verified: oversized body with `Content-Length` → 413
    (`test_oversized_request_body_is_rejected`, `test_phase9.py:653`;
    audit script `oversized_body_rejected`).
- **Rate limiting:** login 429 after 5 failures (§1.4).
- **Readiness:** the verdict is computed, never asserted
  (`app/enterprise.py: compute_readiness_verdict`): 14 GO conditions,
  all open, all owned by Aqib, verdict `no_go`. Test
  `test_readiness_verdict_is_no_go_with_open_conditions`
  (`test_phase9.py:561`) asserts `no_go`, `open_count == 14`, and
  that `live_llm_key`, `live_stripe_keys`, `lawyer_review`, and
  `docker_verified` are among the open conditions. Docker is not
  installed on this VM; no Docker build is claimed.

| # | Finding | Severity | Status |
|---|---|---|---|
| A1 | Chunked bodies bypassed the 1 MB limit | MEDIUM | **Fixed** — streaming enforcement, §7 |
| A2 | Multipart uploads >1 MB were already 413'd by the old limit | LOW | **Fixed** — 6 MB multipart limit preserves the intended 5 MB upload |

## 6. Dependency vulnerability audit

### 6.1 Backend (pip-audit 2.7.3)

`pip-audit -r requirements.txt -r requirements-dev.txt` initially
**failed to resolve**: `ResolutionImpossible — Cannot install -r
requirements.txt (line 24) and pydantic-settings==2.7.0`. Cause:
litellm 1.100.4 requires `pydantic-settings>=2.14.1`, but the pin was
2.7.0. The installed venv already had pydantic-settings 2.16.4, so
the running app worked while a fresh install from the pinned files
did not. **Fixed:** pin raised to `pydantic-settings==2.16.4`
(the version already installed and passing the suite), with a comment
in `requirements.txt`. After the fix, `pip-audit -r` resolves and
reports exactly the same results as auditing the installed venv.
MEDIUM (reproducibility), fixed, §7.

Results (both methods agree): **10 known vulnerabilities in 4
packages.** All 10 are in the langgraph stack or its transitive
dependency orjson. Nothing else in the 136 resolved dependencies is
flagged.

| Package | Installed | Advisory | Severity | Fix version | Why not fixed |
|---|---|---|---|---|---|
| langgraph | 0.6.7 | PYSEC-2026-83 / CVE-2026-28277 / GHSA-g48c-2wqr-h844 — SQLite checkpointer msgpack deserialization can reconstruct objects if checkpoint data is modified | HIGH | 1.0.10rc1 | Release candidate; policy is not to upgrade to an RC |
| langgraph-checkpoint | 2.1.2 | PYSEC-2026-1527 / CVE-2025-64439 / GHSA-wwqv-p2pp-99h5 — `JsonPlusSerializer` RCE on `json`-mode checkpoint deserialization | CRITICAL | 3.0.0 | langgraph 0.6.7 pins `langgraph-checkpoint<3.0.0,>=2.1.0`; needs langgraph 1.x |
| langgraph-checkpoint | 2.1.2 | PYSEC-2026-2573 / CVE-2026-48775 / GHSA-fjqc-hq36-qh5p — checkpoint deserialization can reconstruct objects beyond what the app expects | HIGH | 4.1.1 | Same pin as above |
| langgraph-checkpoint | 2.1.2 | PYSEC-2026-2574 / CVE-2026-27794 / GHSA-mhr3-j7m5-c7c9 — cache layer pickle fallback (`pickle_fallback=True`) can execute code from cache entries | HIGH | 4.0.0 | Same pin as above |
| langgraph-sdk | 0.2.15 | PYSEC-2026-2575 / CVE-2026-48776 / GHSA-w39p-vh2g-g8g5 — unsanitized identifiers interpolated into SDK request paths | MEDIUM | 0.3.15 | langgraph 0.6.7 pins `langgraph-sdk<0.3.0,>=0.2.2`; needs langgraph 1.x |
| langgraph-sdk | 0.2.15 | PYSEC-2026-4240 / CVE-2026-104873 / GHSA-fvww-7h3r-vfhp — `actions=` on resource-scoped auth decorators registers the handler for every action | HIGH | 0.4.4 | Same pin as above |
| orjson | 3.13.0 | PYSEC-2026-4403 / CVE-2026-111182 / GHSA-8w9h-qcf8-jg86 — key-hash collision can assign a value to the wrong field, including authorization fields | HIGH | none published | 3.13.0 is the latest release on PyPI; no fixed version exists yet |
| orjson | 3.13.0 | PYSEC-2026-4404 / CVE-2026-111186 / GHSA-gxwc-9pfr-x84p — heap buffer overflow in `dumps()` on lists/tuples | HIGH | none published | Same |
| orjson | 3.13.0 | PYSEC-2026-4405 / CVE-2026-111189 / GHSA-xx49-6mph-j9xm — `loads()` reads a released memoryview | MEDIUM | none published | Same |
| orjson | 3.13.0 | PYSEC-2026-4406 / CVE-2026-120506 / GHSA-cjq9-6cph-g679 — heap overflow in `dumps()` on nested arrays | HIGH | none published | Same |

Exposure notes (why these are recorded, not silently accepted):

- The three langgraph-checkpoint advisories need attacker write
  access to the checkpoint store (or attacker-controlled checkpoint
  payloads). This app uses an **in-memory** `MemorySaver`
  checkpointer (`app/agents/engine.py:67`), not a persistent store,
  and only JSON-serializable agent state is persisted
  (`app/agents/state.py:36`). The preconditions are not met in the
  current deployment shape, but they would be met the moment a
  persistent checkpointer is introduced — which is exactly the open
  readiness condition `persistent_checkpointer`. Do not introduce a
  persistent checkpointer without upgrading the langgraph stack
  first.
- The langgraph-sdk advisories affect the SDK client. No app code
  imports `langgraph_sdk`; it is a transitive dependency of
  langgraph. The `actions=` decorator issue affects only deployments
  using those decorators; this app does not use them.
- orjson is a transitive dependency (via langgraph-sdk). No app code
  imports orjson. The key-collision advisory (PYSEC-2026-4403) is
  the most concerning in principle — a colliding key could reassign
  an authorization field — but exploitation needs attacker control
  of JSON keys deserialized through orjson in this app, and no app
  path does that.

The 6 langgraph-stack advisories are the same ones Phase 4
deliberately left un-upgraded: every fix needs langgraph 1.x, and
the 1.x fix for langgraph itself is an RC. Upgrading any of
langgraph-checkpoint or langgraph-sdk alone would break langgraph
0.6.7's declared version ranges. The decision stands; the correct
fix is a planned langgraph 1.x upgrade with a full regression run,
not a piecemeal bump.

### 6.2 Frontend (npm audit blocked; OSV fallback)

`npm audit` could not run: the VM policy proxy returns `403
Forbidden — policy_denied` for the audit endpoint. As a fallback,
all 420 installed packages from `package-lock.json` were queried
against the OSV database (the same GHSA data `npm audit` uses), one
batch query plus per-advisory detail fetches. Result: **33 advisory
hits in 3 packages.**

**Next.js 14.2.35 — 25 advisories (HIGH overall).** 14.2.35 is the
latest stable 14.2.x release (verified against the npm registry);
there is no 14.x patch for these. Fixed versions are 15.5.x / 16.x,
so the fix is a major Next.js upgrade, out of scope for this
workstream.

| Advisory | CVE | Severity | Summary |
|---|---|---|---|
| GHSA-2464-fhr4-w9xw | — | CRITICAL (CVSS 4.0 10.0) | Unauthenticated RCE in Image Optimization API with SVG files |
| GHSA-2xp9-vwfh-vxw4 | — | CRITICAL (CVSS 4.0 10.0) | Unauthenticated RCE in Image Optimization API with AVIF files |
| GHSA-p293-qw3h-jr36 | CVE-2026-75604 | CRITICAL (CVSS 3.1 9.8) | Unauthenticated RCE on Windows-hosted servers |
| GHSA-89xv-2m56-2m9x | CVE-2026-64649 | HIGH | SSRF in Server Actions on custom servers |
| GHSA-c4j6-fc7j-m34r | CVE-2026-44578 | HIGH | SSRF in applications using WebSocket upgrades |
| GHSA-36qx-fr4f-26g5 | CVE-2026-44573 | HIGH | Middleware/Proxy bypass in Pages Router apps using i18n |
| GHSA-p9j2-gv94-2wf4 | CVE-2026-64645 | HIGH | SSRF in rewrites via attacker-controlled destination hostname |
| GHSA-955p-x3mx-jcvp | CVE-2026-64643 | MEDIUM | Unauthenticated disclosure of internal Server Function endpoints |
| GHSA-4633-3j49-mh5q | CVE-2026-64647 | MEDIUM | Cache confusion for requests with invalid UTF-8 bodies |
| GHSA-68g3-v927-f742 | CVE-2026-64648 | MEDIUM | Cache confusion of response bodies |
| GHSA-4c39-4ccg-62r3 | CVE-2026-64646 | MEDIUM | Unbounded Server Action payload in Edge runtime |
| GHSA-m99w-x7hq-7vfj | CVE-2026-64641 | HIGH | DoS in App Router using Server Actions |
| GHSA-p3m5-59mp-jv5r | CVE-2026-94482 | HIGH | DoS in App Router using Server Actions |
| GHSA-8h8q-6873-q5fj | — | HIGH | DoS with Server Components |
| GHSA-q4gf-8mx6-v5v3 | — | HIGH | DoS with Server Components |
| GHSA-h64f-5h5j-jqjh | CVE-2026-44577 | MEDIUM | DoS in the Image Optimization API |
| GHSA-9g9p-9gw9-jx7f | CVE-2025-59471 | MEDIUM | DoS via Image Optimizer `remotePatterns` config |
| GHSA-3x4c-7xq6-9pq8 | CVE-2026-27980 | MEDIUM | Unbounded next/image disk cache growth |
| GHSA-3g8h-86w9-wvmq | CVE-2026-44572 | MEDIUM | Middleware/Proxy redirects cache-poisonable |
| GHSA-ffhc-5mcf-pf4q | CVE-2026-44581 | MEDIUM | XSS in App Router with CSP nonces |
| GHSA-gx5p-jg67-6x7h | CVE-2026-44580 | MEDIUM | XSS in beforeInteractive scripts with untrusted input |
| GHSA-vfv6-92ff-j949 | CVE-2026-44582 | MEDIUM | Cache poisoning via RSC cache-busting collisions |
| GHSA-wfc6-r584-vfw7 | CVE-2026-44576 | MEDIUM | Cache poisoning in RSC responses |
| GHSA-ggv3-7p47-pfv8 | CVE-2026-29057 | MEDIUM | HTTP request smuggling in rewrites |
| GHSA-h25m-26qc-wcjf | — | HIGH | RSC deserialization DoS with insecure RSC configuration |
| GHSA-pc58-hwjq-p385 | CVE-2026-119348 | MEDIUM | Cross-client response injection/disclosure in self-hosted apps |

Exposure notes: the frontend uses **no** `next/image`, **no**
Server Actions (`"use server"`), **no** middleware file, **no**
`remotePatterns`, and **no** i18n (`apps/web/next.config.mjs` has
only `reactStrictMode` and the API URL env). Product images are
uploaded to the API and served as plain URLs, not through
`/_next/image`. That removes the reachable surface for the image
optimization RCEs, the middleware bypass, and the Server Action
issues. The Windows RCE does not apply (Linux host). What remains
is framework-level exposure: the `/_next/image` endpoint and Server
Action handling still exist in the framework, and the cache
poisoning / DoS advisories apply to the App Router generally. The
frontend is not deployed to production yet, so there is no live
exposure today — but the upgrade to Next 15.5.28+ (or 16.x) must
happen before any production deployment, with a frontend regression
run. HIGH, open, Aqib/coordinator decision, §8.

**PostCSS 8.4.49 — 4 advisories, fixed in this audit.**

| Advisory | CVE | Severity | Summary |
|---|---|---|---|
| GHSA-6g55-p6wh-862q | CVE-2026-45623 | HIGH | Arbitrary file read via attacker-controlled `sourceMappingURL` |
| GHSA-r28c-9q8g-f849 | CVE-2026-73646 | HIGH | Path traversal in previous source-map auto-loading |
| GHSA-fxqj-rqcc-2cmp | CVE-2026-69153 | MEDIUM | Incomplete fix of GHSA-6g55-p6wh-862q |
| GHSA-qx2v-qp2m-jg93 | CVE-2026-41305 | MEDIUM | XSS via unescaped `</style>` in CSS stringify output |

Fix: root `postcss` upgraded 8.4.49 → 8.5.34 (minor, within the
`^8.4.47` range Tailwind requires). Verified: `npm run build`
passes, `npm run typecheck` passes, OSV query for postcss 8.5.34
returns 0 advisories. The copy nested under Next
(`node_modules/next/node_modules/postcss`, 8.4.31) is pinned by Next
14.2.35 and still carries the same 4 advisories; it only processes
the app's own stylesheets at build time (trusted input, not
attacker-controlled CSS), so its practical exposure is minimal. It
is fixed by the same Next.js upgrade as above. HIGH (root copy),
fixed; nested copy open with the Next upgrade.

**glob 10.3.10 — 3 advisories (LOW, open).** Transitive dependency
of `@next/eslint-plugin-next` (dev/lint tooling only, not shipped).

| Advisory | CVE | Severity | Summary |
|---|---|---|---|
| GHSA-5j98-mcp5-4vw2 | CVE-2025-64756 | HIGH | glob CLI command injection via `-c/--cmd` with `shell:true` |
| GHSA-3g3m-2fjr-6pw4 | CVE-2026-118773 | LOW | AbortSignal cancellation bypass allows post-timeout traversal |
| GHSA-c6wh-w8c3-cv3g | CVE-2026-144291 | LOW | Absolute `ignore` pattern bypass when `root`/`cwd` has braces |

Fixes need glob 10.5.0 (one advisory) or 14.x (two advisories, a
major jump) forced via npm overrides. The app never invokes the glob
CLI, so the command injection is not reachable; the other two need
specific `AbortSignal` / brace-path usage the app does not have.
Left as-is, recorded honestly.

React 18.3.1, react-dom 18.3.1, eslint 8.57.1, typescript 5.7.2,
tailwindcss 3.4.16, autoprefixer 10.4.20: no advisories affecting the
installed versions in the OSV results.

## 7. What was fixed in this audit

| # | Fix | Files | Test evidence |
|---|---|---|---|
| F1 | Chunked bodies bypassed the 1 MB limit (probed: 1.2 MB chunked body returned 422, not 413). Middleware now counts bytes as they arrive for all bodies, returns 413 past the limit, and makes downstream see a disconnect so no handler runs on a partial body. Multipart bodies get a 6 MB limit so the intended 5 MB image upload still works. | `apps/api/app/middleware.py` | `test_chunked_oversized_body_is_rejected` (413), `test_multipart_upload_between_1mb_and_5mb_is_accepted` (201 for a ~1.9 MB PNG) |
| F2 | Login rate limit keyed on `(email, ip)` with the IP from spoofable `X-Forwarded-For` (probed: 6th attempt from a new spoofed IP returned 401). Key is now the email alone. | `apps/api/app/routers/auth.py` | `test_login_rate_limit_cannot_be_bypassed_by_spoofed_ip` (429 on the spoofed-IP attempt) |
| F3 | Placeholder `SECRET_KEY` / `TOKEN_ENCRYPTION_KEY` usable in production. Startup now refuses `APP_ENV=production` with either placeholder. | `apps/api/app/main.py` | `test_production_requires_real_secrets` |
| F4 | `pydantic-settings==2.7.0` pin made `pip install -r requirements.txt` unresolvable (litellm needs >=2.14.1). Pin raised to 2.16.4, the version already installed and passing the suite. | `apps/api/requirements.txt` | `pip-audit -r` now resolves and agrees with the installed-env audit (10 vulns, 4 packages) |
| F5 | Root PostCSS 8.4.49 had 4 advisories (2 HIGH). Upgraded to 8.5.34. | `apps/web/package.json`, `apps/web/package-lock.json` | `npm run build` passes, `npm run typecheck` passes, OSV query for 8.5.34 returns 0 advisories |

Test run: `apps/api/tests/test_phase9.py` — **30/30 passed**
(26 pre-existing + 4 new), run once on its own after the fixes.
`scripts/security_audit.py` re-run after the fixes: **14/14 checks
passed**. The full suite was not run here; the coordinator runs it.

No other files were changed. `MASTER_CHECKLIST.md`,
`PROJECT_STATUS.md`, `CHANGELOG.md`, and `ROADMAP.md` were not
touched (coordinator-owned). No push and no PR were made.

## 8. What remains open

**Must be fixed before any production deployment (HIGH):**

- **Next.js 14.2.35 — 25 advisories including 2 unauthenticated
  RCEs.** Upgrade to Next 15.5.28+ (or 16.x) with a frontend
  regression run. No 14.x patch exists.
- **langgraph stack — 6 advisories including 1 CRITICAL checkpoint
  RCE.** Upgrade to langgraph 1.x (fixes need 1.0.10rc1 or later for
  langgraph itself) with a full regression run. Do not introduce a
  persistent checkpointer before this upgrade.

**Open, no fixed version available:**

- **orjson 3.13.0 — 4 advisories, no fix published.** 3.13.0 is the
  latest release. Re-check on each dependency audit; upgrade when a
  fixed release lands. Exposure is limited: no app code imports
  orjson.

**Open, needs Aqib-only work (real accounts, keys, host, lawyer):**

- Live LLM key, live marketplace account, live supplier API, live
  Stripe keys, plan prices, real mailer, production host + managed
  database, domain + TLS, live backups, live monitoring, lawyer
  review, real sellers, Docker verification, persistent checkpointer
  + Redis rate limiting — the 14 open GO conditions in the readiness
  verdict (`app/enterprise.py`). None can be closed by code.
- Live marketplace OAuth apps (eBay, Shopify, Amazon) are not
  registered; all provider credentials are empty placeholders.

**Open, engineering follow-ups:**

- Tokens in frontend `localStorage` (MEDIUM) — move to httpOnly
  cookies with a backend refresh flow.
- Refresh-token reuse does not revoke the token family (LOW/MEDIUM).
- In-memory rate limiting and checkpointer (MEDIUM) — Redis-backed,
  tied to the `persistent_checkpointer` GO condition.
- No CSP / HSTS headers (LOW) — HSTS needs production TLS.
- Password rules are length + blocklist only (LOW) — consider a
  breach-database check at registration.
- glob 10.3.10 advisories (LOW) — dev-only transitive dependency;
  fix with the Next.js upgrade or an npm override.
- Nested PostCSS 8.4.31 under Next (HIGH advisories, minimal
  exposure) — fixed by the Next.js upgrade.
- `npm audit` itself could not run on this VM (policy proxy blocks
  the audit endpoint). Re-run it from a network where it is allowed,
  or keep using the OSV fallback used here.

## 9. Honesty notes

- This is a self-audit, not a penetration test. No external tester,
  no dynamic scanning, no fuzzing was done. The checks that ran are
  listed at the top; nothing else is claimed.
- Docker is not installed on this VM. No Docker build was run or
  claimed. The readiness verdict is NO-GO, as the test asserts.
- No live LLM key, marketplace account, or Stripe key exists. All
  marketplace, billing, and model behavior in this audit ran against
  stubs, test mode, or the dev outbox.
- The test secret key used in the audit runs is short; production
  requires a long random `SECRET_KEY` (now enforced by the startup
  guard in §7, fix F3).
- `pip-audit` exit code 1 in this audit means "vulnerabilities
  found", not "the tool failed". `npm audit` exit code 1 with the
  403 body means the audit endpoint was blocked, and the OSV
  fallback above is what was actually used for the frontend.
