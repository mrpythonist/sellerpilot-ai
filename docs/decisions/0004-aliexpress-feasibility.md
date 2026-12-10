# Decision 0004: AliExpress integration feasibility and permitted access

Date: 2026-12-10
Version: v0.6 (Phase 2)

## What was checked

Public guides describing the AliExpress Open Platform were checked on
2026-12-10. The official Open Platform documentation itself was not
read directly in this build, so the points below are a feasibility
review, not a verified integration. Aqib must confirm the current
requirements on the Open Platform before applying.

## Findings

- AliExpress offers an official Dropshipping API on its Open Platform
  (endpoint host `api-sg.aliexpress.com`). It is separate from the
  Affiliate API, which is for Portals publishers who earn commission
  on referred sales. The Dropshipping API is for buyers who resell
  products and place orders through the API.
- Permitted access needs, in order:
  1. An AliExpress buyer account, activated for dropshipping in the
     DS Center by accepting the dropshipping user agreement.
  2. A developer account on the AliExpress Open Platform
     (openservice.aliexpress.com), with a developer profile that
     AliExpress reviews and approves.
  3. An app of the Drop Shipping type, created in the App Console.
     The same Open Platform account cannot hold both a Dropshipping
     app and an Affiliate app.
  4. An access token obtained by authorising that app with the buyer
     account through OAuth, and an App Key plus App Secret for
     signing requests (HMAC, per the platform docs).
- The Dropshipping API covers product search and product and SKU
  details at the account's prices, delivery options and cost, order
  status and tracking, and placing orders. It does not return
  product reviews.
- No AliExpress developer account, app, App Key, App Secret, or
  access token exists for SellerPilot AI. None was applied for in
  this build.

## Decision

- No AliExpress adapter is built in v0.6. The capability registry
  records `aliexpress / dropshipping_api` as `not_supported`, with
  the reason that access requires the steps above and none of them
  has been done.
- Supplier data from AliExpress reaches SellerPilot AI through the
  CSV import framework in v0.6, like any other supplier, until an
  official API integration is built.
- When Aqib decides to pursue it, the work is: create the buyer
  account and DS Center activation, apply for the developer profile,
  create the Drop Shipping app, store the App Key and App Secret
  encrypted like other marketplace credentials, and build an
  `AliExpressAdapter` on the same adapter interface used by Shopify,
  eBay, and Amazon, with stub tests first and a live test account
  second.
- Scraping AliExpress product pages, automating its login, or using
  third party aggregators that scrape it is not a permitted route
  and is not used.

## What this review is not

- It is not a claim that an AliExpress integration exists.
- It is not a claim that approval will be granted, or how long it
  takes. Approval timing is AliExpress's decision.
- Prices, rate limits, and the exact method list must be read from
  the Open Platform documentation at build time, not taken from
  this review.
