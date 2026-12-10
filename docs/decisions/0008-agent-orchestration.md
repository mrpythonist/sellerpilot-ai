# 0008 - Agent orchestration with LangGraph and LiteLLM

Date: 2026-12-10
Status: Accepted

## Context

Phase 4 adds five workflow agents (product research, competitor
intelligence, listing optimization, customer support, order
operations) alongside the three deterministic intelligence agents
from Phase 3 (inventory, profit, supplier). The workflow agents
need shared business context, persistent and traceable runs,
human approval before controlled actions, and a model provider
that works in tests without a live key.

## Decision

- LangGraph 0.6.7 orchestrates the five workflow agents. Each run
  is a seven-node state graph: load_context, analyze, decide,
  approval_gate, execute, verify, finalize. The checkpointer is an
  in-memory MemorySaver shared by the process.
- LiteLLM 1.100.4 routes model calls. With no API key configured,
  or when the configured model is `stub`, the router uses a
  deterministic stub provider that returns template JSON built
  only from its inputs and labels itself as the stub provider.
- The three deterministic agents run the Phase 3 intelligence
  modules directly, without a graph and without a model call.
  Profit always comes from the deterministic profit module, never
  from a language model.
- `agent_id` in agent_configs, agent_runs, and permissions stores
  the registered agent name (for example `product_research`), not
  the `agents.id` UUID. The registry is the source of truth for
  which agents exist; the `agents` table is a seeded copy of it.
- Every run is persistent and traceable: agent_runs, agent_run_steps
  (one row per graph node), agent_tool_calls, decisions, approvals,
  and execution_history. The database rows are the durable record.
- The approval gate uses a LangGraph interrupt. A run that needs
  approval pauses with status `waiting_approval` and resumes only
  when a human approves or rejects it. If no checkpoint exists on
  resume (for example after a process restart), the engine falls
  back to the stored decision and approval rows and executes from
  them.
- Permission checks run in this order: emergency stop, agent
  permission level (most restrictive of config and per-action
  rows), spending limit, approval granted. Plan limits and usage
  quotas are not enforced here; billing and usage metering are
  v1.2 work.
- Publishing a listing draft and sending a customer message are
  methods on BaseAdapter. No adapter implements them yet; they
  raise NotSupportedError, and the engine records the attempt as
  not supported instead of pretending it happened.
- Token use is tracked per run: the model router accumulates
  tokens, tool calls record their tokens, and the run total is the
  sum. A run that would exceed its token budget stops with
  `token_budget_exceeded`.
- Timeouts are checked at the start of every graph node. A run
  that exceeds its timeout is recorded as `timed_out`.
- Handler failures in the analyze node are retried up to the
  configured retry limit, then recorded with an error code.
  Failed and timed out runs can be retried as a new run with the
  same inputs.

## Alternatives considered

- LangGraph with a Postgres checkpointer: durable checkpoints
  across restarts, but needs a managed Postgres checkpointer
  store and more setup. Deferred: the database rows already
  carry the durable record, and the resume-from-database fallback
  covers restarts.
- Dramatiq for agent dispatch: rejected in decision 0001; Celery
  stays the background worker, with agent runs on the `agents`
  queue.
- A per-agent state store: rejected. One shared business context
  per organization, built from counts and stored facts only, so
  agents cannot drift apart or copy buyer PII into their own
  state.

## Consequences

- Live agent runs need a real LLM API key (Aqib-only) and a live
  marketplace test account. Until then, runs are verified with
  the stub provider only, and that is recorded in PROJECT_STATUS.
- The in-memory checkpointer does not survive a process restart;
  the resume-from-database fallback is the recovery path, and it
  is covered by the approval tests only through the normal
  checkpoint path, not through a restart.
- langgraph 0.6.7, langgraph-checkpoint 2.1.2, and langgraph-sdk
  0.2.15 have known advisories (PYSEC-2026-83, PYSEC-2026-1527,
  PYSEC-2026-2573, PYSEC-2026-2574, PYSEC-2026-2575,
  PYSEC-2026-4240). Their fixes need langgraph 1.x (currently a
  release candidate) and checkpoint 3.x/4.x, so they are recorded
  as a known limitation, not upgraded in this phase.
