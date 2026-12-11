# Production readiness checklist

Every item below is OPEN unless marked done. Nothing on this list is claimed as done on the
strength of code alone; each item needs the real-world step named next to it.

## Infrastructure

- [ ] Production host. No host exists. Needed: a host or cloud account with the runbook
  followed end to end.
- [ ] Production database. No managed PostgreSQL exists. Needed: a managed PostgreSQL 16
  instance with backups enabled.
- [ ] Backups. No live backup exists. Needed: nightly dumps per `backup-restore.md`, plus one
  restore test.
- [ ] Domain configuration. No domain exists. Needed: a registered domain pointed at the host.
- [ ] SSL configuration. No certificate exists. Needed: TLS on the domain, with renewal
  automated and monitored.
- [ ] Secret store. No secret store exists. Needed: a store holding `SECRET_KEY`,
  `TOKEN_ENCRYPTION_KEY`, Stripe keys, OAuth credentials, and the LLM key.
- [ ] Docker build verified. Dockerfiles and Compose exist but no image has been built and no
  Compose run has been verified, because Docker is not installed on the build VM.

## Integrations and billing

- [ ] Real marketplace test accounts. No eBay, Amazon SP-API, Shopify, or supplier test account
  exists. Needed: at least one per prioritized marketplace, with a verified sync.
- [ ] Live LLM key. No key exists. Needed: a key for the chosen provider, with cost limits and
  a verified live agent run.
- [ ] Live Stripe test key. No key exists. Needed: a test key, plan prices set, Stripe price
  ids configured, and a test subscription with a matching invoice.
- [ ] Real mailer. No mailer exists. Needed: SMTP with a verified sender domain, and a real
  verification email received.
- [ ] Plan prices set. Prices are not set. Needed: Aqib sets the four plan prices.

## Operations

- [ ] Monitoring. Code exists: health endpoints, a metrics endpoint, error tracking hooks.
  No live monitoring provider is connected. Needed: a provider wired to the metrics and health
  endpoints.
- [ ] Error alerting. Code exists: alert rules evaluated against stored data, notified through
  the notification engine. No live alerting provider is connected. Needed: a provider and a
  verified test alert.
- [ ] Celery Beat schedules. Tasks exist; no Beat schedule exists in the repository. Needed: a
  deployment Beat schedule for daily summaries, weekly reports, downgrades, alert checks, and
  scheduled agent work.
- [ ] Log aggregation. Structured JSON logs exist. No aggregator is connected. Needed: a log
  destination with retention.

## Legal and launch

- [ ] Lawyer-reviewed Terms of Service. A draft exists in `docs/legal/terms-of-service.md`
  and on `/terms`. Needed: lawyer review and a final version.
- [ ] Lawyer-reviewed Privacy Policy. A draft exists in `docs/legal/privacy-policy.md` and on
  `/privacy`. Needed: lawyer review and a final version.
- [ ] Data processing disclosures finalized. A draft exists in
  `docs/legal/data-processing.md` and on `/data-processing`. Needed: lawyer review.
- [ ] Closed beta sellers recruited. No beta seller exists. Needed: real sellers with real
  stores.
- [ ] Launch announcement. Nothing announced. Needed: a launch post only after the items
  above are done.

## Done in code (not a launch approval)

- Onboarding workflow, support workflow, demo environment, pricing page, landing page,
  product documentation, support documentation, monitoring code, alerting code, and the
  beta-readiness report. These are built and tested; they do not make the product
  production-ready.
