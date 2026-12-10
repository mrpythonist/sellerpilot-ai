# Decision 0005: Deterministic profit formula (v0.8)

Date: 2026-12-10
Status: Accepted

## Context

Profit Intelligence must never let a language model invent a profit
figure. Every figure must be reproducible from stored inputs with a
named formula version.

## Decision

- Money is integer minor units with a currency code, as settled in
  v0.2. Rates are integer basis points (1 percent = 100 bps).
- Formula version `1`. One calculation, `calculate_profit`, is the
  only place the arithmetic lives. The API, the scenario simulator,
  and supplier comparison all call it.
- Inputs (all minor units unless noted): selling price `P`,
  product cost `C`, marketplace fee `M`, payment fee `Y`, shipping `S`,
  fulfilment `F`, packaging `K`, tax `T`, advertising `A`, return
  allowance `R`.
- Gross profit `G = P - C - M - Y - S - F - K`.
- Net contribution `N = G - T - A - R`.
- Total cost `Tcost = C + M + Y + S + F + K + T + A + R`.
- Margin `= N / P` (null when `P` is 0), stored in basis points.
- ROI `= N / C` (null when `C` is 0), stored in basis points. ROI is
  return on product cost, and the definition is recorded with every
  result so it cannot be read as return on total spend.
- Break-even price: fees that are a percentage of the selling price
  are `mkt_pct * P + mkt_flat` and `pay_pct * P + pay_flat`. All other
  inputs are fixed for the calculation. Break-even is
  `(C + S + F + K + T + A + R + mkt_flat + pay_flat) / (1 - mkt_pct - pay_pct)`,
  rounded up to the next whole minor unit. It is unavailable (null)
  when the denominator is zero or negative, because no price can
  break even then. Minimum selling price is the break-even price.
- Fees: a fee is either an explicit minor-unit amount supplied with
  the calculation, or derived from a stored fee rule (percent bps
  plus flat minor units) for a provider. An explicit amount wins.
  When neither exists, the fee is 0 and the assumption
  "no fee rule configured, fee treated as 0" is recorded.
- Tax: an explicit amount wins. Otherwise, if the organisation has
  a tax configuration, tax is `round(P * rate_bps / 10000)` and the
  assumption is recorded. Otherwise tax is 0 with an assumption.
- Currency conversion uses a stored exchange rate only. No rate
  means the conversion is unavailable, never guessed. Rates are
  entered by the seller (manual or CSV in a later version) with a
  source and an effective date.
- Every calculation is stored append-only in `profit_calculations`
  with inputs, assumptions, formula version, results, product,
  store, supplier, and who calculated it (`system`, `user`, or
  `agent`, never a language model). Scenarios are stored in
  `profit_scenarios` and reuse the same function.

## Consequences

- Two calculations with the same inputs always give the same
  result. The test suite checks three hand-computed examples
  (flat fees, percentage fees, and a loss) and the break-even
  derivation against the stored formula.
- Fee rates in the seeded fee rules are empty by default. No
  marketplace fee rate is claimed as verified, because fee rates
  change and differ by category and seller. The seller configures
  them, or supplies explicit fees per calculation.
