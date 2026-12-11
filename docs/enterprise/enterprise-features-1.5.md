# Enterprise features (v1.5)

All endpoints are under `/api/v1/organizations/{organization_id}`
and tenant scoped: a caller outside the organization gets 404. The
frontend `/enterprise` page shows teams, custom roles, integrations,
and the AI cost budget from stored data only. No enterprise customer
exists; these features hold configuration for the organization that
creates it, nothing more.

## Team management

Teams group members inside an organization. A team grants no access
by itself; membership in the organization is still required, and a
team member must already be an organization member. Create, list,
add member, list members, delete. Deleting a team deletes its
memberships, not the people. Teams exist so support requests can be
assigned to a named group and so reporting can be grouped later;
neither assignment nor reporting by team is built yet.

## Advanced role permissions

Built-in roles are unchanged (owner, admin, manager, operator,
viewer). A custom role is a named set of extra granular permission
keys, assigned to one membership. The effective permissions are the
built-in role keys plus the custom role keys, minus owner-only keys
when the member is not an owner. Unknown keys stored on a custom
role are ignored, never granted.

Granular keys: `billing.manage`, `billing.view`, `team.manage`,
`roles.manage`, `settings.manage`, `audit.view`, `audit.export`,
`integrations.manage`, `agents.execute`, `agents.configure`,
`data.export`, `data.delete`, `support.manage`, `support.assign`.
Owner-only: `data.delete`.

`GET /effective-permissions` returns the caller's role, custom role,
and effective permission list. Support request assignment checks
`support.assign` through this list, not just the built-in role.

## Organization settings

One settings row per organization: default currency, timezone,
language, support email, notification email, and weekly report day.
`GET` creates the row with defaults when none exists; `PATCH`
updates only the fields sent. An invalid weekly report day returns
400. Settings are admin-only to change, viewer-readable.

## Advanced audit reports

`GET /audit-report` filters the audit log by action, user, result,
and days (1 to 3650, default 30), capped at 500 rows, and returns
the entries plus a count per action. `GET /audit-report/export.csv`
returns the same rows as CSV, capped at 5000 rows, admin-only. The
audit log is append-only; reports read it, never rewrite it.

## Enterprise usage limits

An enterprise usage override sets a per-organization limit for one
metric: stores, products_monitored, agent_executions, ai_tokens,
workflow_executions, orders_processed, storage_mb, team_members.
The override is stored on any plan, but it is effective only on
the enterprise plan: on any other plan the plan limit applies, and
the list endpoint reports `effective` false. An expired override
does not apply. Overrides never raise a limit on a lower plan.

## Integration management

Per-provider settings for shopify, ebay, amazon, and supplier:
enabled, rate limit per minute, webhooks enabled, auto-sync
enabled. Disabling a provider stops new syncs for its stores; it
never deletes stored data or credentials. A per-provider rate limit
caps the token bucket below the provider default, never above it.
Defaults (no row) mean enabled with the provider default rate.

## Advanced billing

A billing profile per organization: billing email, billing name,
tax id, purchase order required, invoice approval required, and
dunning retry days (0 to 30). Invoice approval is a human gate:
when the profile requires approval, an invoice must be approved
(`POST /invoices/{id}/approve`, admin-only) before payment is
attempted. Approval never authorises a real charge: no prices are
set, so invoices total zero minor units. A void invoice cannot be
approved; an already-paid zero invoice can be approved as a record.

## Support workflows

SLA policies set first-response and resolution targets per support
category (billing, account, store_connection, agents, bug, feature,
refund, dispute, legal, other). `GET /sla-breaches` lists open
requests past their first-response target, computed from stored
rows. Support requests can be assigned to a member
(`POST /support-requests/{id}/assign`, requires `support.assign`);
assigning moves an open request to in progress. Targets are
recorded and reported. Nothing enforces a real response time,
because there is no support team yet: a breach is a stored fact,
not an alert to a team that does not exist.
