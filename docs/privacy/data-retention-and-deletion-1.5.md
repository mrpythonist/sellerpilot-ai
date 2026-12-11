# Data retention and deletion (v1.5)

## Retention policies

A retention policy covers one category of operational data for one
organization: `audit_logs` or `integration_logs`. Each policy has a
`retain_days` value (default 365) and an enabled flag. The retention
task (`run_data_retention`, daily via Celery Beat) and the manual
endpoint `POST /api/v1/organizations/{id}/retention/run` delete log
rows older than the policy. The endpoint returns the rows deleted
per category.

Retention never deletes business records. Orders, invoices,
products, stores, agent runs, decisions, and approvals are never
touched by retention. The only rows retention deletes are log rows,
and the deletion is recorded in the audit log itself (the
`retention_run` entry, which is recent and therefore survives the
purge it records).

## Data export

An owner can export the organization's data with
`POST /api/v1/organizations/{id}/data-export`. The export returns
the organization, the members with roles, the stores, the products,
the orders, the subscription status, and the invoices, plus a count
per section including the audit log rows. The request is recorded in
`data_export_requests` with the counts, so an export is auditable.
Only an owner can export; an admin gets 403.

## Data deletion

An owner can hard delete the organization with
`POST /api/v1/organizations/{id}/delete`, with body
`{"confirm": "DELETE", "export_verified": true}`. Both fields are
required: the caller must type DELETE and confirm an export was
verified first. The endpoint deletes every tenant row for the
organization, in foreign-key order (children before parents,
including child tables without their own `organization_id`, which
are deleted through their parent), then the organization row, and
returns a verification result.

Users are never deleted: a user may belong to other organizations.
Deleting an organization removes the memberships, not the people.

## Deletion verification

`verify_organization_deleted` checks every tenant table for
remaining rows after a delete. The Phase 9 test suite deletes an
organization that has a store, a product, and audit history, then
asserts the verification reports `fully_deleted` true,
`organization_deleted` true, and an empty `remaining_tables` map,
and that reading the organization afterwards returns 404. The
deletion path is covered by that test, not by an assumption.

## What deletion does not do

- It does not delete data held by marketplaces, Stripe, or any
  other provider. Those are separate systems with their own
  deletion processes.
- It does not delete the audit rows of the deletion itself from
  other organizations, because there are none: audit rows are
  tenant scoped and deleted with the organization.
- It cannot be undone. There is no soft delete and no recycle bin
  for an organization. The export-first requirement exists for
  exactly that reason.
