# Permission model

## Two layers

- **Organization roles** (owner, admin, manager, operator, viewer) decide who can do what in
  the product: manage members, change plans, run agents, approve actions, submit support
  requests.
- **Agent permissions** (observe, recommend, draft, approve, execute) decide what an agent may
  do, per agent, per store, and per action, with spending limits and an emergency stop.

## Check order

Every agent action is checked in this order:

1. Emergency stop. If set, nothing executes.
2. Permission level. The agent's level for that action must allow it.
3. Spending limit. The action's cost must fit the agent's limit.
4. Approval. If the action needs a human, a pending approval must have been approved.

The check runs at execution time, not only when the action was planned, so a stop or limit
change made after approval still blocks execution.

## Defaults

- Listing publishing: draft.
- Customer message sending: draft.
- Order resolutions: recommend.
- Auto-execute limit: 0 minor units.

A seller raises these only by explicit configuration, per agent and per store.

## Audit

Permissions, approvals, executions, stops, and limit changes are written to the append-only
audit log and to the agent execution history. The Permission and Policy Engine is the only
path to execution; no agent bypasses it.
