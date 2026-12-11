# Billing

## Plans

Four plans: starter, growth, professional, enterprise. Each plan is defined by configurable
limits only:

- Stores
- Agent executions per month
- Products monitored
- Orders processed per month
- AI tokens per month
- Workflow executions per month
- Storage in MB

Enterprise limits are unlimited (-1). Limits live in the plans table and can change without a
code release; no limit is hardcoded in application code.

## Prices

Prices are not set yet. The pricing page and the public plans endpoint return price null with
price status `not_set`, and invoices total zero minor units until a price exists. No charge is
ever recorded without a configured price.

## Stripe

Billing runs in Stripe test mode only. The client factory refuses a live secret key outright
and refuses any non-test mode. With no key configured, a clearly marked stub provider records
the same references locally (`stub_cus_...`, `stub_sub_...`, `stub_in_...`, `stub_pi_...`) and
simulates documented Stripe test card behaviour. No live Stripe call has been made: no test
key exists, so live test-mode verification is blocked until Aqib supplies one.

## Upgrades, downgrades, and limits

Upgrades apply at once. Downgrades are scheduled for the end of the current period. Cancelling
at period end keeps access until then; cancelling immediately ends it. Hitting a limit returns
a 403 with a clear message: store limit, product limit, agent execution limit, or workflow
execution limit. Order sync never drops data when a limit is hit.

## Usage and invoices

Usage is metered from stored counts and shown on the billing page. Invoices are generated with
number, period, amount (zero until a price exists), and status. A failed payment moves the
subscription to past due, records a failed payment attempt, and sends a critical notification.
