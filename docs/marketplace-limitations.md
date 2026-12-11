# Marketplace integration limitations

This document lists every marketplace and supplier integration
limitation in SellerPilot AI, in one place, honestly. It is the
v1.5 record for the checklist item "Marketplace integration
limitations documented". Nothing here is a plan or a promise; each
limitation is the current state of the code.

## Live connections: none

No live marketplace account is connected. No eBay, Amazon SP-API,
Shopify, or supplier account exists in this repository, and no real
sync has ever run. Every adapter is verified against stub provider
transports and fixtures only. A capability is `supported` in the
registry only when verified against a real test account; no live
marketplace operation is seeded `supported`.

## What no adapter supports

- **Publishing a listing.** `publish_listing_draft` exists on the
  base adapter and is called only after approval and a permission
  check. No adapter implements it. An approved publish attempt is
  recorded as not supported, the draft is marked `publish_failed`,
  and the listing is left unchanged.
- **Sending a customer message.** `send_message` exists on the base
  adapter and is called only after approval and a permission check.
  No adapter implements it. No outbound message row is created.
- **Cancelling an order or issuing a refund.** No adapter supports
  either action. The order operations agent records the approved
  resolution and marks the exception in progress; the marketplace
  action itself is not executed.
- **Rolling back a listing change.** No provider supports a rollback
  endpoint. Rollback is a new draft restoring the listing's current
  title and description, which must be approved and published like
  any other change, and publishing is not supported (see above).
- **Customer message synchronization.** No adapter supports listing
  or syncing customer messages from a marketplace. Conversations are
  created from stored data only.
- **Supplier API integration.** The supplier adapter framework is
  built and raises `NotSupportedError` when no supplier API is
  configured. No live supplier API is configured or available to
  integrate against. Supplier data comes from CSV imports only.
- **AliExpress.** No AliExpress adapter is built. The official
  AliExpress Dropshipping API needs a DS Center buyer account, an
  approved developer profile, a Drop Shipping app, and an OAuth token
  with HMAC signing. None of those exist. See
  docs/decisions/0004-aliexpress-feasibility.md.

## Data the APIs do not provide

- **Exact seven-day sold data.** The product does not claim exact
  seven-day sold data where the APIs used do not provide it. When
  data is unavailable, the product marks it unavailable and lowers
  confidence. It does not invent sales, demand, or profit figures.
- **Review data from competitors.** No provider returns review data
  through a permitted source, so competitor review monitoring
  records review data as unavailable.
- **Amazon financial data.** The API returns finance data only for
  the operations the seller authorized, and buyer PII is never
  requested or stored.
- **Amazon webhooks.** Amazon SP-API has no webhook subscription
  model like Shopify and eBay; Amazon data arrives through polling
  syncs only.
- **Shopify token revocation.** Shopify has no REST revoke endpoint,
  so disconnecting a Shopify store deletes the stored credentials
  locally. That is the guarantee, and it is recorded as such.

## Provider-specific notes

- **Shopify.** Offline access tokens do not expire, so token refresh
  raises a needs-reconnection error instead of pretending to refresh.
  Webhook verification uses HMAC. Rate limit: 40 requests per minute
  per store in the in-memory token bucket.
- **eBay.** Sandbox and production base URLs are configured. Token
  refresh runs through the token endpoint. Disconnect revokes at the
  provider where an endpoint exists. Rate limit: 80 per minute.
- **Amazon.** LWA token exchange and refresh, AWS SigV4 signing when
  AWS keys are configured. Disconnect revokes at the provider.
  Rate limit: 10 per minute.
- **Rate limiting is in memory.** The token bucket lives in the API
  process. A restart loses the counts, and two processes do not
  share them. A Redis-backed limiter is the production follow-up.

## What sync does

Sync upserts never duplicate on re-run. A rate limit stop ends the
sync as `partial` with the counts so far. Retries are bounded and
only for transient failures (429, 5xx, transport errors) with
exponential backoff 1s/2s/4s; permanent failures (400, 401, 403,
404) fail at once. Idempotency keys last 24 hours per organization.

## What a seller must do to lift a limitation

Each limitation lifts only when the thing it names exists: a real
test account for the marketplace, an approved OAuth app, a live
supplier API with credentials, and a live verification run against
that account. Those steps are Aqib-only. No code change in this
repository can lift them.
