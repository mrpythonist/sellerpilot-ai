# 0012 - Advanced intelligence uses transparent statistics, not machine learning

Date: 2026-12-11
Status: accepted

## Context

Phase 8 (v1.4, v1.4.1) adds demand forecasting, trend detection,
supplier risk prediction, sentiment analysis, and dropshipping
intelligence. The product spec calls these "advanced" capabilities,
and the natural reading of "advanced forecasting" is a machine
learning model. No training data, no model serving infrastructure,
no model evaluation, and no live model key exist in this project,
and inventing a model claim would violate the project's own honesty
rules: every displayed figure must come from real stored data, and
unavailable data is marked unavailable rather than estimated.

## Decision

Forecasting is transparent statistics only:

- Moving average: the mean of the last 7 daily unit totals,
  multiplied by the horizon in days.
- Linear trend: a least squares fit on the daily totals; the
  forecast is the fitted value for the coming days.
- Seasonal naive: for each coming day, the mean of the same weekday
  in the stored history.

Every forecast stores its method, its inputs (including the daily
series summary, slope and intercept, or weekday means), a 95
percent interval from the residual standard deviation, and a
confidence score from the coefficient of variation. Any forecast
can be recomputed by hand from the stored orders.

A forecast needs at least 14 days with orders in the last 30 days.
With less history, the forecast is stored as unavailable with the
reason stated, never with an invented number. Inventory forecasting
reuses the Phase 3 velocity and the stored available stock.

Sentiment is a deterministic lexicon score, documented as such in
the code and the API: fixed positive and negative word lists,
score (positive minus negative) divided by (positive plus
negative), labelled positive at 0.2 or above, negative at minus
0.2 or below, neutral otherwise. It is not NLP understanding and
no live model is involved. With no stored review or message text
containing a lexicon word, sentiment is unavailable.

Supplier risk is a deterministic rule score from the Phase 3
reliability score plus recorded price increases, stock-outs, and
shipping changes in the last 90 days, plus the discontinued
candidate flag. Every contributing fact is listed in the result.

## Consequences

- Forecasts are honest but simple: they do not capture promotions,
  seasonality beyond the weekday mean, or market shocks, and the
  confidence interval says so when the series is volatile.
- The forecasting module (`app/advanced/forecasting.py`) is the
  only place that computes a forecast, mirroring the rule that only
  `app/intelligence/profit.py` computes profit.
- Multi-agent planning (`app/advanced/planning.py`) is a layer on
  top of the Phase 5 workflows, not a new orchestration engine:
  steps run in dependency order through `run_workflow`, and a step
  that needs a state change still waits for human approval inside
  its workflow.
- Optimization suggestions are recommendations only. Generating
  them never changes a rule, a workflow, or a permission; applying
  one only records that the seller acted on it.
- Dropshipping monitoring uses stored supplier history and CSV
  data only. There is no live supplier API, and the Phase 2
  AliExpress decision (0004) stands: no AliExpress adapter exists.
- Supplier switching is approval-based, following the Phase 5
  switch path: a persistent Decision and Approval are created, the
  permission check runs again at execution time, and only then does
  the stored mapping change. The supplier intelligence agent's
  default permission is Recommend, so a switch needs the seller to
  grant Execute first, exactly as in Phase 5.
