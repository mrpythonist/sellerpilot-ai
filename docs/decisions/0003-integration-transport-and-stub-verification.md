# Decision 0003: Integration transport and stub verification

Date: 2026-12-10
Version: v0.4-v0.6 (Phase 2)

## Context

Phase 2 builds the integration framework and the Shopify, eBay, Amazon
SP-API and supplier adapters. No real marketplace account, API key, or
test account exists for this build. All of those are Aqib only. The
adapters still need to be real code with real tests, not placeholders
that pretend to work.

## Decision

- Every adapter talks to its provider through a transport object with
  one method, `request(method, url, headers, params, json)`, returning
  an object with `status_code`, `json()`, `text`, and `headers`. In
  production the transport is an httpx client pointed at the official
  API base URL. In tests it is a fake transport that returns fixture
  payloads and records every call.
- Adapters never know whether they are talking to the real API or to a
  fake. Sync, OAuth exchange, token refresh, and webhook handling all
  go through the same adapter code in both cases.
- A capability is marked `supported` in the registry only when it has
  been verified by a local test that needs no external account (CSV
  import, encryption, webhook signature checks, idempotency, retries).
  A capability that needs a live marketplace account is marked
  `unverified`, with a note that says so. It is never marked
  `supported` on the strength of a stub test.
- The live acceptance parts of v0.5 and v0.6 (real test accounts
  connecting and synchronising supported data) are recorded as BLOCKED
  in PROJECT_STATUS.md, not as complete.

## Consequences

- Stub tests prove the sync logic, normalisation, error handling,
  retries, and idempotency. They do not prove the provider accepts the
  requests, returns the fields in the shape assumed, or grants the
  scopes requested. The first live connection will still need to be
  watched and the adapters adjusted to what the provider actually
  returns.
- Adding a real provider account later needs no code change in the
  adapters, only credentials and a registry update from `unverified`
  to `supported` once the live sync is observed.
