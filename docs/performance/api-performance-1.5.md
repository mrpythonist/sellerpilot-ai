# API performance (v1.5)

Date: 2026-12-11

## What changed

Nothing in the API code changed for performance in this workstream.
No endpoint was rewritten, no query was changed, no cache was
added. There is therefore no before/after delta to report: the
numbers below are the baseline measured on the live server, and
the load-test numbers are the reference for the same code under
concurrency. Any future change should be measured against this
baseline with the same method.

## Method

A real uvicorn server (1 worker) on a scratch SQLite database in a
tempdir, driven over real HTTP on the loopback interface with
httpx. One registered user, one organization, no stores, no
products, no orders: the database holds one row per table except
the plan seeds. Each endpoint was requested 50 times sequentially
(no concurrency) and the mean, p50, p95, and max recorded. All 250
requests returned 200. The scratch database was deleted afterwards.
The script that produced these numbers is a scratch script, not a
repo script; the repeatable load test is `scripts/load_test.py
--live` (see [load-stress-testing-1.5.md](load-stress-testing-1.5.md)).

## Results

| Endpoint | Requests | Mean (ms) | p50 (ms) | p95 (ms) | Max (ms) |
| --- | --- | --- | --- | --- | --- |
| GET /health | 50 | 1.37 | 1.31 | 1.75 | 1.98 |
| GET /health/ready | 50 | 1.92 | 1.92 | 2.66 | 3.52 |
| GET /api/v1/organizations | 50 | 3.96 | 3.76 | 5.77 | 7.15 |
| GET /api/v1/launch/organizations/{id}/metrics | 50 | 12.31 | 10.00 | 17.30 | 55.81 |
| GET /api/v1/organizations/{id}/ai-cost-budget | 50 | 9.31 | 6.66 | 37.95 | 40.21 |

Read the p50 column as the steady state and the p95/max columns as
the honest spread. The launch metrics endpoint has one 55.81 ms
request in 50 (first-hit warmup on an endpoint that aggregates
several tables). The AI cost budget endpoint has a wider spread
(p50 6.66 ms, p95 37.95 ms): it sums `tokens_used` over the
organization's agent runs on every call, so its cost grows with
the organization's run history, and the first calls in the run
were the slow ones. At one organization with zero agent runs this
is a few milliseconds; it is the endpoint most likely to degrade
as data grows, because the sum has no covering index on
`(organization_id, tokens_used)` and no cached monthly total.

## Reference: the same endpoints under concurrency

From the live-server load test
([load-stress-testing-1.5.md](load-stress-testing-1.5.md)), the
same four endpoints mixed together at increasing concurrency:
p95 37.9 ms at concurrency 1, 154.3 ms at 5, 403.7 ms at 10,
1006.1 ms at 20, 1497.8 ms at 30, and 2186.5 ms at 50, with 0
errors in 600 requests. Throughput peaked at 93.4 req/s at
concurrency 5 and fell to 34.1 req/s at 50. That is one uvicorn
worker on SQLite, not a capacity claim.

## What was not measured

- No endpoint was measured against PostgreSQL, or with real data
  volumes (the per-endpoint run above used a near-empty database).
  The database optimization evidence in
  [database-optimization-1.5.md](database-optimization-1.5.md)
  covers the query plans at 221,440 seeded rows instead.
- No write endpoint was timed (register, login, create
  organization, create agent run, sync). The load test covers
  reads and health checks only.
- No authenticated endpoint was measured under concurrency with a
  realistic token mix. All load-test requests reused one token.
- No cold-start time was measured. The uvicorn process took about
  a second to report healthy on this VM, but that was not timed
  formally.
