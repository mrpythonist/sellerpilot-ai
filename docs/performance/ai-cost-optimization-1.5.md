# AI cost optimization (v1.5)

## What exists

- **Monthly token budget per organization** (`ai_cost_budgets`
  table): `monthly_token_budget` (default 100000), `per_run_token_cap`
  (default 10000), `monthly_spend_cap_minor`, `price_per_million_tokens_minor`,
  `preferred_model`, `fallback_model`, `enforce_budget` (default true).
- **Monthly enforcement.** Starting an agent run checks the stored
  token usage for the current month (the sum of `tokens_used` on the
  organization's agent runs). When enforcement is on and the usage
  is over the budget, the run is refused with 403 and a reason
  naming the budget. A daily Celery task, `enforce_ai_budgets`,
  disables the agent configs of organizations over budget; a seller
  re-enables them by raising the budget.
- **Per-run cap.** The agent config endpoint refuses a
  `token_budget` above the organization's per-run cap with 400,
  instead of silently lowering it, so the seller sees the limit.
- **Model routing under a budget.** `route_model_for_budget`
  returns the preferred model. With no live LLM key the preferred
  model is the stub either way, so routing never sends a real call
  to a model the seller did not choose.
- **Spend estimate.** When a price per million tokens is
  configured, the budget check returns an estimated spend in minor
  units. The estimate is labelled as an estimate. With the stub
  provider the real spend is always zero.

## What does not exist

- **No live LLM cost.** No LLM API key is configured, no live model
  call has been made, and every token count in the system is a stub
  count. There is no real AI cost to optimize, only a budget
  structure waiting for a real provider.
- **No provider bill.** The spend cap is an estimate from a
  configured price. It is not read from any provider, and it cannot
  be, until a provider account exists.
- **No automatic model downgrade.** When the budget is tight, the
  platform blocks new runs; it does not silently switch to a cheaper
  model, because a silent switch would change the quality of the
  seller's decisions without telling them.

## Verified live (2026-12-11)

The budget endpoints were exercised against a live uvicorn server
on a scratch SQLite database (one organization, zero agent runs,
stub provider only), not just in the test suite:

- `GET /ai-cost-budget` before any budget was set: 200, defaults
  (monthly token budget 100,000, per-run cap 10,000, provider stub,
  `allowed: true`). Note the GET itself creates the default row:
  `check_ai_budget` uses `get_or_create_budget`, so opening the
  budget page is what creates the row, matching the defaults
  section above.
- `PATCH /ai-cost-budget` with monthly token budget 50,000, per-run
  cap 5,000, monthly spend cap 100,000 minor: 200, and the values
  persisted on a following GET.
- `POST /ai-cost-budget/enforce`: 200, `over_token_budget: false`,
  `tokens_used: 0`, `disabled_agents: []`.
- Per-endpoint timing, 50 sequential requests: mean 9.31 ms,
  p50 6.66 ms, p95 37.95 ms, max 40.21 ms (see
  [api-performance-1.5.md](api-performance-1.5.md)).

Existing tests in `apps/api/tests/test_phase9.py` also cover the
budget: the default and per-run cap are enforced on config, new
runs are blocked when the monthly budget is spent, and enforcement
disables over-budget configs. No backend code was changed for cost
optimization in this workstream: no bug was found.

## Defaults and their meaning

A new organization has no budget row until the seller opens the AI
cost budget page, which creates one with the defaults. No row means
no enforcement: the default budget only binds once the seller sets
it. That is deliberate. A seller who never touches the budget is
not blocked by a limit they never agreed to, and the plan-level
`ai_tokens_per_month` limit from v1.2 still applies.
