# Load and stress test, live server (v1.5)

Date: 2026-12-11
Script: `scripts/load_test.py --live`
Method: a real uvicorn server (1 worker) started by the script on a
scratch SQLite database in a tempdir, driven over real HTTP on the
loopback interface with httpx. One registered user, one organization.
Endpoints: `GET /health`, `GET /health/ready`,
`GET /api/v1/organizations`, and
`GET /api/v1/launch/organizations/{id}/metrics`. Each phase hits
each endpoint 25 times (100 requests per phase) at the stated
concurrency. The scratch database is deleted when the script exits.

This is the live-server companion to
[load-test-1.5.md](load-test-1.5.md), which ran the same script
against the app in-process through TestClient. The two runs are
different measurements of the same code on the same VM, not two
takes of one run: the TestClient run found no breaking point up to
concurrency 80, this run found one at concurrency 50. The
difference is the transport (real HTTP through uvicorn plus a
single worker process versus in-process calls) and SQLite
contention under concurrent writers to the same file, not a code
change between the runs.

## Results

| Concurrency | Requests | Errors | Mean (ms) | p50 (ms) | p95 (ms) | p99 (ms) | Req/s |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 100 | 0 | 18.0 | 4.0 | 37.9 | 1086.8 | 55.6 |
| 5 | 100 | 0 | 51.7 | 24.6 | 154.3 | 232.6 | 93.4 |
| 10 | 100 | 0 | 116.3 | 75.8 | 403.7 | 478.7 | 82.7 |
| 20 | 100 | 0 | 320.0 | 200.2 | 1006.1 | 1060.1 | 55.6 |
| 30 | 100 | 0 | 521.8 | 247.2 | 1497.8 | 1566.9 | 49.4 |
| 50 | 100 | 0 | 1095.0 | 994.4 | 2186.5 | 2238.9 | 34.1 |

Total: 600 requests, 0 errors.

## Stress result

Breaking point at concurrency 50: p95 2186.5 ms passed the 2000 ms
rule with an error rate of 0.0 percent. Throughput peaked at
concurrency 5 (93.4 req/s) and fell from there: 82.7 at 10, 55.6 at
20, 49.4 at 30, 34.1 at 50. Latency grows with concurrency while
throughput falls, which is the shape of one uvicorn worker
serializing on a single SQLite database, not a capacity number to
quote to a customer.

Reproducibility: the run was repeated after the build VM was
replaced mid-task (PostgreSQL and Redis had to be reinstalled; the
load test itself does not use them). The second run gave the same
shape and the same breaking point: 600 requests, 0 errors, p95
40.2 ms at concurrency 1, 216.4 at 5, 518.6 at 10, 1074.5 at 20,
1370.3 at 30, and 2528.7 ms at 50, throughput peaking at 81.4
req/s at concurrency 10. Absolute latencies moved by tens of
percent between runs; the breaking point and the shape did not.

## What this does not prove

- The test ran on a small single-node VM against SQLite, one
  uvicorn worker, no load balancer, no managed database. It says
  nothing about production capacity, about PostgreSQL under load,
  about Redis, or about a multi-worker deployment.
- The single 1086.8 ms request at concurrency 1 (the p99 and max in
  that phase) was the first request in the run, before the app had
  warmed up. It is reported, not removed.
- The endpoints tested are read endpoints and health checks. No
  agent run, sync, or write-heavy path was load tested. Those paths
  are slower by design (they do real work) and need their own test
  before any capacity claim.
- No multi-host run, no Celery worker under load, and no sustained
  soak test were run. The breaking point above is a
  latency threshold on a 100-request phase, not a soak failure.

## Script fix made to run this

The `--live` mode was added to `scripts/load_test.py` for this run:
it starts uvicorn itself on the scratch database, waits for
`/health`, drives it with httpx, then terminates the server and
deletes the scratch database. The in-process TestClient mode is
unchanged and remains the default. One environment quirk had to be
worked around: httpx with `trust_env=True` fails on this VM because
the `NO_PROXY` list contains a bracketed IPv6 entry (`[::1]`) that
httpx cannot parse (`InvalidURL: Invalid port: ':1]'`). The live
mode creates its httpx clients with `trust_env=False`, which is
correct for loopback traffic anyway: it must never go through the
egress proxy.
