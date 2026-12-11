# Approvals and the Approval Centre

## What needs approval

- Publishing a listing change.
- Sending a customer message.
- Refunding, cancelling, or changing an order.
- Placing a purchase order with a supplier.
- Changing a price.
- Switching a supplier.

Approval-based ordering means exactly that: the agent recommends and prepares, the seller
approves, and only then does anything execute. Execution re-checks the permission engine
(emergency stop, permission level, spending limit, approval) at execution time, so an approval
granted before a stop or a limit change does not slip through.

## How approval works

1. An agent or workflow creates a decision record with trigger, evidence, data sources,
   analysis, recommendation, confidence, estimated financial impact, risk, and required
   permission.
2. A pending approval appears in the Approval Centre (`/approvals`).
3. A manager or owner approves or rejects it. The decision, the approver, and the time are
   stored.
4. On approval, the action executes through the adapter. If no adapter supports the action,
   the attempt is recorded as `not_supported`, the decision is marked unverified, and nothing
   is claimed as done. Listing publishing and customer message sending are in this state today.
5. After execution, the result is verified by re-reading stored rows, and the verification
   result is stored on the decision.

## Sensitive customer support cases

Refunds, disputes, and legal cases are escalated at once and are never auto-sent. They wait
for a human in the Approval Centre. The support agent drafts; a human sends.
