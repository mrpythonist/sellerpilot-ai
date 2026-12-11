# 0013. Production scale and enterprise (v1.5)

Date: 2026-12-11
Status: accepted, implemented in v1.5

## Context

Phase 9 is the final phase. It has to make the platform reliable and
enterprise-ready in code, and it has to end with an honest verdict
about whether the platform is production ready. The known open
conditions (no live LLM key, no live marketplace or supplier account,
no live Stripe keys, no real mailer, no production host, domain, or
TLS, no live monitoring provider, no lawyer review, no real sellers,
Docker builds unverified, in-memory checkpointer and rate limiting)
cannot be closed by code. A final phase that declared the platform
production ready on the strength of local tests would be a false
claim, so the review is designed to fail honestly.

## Decision

- Build the enterprise features as code on the existing foundations:
  teams on organizations and memberships (v0.3), custom roles on the
  permission engine (v1.0), organization settings as one row per
  organization, advanced audit reports on the audit log (v0.3),
  enterprise usage limits as overrides that apply only on the
  enterprise plan (v1.2), integration management as per-provider
  settings over the adapter framework (v0.4), advanced billing as a
  billing profile plus invoice approval over the billing service
  (v1.2), and support workflows as SLA policies plus assignment over
  the support workflow (v1.3.1).
- Reliability work is measured locally and reported with its limits:
  the load test runs in-process against SQLite on a small VM, the
  backup test restores a local database, and the database indexes are
  added for the hottest tenant queries. None of this is presented as
  production-scale capacity.
- AI cost optimization is budgets, quotas, model routing, and token
  caps in code, enforced against stored stub token counts. No live
  LLM cost exists to optimize, and the spend figure is an estimate
  from a configured price, labelled as such.
- The security audit is a self-audit in code and tests, run by
  scripts/security_audit.py. It is not a penetration test, and the
  audit document says so.
- Data retention purges log rows only, never business records. Data
  deletion is a hard delete of every tenant row, verified by a test
  that checks the data is gone, and it requires an export first.
- The production-readiness review is computed from 14 GO conditions
  and stored with its verdict. In v1.5 the verdict is NO-GO, with
  every condition open and assigned to Aqib. "Production monitoring
  operational" is left unticked: monitoring code exists, but no live
  monitoring provider is connected.

## Consequences

- v1.5 is partial by design in the same way v1.3 was: 32 of 34 items
  are done in code, tests, and docs; "Production monitoring
  operational" stays unticked, and "Final production-readiness
  review" is ticked only as "review completed, verdict NO-GO".
- The dependency audit records 10 advisories (6 in the langgraph
  stack, carried from Phase 4, and 4 new orjson advisories with no
  fix version listed). Nothing is claimed to have zero
  vulnerabilities. Upgrading langgraph to a 1.x release candidate is
  still not done, for the same reason as in Phase 4: it is a major
  version change with a release-candidate fix, and the orjson
  advisories have no published fix to upgrade to.
- Worker scaling is configuration and documentation, not a live
  scaled deployment. Celery Beat schedules for retention and budget
  enforcement are declared in the app config and need Beat running
  in deployment.
