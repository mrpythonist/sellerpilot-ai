# Load and stress test (v1.5)

Date: 2026-12-11
Script: `scripts/load_test.py`
Method: in-process TestClient against a fresh SQLite database, one
registered user, one organization. Endpoints: `GET /health`,
`GET /health/ready`, `GET /api/v1/organizations`, and
`GET /api/v1/launch/organizations/{id}/metrics`. Each phase hits
each endpoint 25 times (100 requests per phase) at the stated
concurrency.

## Results

| Concurrency | Requests | Errors | Mean (ms) | p50 (ms) | p95 (ms) | p99 (ms) | Req/s |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 100 | 0 | 24.5 | 6.7 | 49.1 | 1251.9 | 40.8 |
| 5 | 100 | 0 | 74.2 | 47.5 | 222.7 | 255.0 | 66.7 |
| 10 | 100 | 0 | 137.7 | 90.9 | 413.7 | 475.2 | 71.4 |
| 20 | 100 | 0 | 366.7 | 225.2 | 1247.9 | 1300.5 | 50.7 |
| 30 | 100 | 0 | 340.6 | 242.3 | 728.0 | 760.2 | 72.4 |
| 50 | 100 | 0 | 669.8 | 503.0 | 1338.3 | 1624.6 | 55.3 |
| 80 | 100 | 0 | 660.8 | 686.2 | 1192.5 | 1327.8 | 62.8 |

Total: 700 requests, 0 errors.

## Stress result

No breaking point was found up to concurrency 80. The stress rule
was to stop when the error rate passed 5 percent or p95 passed
2000 ms; neither happened. The highest p95 recorded was 1338.3 ms
at concurrency 50.

## What this does not prove

- The test ran on a small single-node VM against SQLite, in
  process. It says nothing about production capacity, about
  PostgreSQL under load, about Redis, or about a deployment with a
  load balancer.
- Latency grows with concurrency: p95 goes from 49.1 ms at
  concurrency 1 to about 1200 ms at concurrency 50 and 80. That is
  the shape of a single process with a SQLite database, not a
  capacity number to quote to a customer.
- The single 1251.9 ms request at concurrency 1 (the p99 and max in
  that phase) was the first request in the run, before the app had
  warmed up. It is reported, not removed.
- The endpoints tested are read endpoints and health checks. No
  agent run, sync, or write-heavy path was load tested. Those paths
  are slower by design (they do real work) and need their own test
  before any capacity claim.
