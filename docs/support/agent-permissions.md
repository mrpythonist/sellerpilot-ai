# Agent permissions

## Permission levels

Every agent action is checked in this order: emergency stop, permission level, spending limit,
then approval.

- **Observe.** The agent reads stored data and reports. It changes nothing.
- **Recommend.** The agent prepares a recommendation and a decision record. Nothing executes.
- **Draft.** The agent prepares drafts (listing drafts, support replies, purchase requests).
  Drafts change nothing until approved.
- **Approve.** The agent may approve its own low-impact actions within its spending limit.
  High-impact actions still need a human.
- **Execute.** The agent may execute approved actions within its spending limit.

Permissions are set per agent, per store, and per action. The defaults are conservative:
listing publishing defaults to draft, message sending defaults to draft, and order resolutions
default to recommend.

## Spending limits

Each agent has a spending limit in minor units. An action whose cost exceeds the limit is
refused at execution time, even after approval. The auto-execute limit defaults to 0, so
nothing executes without an explicit approval unless a seller configures otherwise.

## Emergency stop

An emergency stop blocks all agent execution for the organization at once. It is set from the
agents page or the API, it is audit logged, and it is checked before every other permission
rule. A stopped agent run is recorded as stopped, never as completed.

## Audit

Every permission decision, approval, execution, and stop is written to the audit log and to
the agent execution history, with the agent, the action, the permission checked, and the
result.
