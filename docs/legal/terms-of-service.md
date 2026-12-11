# Terms of Service

> DRAFT: requires lawyer review before use. This document is not final, not reviewed by a
> lawyer, and not binding. It is written against what the product actually does today. Do not
> rely on it until a lawyer has reviewed it.

## 1. The service

SellerPilot AI is an agentic ecommerce operations platform for sellers on eBay, Amazon, and
Shopify. It connects stores through official marketplace APIs and CSV import, runs eight agents
that research products, optimize listings, track inventory and profit, and act only with seller
approval. The service is in development, preparing for a closed beta.

## 2. What the service does not do

The service does not scrape marketplaces, automate marketplace logins, extract cookies or
sessions, or rotate proxies. It does not claim private competitor data, exact seven-day sold
counts the APIs do not provide, or profit figures invented by a language model. Profit is
calculated deterministically from stored data.

## 3. Seller responsibilities

The seller remains responsible for what is published or sent from their stores, including
prices, listing content, and customer messages. Publishing a listing, sending a message,
refunding, cancelling, or changing an order needs human approval unless a narrow automation
policy is explicitly configured by the seller. The seller is responsible for keeping their
marketplace credentials and account in good standing and for complying with each
marketplace's terms.

## 4. Plans and billing

Plans are defined by configurable limits (stores, agent executions, products monitored, orders
processed, AI tokens, workflow executions, storage). Prices are not set yet; no charge is made
until prices are announced. Billing runs in Stripe test mode only during development, and live
Stripe keys are refused by design.

## 5. Availability and support

No uptime, support response time, or service level is promised in this draft. There is no
support team yet; support requests are stored and answered by the organization's owners or
admins. The beta-readiness report is not a promise that the service is ready for production.

## 6. Termination

Either party may terminate. On termination, the seller's organization data is exported on
request and then deleted, with the deletion recorded in the audit log.
