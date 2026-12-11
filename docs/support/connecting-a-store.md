# Connecting a store

## Supported providers

- **Shopify**, through the Shopify Admin API (2024-10) with OAuth offline access.
- **eBay**, through the eBay Developer APIs with OAuth, sandbox and production base URLs.
- **Amazon**, through the Selling Partner API with Login with Amazon and AWS SigV4 signing.

Supplier data can also come through CSV import (catalog, prices, availability) or a configured
supplier API. AliExpress has no adapter: it needs a DS Center buyer account, an approved
developer profile, and a Drop Shipping app, none of which exist. See
`docs/decisions/0004-aliexpress-feasibility.md`.

## How connection works

1. Start the connection from the stores page. The platform builds an OAuth authorization URL
   with a signed state token bound to the provider, organization, and store.
2. Authorize in the marketplace. The callback exchanges the code for tokens.
3. Tokens are encrypted at rest with AES-256-GCM and never logged. eBay and Amazon tokens
   refresh automatically when they expire within 300 seconds of a sync. Shopify offline tokens
   do not expire.
4. Sync runs copy products, listings, inventory, and orders into the organization's own tables.
   A sync that hits a rate limit stops as partial with the counts so far, and the sync run
   records it.

## What is unavailable today

Real marketplace connections are unavailable: no test account exists yet, so no adapter has
been verified against a real provider and no real sync has run. Connections in the product
today are stub or test only, and the capability registry marks every live marketplace operation
as unverified, partial, or not supported. The onboarding store step says this on the page.

Disconnect deletes stored credentials. eBay and Amazon are revoked at the provider where an
endpoint exists; Shopify has no REST revoke endpoint, so local credential deletion is the
guarantee.

## Diagnostics

The store diagnostics endpoint reports connection state, credentials present, token expiry,
last sync, last error, rate limit counts for the last 24 hours, and the capability list, all
from stored records only.
