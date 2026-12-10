# 0009 - Automation and decision engine

Date: 2026-12-11
Status: Accepted

## Context

Phase 5 adds automation on top of the Phase 4 agent workforce:
workflows in which several agents collaborate on one business
situation, a shared decision engine, a business rule engine,
purchase orders, and listing change operations. The rules from
Phase 4 still apply: no state change without a human approval and
a permission check, profit and financial impact only from the
deterministic profit module, no invented data, and every attempted
execution that no adapter supports is recorded as not supported.

## Decision

- Workflows live in `apps/api/app/automation/workflows.py`. A
  workflow is a named sequence of steps. A step delegates to one
  agent through the Phase 4 engine (`start_agent_run`, trigger
  `agent_handoff`) or runs a deterministic service function from
  the inventory or listing operations modules. Every step in a run
  shares one correlation id, so the whole collaboration is
  traceable. Steps and their delegated agent run ids are stored in
  `workflow_steps`.
- The shared decision engine is `apps/api/app/automation/decisions.py`.
  It creates a persistent `Decision` row with trigger, evidence,
  data sources, analysis, recommendation, confidence with its
  reason, estimated financial impact, risk, required permission,
  execution status, and verification result, and an `Approval` row
  when the recommendation needs a state change. Financial impact
  is calculated by the caller with the deterministic profit module;
  the decision engine only stores it, it never invents it.
  Confidence is the share of expected evidence that is present;
  missing evidence lowers confidence and is named in the reason.
- The business rule engine is `apps/api/app/automation/rules.py`.
  A rule has a trigger type and a small JSON condition (`field`,
  `op`, `value`, with `all`, `any`, and `not` composition). A
  missing field never matches. A rule only starts a workflow; it
  never executes a state change. Events are stored first in
  `automation_events` and deduped on a hash of organization, event
  type, source, and payload, so the same imported event never
  starts the same workflow twice.
- Purchase orders live in `purchase_orders` and
  `purchase_order_items`. The agent recommends and prepares; the
  seller approves in the Approval Centre; only then is the order
  marked ordered. An ordered purchase order is a record inside
  SellerPilot: no adapter contacts a supplier, and the seller
  sends the order outside the system. Receiving records an
  inventory movement with reason `purchase` and updates the
  stored level. Spending limits and the emergency stop are
  re-checked at execution time, not only at approval time.
- Listing operations reuse the Phase 4 deterministic scorer and
  draft helpers. Scheduled analysis scores listings and prepares
  drafts for listings below the quality threshold (70). An approved
  publish is attempted through the store adapter; no adapter
  supports publishing yet, so the attempt is recorded as
  not supported, the draft is marked `publish_failed`, and the
  listing is left unchanged. A rollback is a new draft that
  restores the listing's current title and description; no
  provider supports a rollback endpoint, so the rollback draft
  must be approved and published like any other change, and the
  same adapter limit applies.
- Workflow approvals are separate from agent-run approvals. A
  workflow approval has no agent run to resume, so it is decided
  through `POST /api/v1/automation/approvals/{id}/approve|reject`,
  which executes the workflow's approved action through
  `execute_approved_workflow_action`. The decisions router's
  approval endpoints are only for approvals tied to a waiting
  agent run. The Approval Centre page routes by `agent_run_id`:
  null means a workflow approval.
- A supplier switch is a change to our own stored sourcing data:
  the old supplier's mapping for the product is removed and the
  alternative supplier's mapping is recorded. The supplier itself
  is never deleted and no adapter is contacted. The switch is
  verified by re-reading the mappings.
- A decision that needs no action still gets an execution history
  row, verified, with action `other` and result `none_required`,
  so verification can tell "verified as no action needed" apart
  from "never executed".
- Scheduled workflows run through Celery tasks
  (`run_automation_workflow`, `run_inventory_threshold_check`,
  `run_scheduled_listing_analysis`, `process_automation_event_task`).
  Beat wiring for the schedules is a deployment concern, not a
  code change, matching the Phase 4 scheduled research task.
- Automation settings default to enabled with an auto-execute
  limit of zero minor units, which means nothing executes without
  a human approval. Raising the limit never bypasses the
  permission engine or the emergency stop.

## Consequences

- Three workflows exist: `supplier_price_increase`,
  `inventory_reorder`, and `listing_optimization`. The supplier
  price increase workflow is the reference: supplier detection,
  profit recalculation, competitor price check, decision with
  alternatives (keep, switch, raise price), recommendation,
  approved execution, verification.
- Seven new tables in migration 0005, with row level security on
  the five tenant tables in PostgreSQL. `workflow_steps` and
  `purchase_order_items` have no organization id of their own;
  their tenant scope is their parent row.
- No live LLM call, no live marketplace action, and no supplier
  contact exist in this phase. The reference workflow is verified
  with the stub provider on seeded stored data only.
