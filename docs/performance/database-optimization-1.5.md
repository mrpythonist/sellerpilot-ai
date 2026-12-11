# Database optimization (v1.5)

## What was added

Migration 0009 adds 8 composite indexes on the hottest tenant
queries, each `CREATE INDEX IF NOT EXISTS` so the migration is safe
to re-run:

- `ix_agent_runs_org_status` on `agent_runs (organization_id, status)`
- `ix_sync_runs_org_status` on `sync_runs (organization_id, status)`
- `ix_products_org_status` on `products (organization_id, status)`
- `ix_orders_org_created` on `orders (organization_id, created_at)`
- `ix_integration_logs_org_created` on `integration_logs (organization_id, created_at)`
- `ix_notifications_org_created` on `notifications (organization_id, created_at)`
- `ix_decisions_org_execution` on `decisions (organization_id, execution_status)`
- `ix_usage_records_org_metric` on `usage_records (organization_id, metric)`

All 8 were verified present on the scratch PostgreSQL 16 database
after `alembic upgrade head` (0001 through 0009 applied cleanly,
102 tables, 138 indexes).

## Why these

Every one of these queries is a list or a count scoped by
organization, which is the shape of nearly every read in the
application: the dashboard, the agent run list, the sync run list,
the product list, the order list, the integration logs, the
notification list, the decision list, and the usage dashboard. The
single-column `organization_id` indexes that already existed help
the first filter; the composite index helps the second filter and
the sort without a separate scan.

## Measured evidence (2026-12-11)

Method: a scratch PostgreSQL 16 database (`sellerpilot_perf_test`,
dropped afterwards), migrations 0001-0009 applied, seeded with
synthetic rows only: 10 organizations, 50,000 products, 40,000
orders, 20,000 sync runs, 60,000 integration logs, 20,000 agent
runs, 10,000 decisions, 30,000 notifications, 1,440 usage records.
Each hot query was run as `EXPLAIN (ANALYZE, BUFFERS)` three times
against one organization and the median taken, first with the 0009
indexes present, then with the 8 indexes dropped (the pre-0009
state, where only the single-column `organization_id` indexes
existed), then the indexes were recreated. Status values were
assigned with a hash of the row number so they are spread across
organizations instead of correlating with them.

| Query | With 0009 (ms) | Without 0009 (ms) | Ratio | Sort? with / without |
| --- | --- | --- | --- | --- |
| agent_runs, org + status = completed, recent 20 | 0.273 | 1.044 | 3.8x | yes / yes |
| sync_runs, org + status = failed, recent 20 | 0.415 | 0.891 | 2.1x | yes / yes |
| products, org + status = active, recent 20 | 1.991 | 2.247 | 1.1x | yes / yes |
| products, org + status = active, count | 1.307 | 1.732 | 1.3x | no / no |
| orders, org, recent 20 | 0.030 | 1.808 | 60x | no / yes |
| integration_logs, org, recent 20 | 0.036 | 0.079 | 2.2x | no / no |
| notifications, org, recent 20 | 0.034 | 0.094 | 2.8x | no / no |
| decisions, org + execution_status = pending, recent 20 | 0.189 | 0.313 | 1.7x | yes / yes |
| usage_records, org + metric = agent_executions | 0.048 | 0.036 | 0.7x | yes / yes |

Read the ratios, not the absolute milliseconds: everything is under
3 ms at this scale (221,440 rows total), so the absolute numbers are
cache noise. The durable evidence is the plan shape. The
`(organization_id, created_at)` indexes are the clear winners: the
orders query goes from a bitmap index scan on the single-column org
index plus a top-N sort over ~3,937 rows (687 buffers touched) to an
index scan backward on `ix_orders_org_created` with no sort at all
(20 buffers touched). The `(organization_id, status)` indexes help
filtering and counting but do not remove the sort, because they do
not include `created_at`: the agent run, sync run, product, and
decision list queries still sort, over a smaller filtered set.

Reproducibility: the benchmark was repeated after the build VM was
replaced mid-task (PostgreSQL reinstalled, same 16.16). The second
run gave the same conclusions with slightly different ratios
(orders 98x, agent runs 3.6x, sync runs 2.5x, products recent 1.5x,
products count 2.3x, integration logs 5.3x, notifications 8.5x,
decisions 2.4x, usage records 0.7x). The table above reports the
first run; no conclusion changed between runs.

Index sizes on the seeded database: `ix_orders_org_created` 2,288
KB, `ix_integration_logs_org_created` 3,000 KB,
`ix_notifications_org_created` 1,496 KB, `ix_products_org_status`
416 KB, `ix_agent_runs_org_status` 168 KB,
`ix_sync_runs_org_status` 176 KB, `ix_decisions_org_execution`
96 KB, `ix_usage_records_org_metric` 40 KB.

## Two findings

- `ix_usage_records_org_metric` is redundant. The table already has
  the unique constraint `uq_usage_org_metric_period` on
  `(organization_id, metric, period)`, whose first two columns serve
  an org-plus-metric lookup exactly as well: the plan is identical
  with and without the new index (same cost, same sort over 24
  rows) and the measured time is unchanged (0.048 ms with, 0.036 ms
  without, within noise on a 1,440-row table). The index costs 40 KB
  and a write on every usage row for no measured benefit. It is left
  in migration 0009; removing it is a one-line follow-up migration
  if the coordinator agrees.
- `ix_products_org_status` barely helps the product list query
  (1.991 ms vs 2.247 ms): the list orders by `created_at`, which the
  index does not contain, so the query still sorts ~3,500 matching
  rows. It does help the status count (index-only scan, 1.3x). If
  the product list ordering matters at larger scale, the index to
  add is `(organization_id, status, created_at)`, not a second
  filter-only index. That change was not made here: it is a
  follow-up, not a correction to 0009.

## What was not done

- No query was rewritten. No slow query was found in the seeded
  data: every hot query is under 3 ms with the indexes, and the
  slowest without them (products, 2.2 ms) is slow because of the
  sort, not because of a bad query shape.
- No pgvector index work: embeddings are not used by any query yet,
  and adding an index for a query that does not exist would be
  guessing.
- No connection pooling change. The application uses one session
  per request through SQLAlchemy. Pool sizing belongs with the
  production host, which does not exist yet.
- No partitioning or archiving. The retention policy purges old log
  rows; business tables grow without an archive strategy until
  there is real data to plan around.
