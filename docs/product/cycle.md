# The OBSERVE to REPORT cycle

Every agent workflow follows the same seven steps. Each step is stored, so a decision can be
audited from trigger to verification.

## 1. Observe

The agent loads business context from stored data: the seller profile, stores, products,
listings, orders, inventory, suppliers, customers, pricing rules, historical performance, and
agent execution history. Data that is unavailable is marked unavailable with reduced
confidence, never invented.

## 2. Analyze

The agent analyzes the context with its tools. Workflow agents call the deterministic
intelligence modules for research, profit, inventory, and supplier data. Profit analysis
always uses the deterministic profit formula.

## 3. Decide

The shared decision engine stores a decision record: trigger, evidence, data sources,
analysis, recommendation, confidence, estimated financial impact, risk, required permission,
execution status, and verification result. Confidence is the share of expected evidence
present, with missing evidence named.

## 4. Approve

Actions that publish, send, refund, cancel, order, or change a price wait in the Approval
Centre. A human approves or rejects. Execution re-checks the permission engine (emergency
stop, permission level, spending limit, approval) at execution time.

## 5. Execute

The approved action executes through the marketplace or supplier adapter. If no adapter
supports the action, the attempt is recorded as `not_supported` and the decision is marked
unverified. Nothing is claimed as done when it was not.

## 6. Verify

The result is verified by re-reading stored rows: the listing is unchanged or changed as
expected, the stock moved, the mapping updated. The verification result is stored on the
decision.

## 7. Report

The outcome appears in the execution history, the analytics dashboard, and the daily summary
and weekly report. Financial impact is summed only from stored decisions whose impact was
calculable; decisions without a calculable impact are counted separately, never guessed.

## Example: supplier price increase

1. Supplier Intelligence detects the change from a CSV import or sync.
2. Profit Intelligence recalculates margins deterministically.
3. Competitor Intelligence checks stored market prices.
4. The Decision Engine evaluates keep, switch, and raise price.
5. The seller receives a recommendation as a persistent decision.
6. Authorized actions execute after approval.
7. Results are verified by re-reading stored rows.
