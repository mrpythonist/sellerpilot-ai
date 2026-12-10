# ADR 0002: Money in integer minor units with a currency code

Date: 2026-12-10
Status: Accepted in v0.2

## Context

The v0.1 design left money representation open: minor units with a
currency code, or a decimal with a currency code. The API and database
must use one representation only.

## Decision

Money is stored and returned as integer minor units with a currency code
everywhere, for example `{"amount_minor": 1999, "currency_code": "USD"}`.
Database columns are named `*_minor` with a companion `currency_code`
column. No decimal money representation is used anywhere in the API or
the database.

## Reasons

- Integer arithmetic avoids floating point rounding errors in profit
  calculations, which must be deterministic and auditable.
- Minor units match Stripe, which the platform will use for billing in
  v1.2, so no conversion is needed at the billing boundary.
- A currency code on every amount prevents mixing currencies silently.

## Consequences

- The frontend converts minor units to display amounts for the seller.
- Currency conversion, when it is built in v0.8, converts between minor
  unit amounts with a stored exchange rate, and records the rate used.
