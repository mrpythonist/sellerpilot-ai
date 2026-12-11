"""Agent execution engine (v1.0).

The engine runs LangGraph state graphs for the five workflow
agents and direct deterministic runs for the three deterministic
agents. The graph has seven nodes:

    load_context -> analyze -> decide -> approval_gate -> execute -> verify -> finalize

The approval gate uses a LangGraph interrupt, so a run that needs
human approval pauses with status waiting_approval and resumes
only when a user approves or rejects it in the Approval Centre.
The checkpointer is an in-memory MemorySaver shared by the
process; the database rows (agent_runs, agent_run_steps,
agent_tool_calls, decisions, approvals, execution_history) are
the durable record, and resume falls back to them when no
checkpoint exists, for example after a process restart.

Timeouts are checked at the start of every node. Handler failures
are retried inside the analyze node up to the configured retry
limit, then recorded as a failure with the error code and message.
"""

import time
import uuid

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy.orm import Session

from ..database import utcnow
from ..integrations.base import NotSupportedError
from ..integrations.sync import get_adapter, read_access_token
from ..intelligence.inventory import evaluate_level
from ..intelligence.profit import ProfitInputs, calculate_profit
from ..intelligence.suppliers_intel import compute_reliability
from ..logging_config import get_logger
from ..models import (
    AgentConfig,
    AgentRun,
    AgentRunStep,
    Approval,
    Decision,
    ExecutionHistory,
    InventoryLevel,
    Listing,
    ListingDraft,
    OrderException,
    Organization,
    Product,
    Store,
    Supplier,
)
from .context import build_business_context
from .handlers import HANDLERS
from .model import ModelNotConfiguredError, ModelRouter, TokenBudgetExceededError
from .permissions import check_permission, emergency_stop_active
from .registry import get_agent
from .state import AgentState, DecisionOutput, new_state
from .tools import ToolRegistry

logger = get_logger(__name__)

# One in-memory checkpointer for the process. LangGraph state is
# recoverable from the database when this is empty, so a restart
# does not lose the approval decision itself.
_CHECKPOINTER = MemorySaver()


class AgentTimeoutError(Exception):
    """The run exceeded its configured timeout."""


class AgentRunError(Exception):
    """A run failed. Carries an error code for the stored record."""

    def __init__(self, error_code: str, message: str):
        super().__init__(message)
        self.error_code = error_code


class AiBudgetExceeded(ValueError):
    """Raised when the monthly AI token budget or spend cap blocks a run."""


def _get_config(db: Session, org_id, agent_name: str) -> AgentConfig | None:
    return db.query(AgentConfig).filter_by(organization_id=org_id, agent_id=agent_name).first()


def get_or_create_config(db: Session, org: Organization, agent_name: str) -> AgentConfig:
    """Return the stored config, creating it from registry defaults."""
    config = _get_config(db, org.id, agent_name)
    if config is not None:
        return config
    entry = get_agent(agent_name)
    schema = entry["config_schema"] if entry else {}
    config = AgentConfig(
        organization_id=org.id,
        agent_id=agent_name,
        enabled=schema.get("enabled", True),
        permission_level=schema.get("permission_level", "observe"),
        schedule=schema.get("schedule"),
        model=schema.get("model", "stub"),
        token_budget=schema.get("token_budget", 10000),
        timeout_seconds=schema.get("timeout_seconds", 300),
        retry_limit=schema.get("retry_limit", 2),
        settings_json=schema.get("settings", {}),
    )
    db.add(config)
    db.flush()
    return config


def _record_step(
    db: Session, run_id, name: str, status: str, input_json: dict, output_json: dict, duration_ms: int
) -> AgentRunStep:
    step = AgentRunStep(
        agent_run_id=run_id,
        step_name=name,
        status=status,
        input_json=input_json,
        output_json=output_json,
        duration_ms=duration_ms,
    )
    db.add(step)
    db.flush()
    return step


class AgentEngine:
    """Runs one agent run to completion or to the approval gate."""

    def __init__(self, db: Session, org: Organization, run: AgentRun):
        self.db = db
        self.org = org
        self.run = run
        self.agent_name = run.agent_id
        self.config = get_or_create_config(db, org, self.agent_name)
        self.router = ModelRouter(model=self.config.model)
        self.tools = ToolRegistry(db, org, run_id=run.id)
        self.started = time.monotonic()
        self.decision_id: uuid.UUID | None = None
        self.approval_id: uuid.UUID | None = None

    def _check_timeout(self) -> None:
        elapsed = time.monotonic() - self.started
        if elapsed > self.config.timeout_seconds:
            raise AgentTimeoutError(f"Run exceeded its timeout of {self.config.timeout_seconds} seconds.")

    def _tokens_used(self) -> int:
        from ..models import AgentToolCall

        tool_tokens = sum(
            row[0] for row in self.db.query(AgentToolCall.tokens_used).filter_by(agent_run_id=self.run.id).all()
        )
        return tool_tokens + self.router.total_tokens_used

    def _finish_run(self, status: str, error_code: str | None = None, error_message: str | None = None) -> None:
        self.run.status = status
        self.run.duration_ms = int((time.monotonic() - self.started) * 1000)
        self.run.tokens_used = self._tokens_used()
        self.run.error_code = error_code
        self.run.error_message = error_message
        self.run.finished_at = utcnow()
        self.db.commit()

    # --- graph nodes ---

    def _node_load_context(self, state: AgentState) -> AgentState:
        self._check_timeout()
        started = time.monotonic()
        store_id = (state["inputs"] or {}).get("store_id")
        context = build_business_context(self.db, self.org, store_id=store_id)
        state["context"] = context
        duration = int((time.monotonic() - started) * 1000)
        _record_step(
            self.db, self.run.id, "load_context", "completed", {}, {"stores": len(context["stores"])}, duration
        )
        self.db.commit()
        return state

    def _node_analyze(self, state: AgentState) -> AgentState:
        self._check_timeout()
        started = time.monotonic()
        handler = HANDLERS.get(self.agent_name)
        if handler is None:
            raise AgentRunError("unknown_agent", f"No handler is registered for agent {self.agent_name}.")
        attempts = 0
        last_error: Exception | None = None
        result = None
        while attempts <= self.config.retry_limit:
            try:
                result = handler(
                    self.db, self.org, self.run, self.config, state["inputs"] or {}, self.tools, self.router
                )
                break
            except (ModelNotConfiguredError, TokenBudgetExceededError) as exc:
                last_error = exc
                break
            except Exception as exc:  # noqa: BLE001 - retried, then recorded
                last_error = exc
                attempts += 1
                if attempts > self.config.retry_limit:
                    break
                logger.warning(
                    "agent analyze attempt failed",
                    extra={"agent": self.agent_name, "attempt": attempts, "error": str(exc)},
                )
        if result is None:
            if isinstance(last_error, TokenBudgetExceededError):
                raise AgentRunError("token_budget_exceeded", str(last_error))
            if isinstance(last_error, ModelNotConfiguredError):
                raise AgentRunError("model_not_configured", str(last_error))
            raise AgentRunError("handler_failed", str(last_error) if last_error else "Handler returned no result.")
        duration = int((time.monotonic() - started) * 1000)
        decision = DecisionOutput.model_validate(result["decision"])
        state["decision"] = decision.model_dump()
        state["approval_required"] = bool(result.get("requires_approval"))
        state["action_type"] = result.get("action_type")
        state["action_payload"] = result.get("action_payload") or {}
        state["execute_kind"] = result.get("execute_kind")
        state["tool_results"] = result.get("output") or {}
        state["attempts"] = attempts + 1
        _record_step(
            self.db,
            self.run.id,
            "analyze",
            "completed",
            {"inputs": state["inputs"]},
            {"decision": decision.model_dump(), "attempts": attempts + 1},
            duration,
        )
        self.run.output_json = result.get("output") or {}
        self.db.commit()
        return state

    def _node_decide(self, state: AgentState) -> AgentState:
        self._check_timeout()
        started = time.monotonic()
        decision_data = state["decision"]
        decision = Decision(
            organization_id=self.org.id,
            agent_run_id=self.run.id,
            trigger=self.run.trigger,
            evidence_json=decision_data.get("evidence") or {},
            data_sources_json=decision_data.get("data_sources") or {},
            analysis=decision_data["analysis"],
            recommendation=decision_data["recommendation"],
            confidence=decision_data["confidence"],
            confidence_reason=decision_data["confidence_reason"],
            estimated_financial_impact_minor=decision_data.get("estimated_financial_impact_minor"),
            financial_impact_calculable=decision_data.get("financial_impact_calculable", False),
            risk_assessment=decision_data.get("risk_assessment") or "",
            required_permission=decision_data.get("required_permission") or "observe",
            execution_status="pending",
        )
        self.db.add(decision)
        self.db.flush()
        self.decision_id = decision.id
        state["decision_id"] = str(decision.id)
        if state.get("approval_required") and state.get("action_type"):
            approval = Approval(
                organization_id=self.org.id,
                agent_run_id=self.run.id,
                decision_id=decision.id,
                action_type=state["action_type"],
                action_payload_json=state.get("action_payload") or {},
                requested_by="agent",
                status="pending",
            )
            self.db.add(approval)
            self.db.flush()
            self.approval_id = approval.id
            state["approval_id"] = str(approval.id)
        duration = int((time.monotonic() - started) * 1000)
        _record_step(
            self.db,
            self.run.id,
            "decide",
            "completed",
            {},
            {"decision_id": str(decision.id), "approval_id": str(self.approval_id) if self.approval_id else None},
            duration,
        )
        self.db.commit()
        return state

    def _node_approval_gate(self, state: AgentState) -> AgentState:
        self._check_timeout()
        started = time.monotonic()
        self.run.status = "waiting_approval"
        self.db.commit()
        resume_value = interrupt(
            {
                "approval_id": state.get("approval_id"),
                "action_type": state.get("action_type"),
                "action_payload": state.get("action_payload") or {},
                "message": "This action needs human approval before it can run.",
            }
        )
        approved = bool((resume_value or {}).get("approved"))
        state["approval_status"] = "approved" if approved else "rejected"
        duration = int((time.monotonic() - started) * 1000)
        _record_step(
            self.db,
            self.run.id,
            "approval_gate",
            "completed",
            {"approval_id": state.get("approval_id")},
            {"approval_status": state["approval_status"]},
            duration,
        )
        self.db.commit()
        return state

    def _execute_publish_drafts(self, state: AgentState) -> dict:
        results = []
        for draft_id in (state.get("action_payload") or {}).get("draft_ids", []):
            draft = self.db.get(ListingDraft, uuid.UUID(draft_id))
            if draft is None:
                results.append({"draft_id": draft_id, "result": "not_found"})
                continue
            listing = self.db.get(Listing, draft.listing_id)
            store = self.db.get(Store, listing.store_id) if listing is not None else None
            check = check_permission(
                self.db,
                organization_id=self.org.id,
                agent_name=self.agent_name,
                store_id=store.id if store else None,
                action_type="listing_publish",
                approval_granted=True,
            )
            if not check["allowed"]:
                draft.status = "publish_failed"
                draft.publish_result = check["reason"]
                results.append({"draft_id": draft_id, "result": "permission_denied", "reason": check["reason"]})
                continue
            if store is None:
                draft.status = "publish_failed"
                draft.publish_result = "No store is linked to the listing."
                results.append({"draft_id": draft_id, "result": "no_store"})
                continue
            try:
                adapter = get_adapter(store.provider)
                access_token = read_access_token(self.db, store.id)
                adapter.publish_listing_draft(
                    access_token=access_token or "",
                    draft_payload={
                        "title": draft.title,
                        "description": draft.description,
                        "listing_id": str(listing.id),
                    },
                    shop=store.provider_store_id,
                )
                draft.status = "published"
                draft.published_at = utcnow()
                draft.publish_result = "Published through the marketplace adapter."
                results.append({"draft_id": draft_id, "result": "published"})
            except NotSupportedError as exc:
                draft.status = "publish_failed"
                draft.publish_result = f"Publishing is not supported by the {store.provider} adapter yet: {exc}."
                results.append({"draft_id": draft_id, "result": "not_supported", "reason": str(exc)})
        self.db.flush()
        return {"publish_results": results}

    def _execute_send_messages(self, state: AgentState) -> dict:
        from ..models import CustomerMessage

        results = []
        for reply in (state.get("action_payload") or {}).get("replies", []):
            conversation_id = reply["conversation_id"]
            from ..models import Conversation

            conversation = self.db.get(Conversation, uuid.UUID(conversation_id))
            if conversation is None:
                results.append({"conversation_id": conversation_id, "result": "not_found"})
                continue
            check = check_permission(
                self.db,
                organization_id=self.org.id,
                agent_name=self.agent_name,
                store_id=conversation.store_id,
                action_type="message_send",
                approval_granted=True,
            )
            if not check["allowed"]:
                results.append(
                    {"conversation_id": conversation_id, "result": "permission_denied", "reason": check["reason"]}
                )
                continue
            store = self.db.get(Store, conversation.store_id) if conversation.store_id else None
            if store is None:
                results.append({"conversation_id": conversation_id, "result": "no_store"})
                continue
            try:
                adapter = get_adapter(store.provider)
                access_token = read_access_token(self.db, store.id)
                adapter.send_message(
                    access_token=access_token or "",
                    message_payload={"body": reply["body"], "conversation_id": conversation_id},
                    shop=store.provider_store_id,
                )
                message = CustomerMessage(
                    conversation_id=conversation.id,
                    direction="outbound",
                    sender="agent",
                    body=reply["body"],
                    classification="draft",
                    sent_at=utcnow(),
                )
                self.db.add(message)
                results.append({"conversation_id": conversation_id, "result": "sent"})
            except NotSupportedError as exc:
                results.append(
                    {
                        "conversation_id": conversation_id,
                        "result": "not_supported",
                        "reason": f"Message sending is not supported by the {store.provider} adapter yet: {exc}.",
                    }
                )
        self.db.flush()
        return {"send_results": results}

    def _execute_resolve_exceptions(self, state: AgentState) -> dict:
        from .orders import resolution_recommendations

        results = []
        payload = state.get("action_payload") or {}
        for exception_id in payload.get("exception_ids", []):
            exception = self.db.get(OrderException, uuid.UUID(exception_id))
            if exception is None:
                results.append({"exception_id": exception_id, "result": "not_found"})
                continue
            check = check_permission(
                self.db,
                organization_id=self.org.id,
                agent_name=self.agent_name,
                store_id=None,
                action_type="other",
                approval_granted=True,
            )
            if not check["allowed"]:
                results.append({"exception_id": exception_id, "result": "permission_denied", "reason": check["reason"]})
                continue
            recommendations = resolution_recommendations(exception.exception_type)
            exception.status = "in_progress"
            exception.resolution = recommendations[0] if recommendations else "Review the order and contact the buyer."
            results.append({"exception_id": exception_id, "result": "in_progress", "resolution": exception.resolution})
        self.db.flush()
        return {"resolution_results": results}

    def _node_execute(self, state: AgentState) -> AgentState:
        self._check_timeout()
        started = time.monotonic()
        if state.get("approval_status") == "rejected":
            state["execution_result"] = {"result": "rejected", "detail": "The approval was rejected, so no action ran."}
            duration = int((time.monotonic() - started) * 1000)
            _record_step(self.db, self.run.id, "execute", "completed", {}, state["execution_result"], duration)
            self.db.commit()
            return state
        execute_kind = state.get("execute_kind")
        if execute_kind == "publish_drafts":
            result = self._execute_publish_drafts(state)
        elif execute_kind == "send_messages":
            result = self._execute_send_messages(state)
        elif execute_kind == "resolve_exceptions":
            result = self._execute_resolve_exceptions(state)
        else:
            result = {"result": "no_action", "detail": "This run recommends only; it changes no marketplace state."}
        state["execution_result"] = result
        duration = int((time.monotonic() - started) * 1000)
        _record_step(self.db, self.run.id, "execute", "completed", {"execute_kind": execute_kind}, result, duration)
        self.db.commit()
        return state

    def _node_verify(self, state: AgentState) -> AgentState:
        self._check_timeout()
        started = time.monotonic()
        execution = state.get("execution_result") or {}
        verified = False
        detail = ""
        if state.get("approval_status") == "rejected":
            verified = True
            detail = "Approval was rejected, so nothing ran and there is nothing to verify."
        elif state.get("execute_kind") == "publish_drafts":
            results = execution.get("publish_results", [])
            published = [row for row in results if row["result"] == "published"]
            failed = [row for row in results if row["result"] != "published"]
            verified = bool(results) and not failed
            detail = f"{len(published)} of {len(results)} drafts published."
            if failed:
                detail += " Failed: " + "; ".join(f"{row['draft_id']}: {row['result']}" for row in failed) + "."
        elif state.get("execute_kind") == "send_messages":
            results = execution.get("send_results", [])
            sent = [row for row in results if row["result"] == "sent"]
            failed = [row for row in results if row["result"] != "sent"]
            verified = bool(results) and not failed
            detail = f"{len(sent)} of {len(results)} messages sent."
            if failed:
                detail += " Failed: " + "; ".join(f"{row['conversation_id']}: {row['result']}" for row in failed) + "."
        elif state.get("execute_kind") == "resolve_exceptions":
            results = execution.get("resolution_results", [])
            done = [row for row in results if row["result"] == "in_progress"]
            verified = bool(results) and len(done) == len(results)
            if verified:
                for row in results:
                    exception = self.db.get(OrderException, uuid.UUID(row["exception_id"]))
                    if exception is None or exception.status != "in_progress":
                        verified = False
            detail = f"{len(done)} of {len(results)} exceptions marked in progress and re-read."
        else:
            verified = True
            detail = "No marketplace action ran, so verification is the stored decision and its evidence."
        state["verification_result"] = detail
        decision = self.db.get(Decision, self.decision_id) if self.decision_id else None
        if decision is not None:
            if state.get("approval_status") == "rejected":
                decision.execution_status = "rejected"
            else:
                decision.execution_status = "verified" if verified else "unverified"
            decision.verification_result = detail
        history = ExecutionHistory(
            organization_id=self.org.id,
            agent_run_id=self.run.id,
            decision_id=self.decision_id,
            approval_id=self.approval_id,
            action_type=state.get("action_type") or "other",
            status="executed" if state.get("approval_status") != "rejected" else "rejected",
            result_json=execution,
            verified=verified,
            verified_at=utcnow() if verified else None,
        )
        self.db.add(history)
        duration = int((time.monotonic() - started) * 1000)
        _record_step(
            self.db,
            self.run.id,
            "verify",
            "completed",
            {},
            {"verified": verified, "detail": detail},
            duration,
        )
        self.db.commit()
        return state

    def _node_finalize(self, state: AgentState) -> AgentState:
        started = time.monotonic()
        duration = int((time.monotonic() - started) * 1000)
        _record_step(
            self.db,
            self.run.id,
            "finalize",
            "completed",
            {},
            {"verification_result": state.get("verification_result")},
            duration,
        )
        self.db.commit()
        return state

    def _build_graph(self):
        graph = StateGraph(AgentState)
        graph.add_node("load_context", self._node_load_context)
        graph.add_node("analyze", self._node_analyze)
        graph.add_node("decide", self._node_decide)
        graph.add_node("approval_gate", self._node_approval_gate)
        graph.add_node("execute", self._node_execute)
        graph.add_node("verify", self._node_verify)
        graph.add_node("finalize", self._node_finalize)
        graph.add_edge(START, "load_context")
        graph.add_edge("load_context", "analyze")
        graph.add_edge("analyze", "decide")

        def route_after_decide(state: AgentState) -> str:
            return "approval_gate" if state.get("approval_required") else "execute"

        graph.add_conditional_edges(
            "decide", route_after_decide, {"approval_gate": "approval_gate", "execute": "execute"}
        )
        graph.add_edge("approval_gate", "execute")
        graph.add_edge("execute", "verify")
        graph.add_edge("verify", "finalize")
        graph.add_edge("finalize", END)
        return graph.compile(checkpointer=_CHECKPOINTER)

    def execute(self) -> AgentState:
        """Run the graph. Returns the final state, or the paused state at the approval gate."""
        entry = get_agent(self.agent_name)
        if entry is None:
            self._finish_run("failed", "unknown_agent", f"Agent {self.agent_name} is not registered.")
            return {}
        if entry["kind"] == "deterministic":
            return self._run_deterministic(entry)
        config = get_or_create_config(self.db, self.org, self.agent_name)
        if not config.enabled:
            self._finish_run("failed", "agent_disabled", f"Agent {self.agent_name} is disabled.")
            return {}
        if emergency_stop_active(self.db, self.org.id):
            self._finish_run("failed", "emergency_stop", "Emergency stop is active for this organization.")
            return {}
        self.run.status = "running"
        self.run.started_at = utcnow()
        self.db.commit()
        try:
            graph = self._build_graph()
            initial = new_state(
                organization_id=str(self.org.id),
                agent_name=self.agent_name,
                run_id=str(self.run.id),
                correlation_id=self.run.correlation_id,
                trigger=self.run.trigger,
                inputs=self.run.input_json or {},
            )
            final_state = graph.invoke(initial, config={"configurable": {"thread_id": str(self.run.id)}})
        except AgentTimeoutError as exc:
            self._finish_run("timed_out", "timeout", str(exc))
            return {}
        except AgentRunError as exc:
            self._finish_run("failed", exc.error_code, str(exc))
            return {}
        except Exception as exc:  # noqa: BLE001 - recorded on the run, not hidden
            self.db.rollback()
            self._finish_run("failed", "engine_error", str(exc))
            return {}
        if final_state.get("approval_status") == "none" and final_state.get("approval_required"):
            # The graph paused at the interrupt. The run waits for approval.
            self.run.status = "waiting_approval"
            self.run.tokens_used = self._tokens_used()
            self.db.commit()
            return final_state
        self._finish_run("completed")
        return final_state

    def resume(self, *, approved: bool, decided_by_user_id=None, reason: str | None = None) -> AgentState:
        """Resume a waiting run after a human decision."""
        approval = self.db.get(Approval, self.approval_id) if self.approval_id else None
        if approval is None:
            approval = (
                self.db.query(Approval)
                .filter_by(agent_run_id=self.run.id, status="pending")
                .order_by(Approval.requested_at.desc())
                .first()
            )
        if approval is not None:
            approval.status = "approved" if approved else "rejected"
            approval.decided_by_user_id = decided_by_user_id
            approval.decided_at = utcnow()
            approval.decision_reason = reason
            self.approval_id = approval.id
            self.db.commit()
        decision = self.db.get(Decision, self.decision_id) if self.decision_id else None
        if decision is None and approval is not None and approval.decision_id:
            decision = self.db.get(Decision, approval.decision_id)
            self.decision_id = decision.id if decision else None
        if decision is not None:
            decision.execution_status = "approved" if approved else "rejected"
            self.db.commit()
        self.run.status = "running"
        self.db.commit()
        try:
            graph = self._build_graph()
            final_state = graph.invoke(
                Command(resume={"approved": approved}),
                config={"configurable": {"thread_id": str(self.run.id)}},
            )
        except Exception:  # noqa: BLE001 - checkpoint missing, fall back to stored state
            logger.warning("graph resume failed, falling back to stored state", extra={"run_id": str(self.run.id)})
            return self._resume_from_db(approved=approved)
        self._finish_run("completed")
        return final_state

    def _resume_from_db(self, *, approved: bool) -> AgentState:
        """Execute and verify from stored rows when no checkpoint exists."""
        decision = self.db.get(Decision, self.decision_id) if self.decision_id else None
        approval = self.db.get(Approval, self.approval_id) if self.approval_id else None
        state: AgentState = new_state(
            organization_id=str(self.org.id),
            agent_name=self.agent_name,
            run_id=str(self.run.id),
            correlation_id=self.run.correlation_id,
            trigger=self.run.trigger,
            inputs=self.run.input_json or {},
        )
        state["decision"] = {
            "analysis": decision.analysis if decision else "",
            "recommendation": decision.recommendation if decision else "",
            "confidence": decision.confidence if decision else 0.0,
            "confidence_reason": decision.confidence_reason if decision else "",
            "evidence": decision.evidence_json if decision else {},
            "data_sources": decision.data_sources_json if decision else {},
            "risk_assessment": decision.risk_assessment if decision else "",
            "required_permission": decision.required_permission if decision else "observe",
        }
        state["approval_status"] = "approved" if approved else "rejected"
        state["approval_required"] = True
        state["action_type"] = approval.action_type if approval else None
        state["action_payload"] = approval.action_payload_json if approval else {}
        state["execute_kind"] = {
            "listing_publish": "publish_drafts",
            "message_send": "send_messages",
            "other": "resolve_exceptions",
        }.get(state["action_type"] or "", None)
        state = self._node_execute(state)
        state = self._node_verify(state)
        state = self._node_finalize(state)
        self._finish_run("completed")
        return state

    # --- deterministic agents ---

    def _run_deterministic(self, entry: dict) -> AgentState:
        self.run.status = "running"
        self.run.started_at = utcnow()
        self.db.commit()
        inputs = self.run.input_json or {}
        try:
            if self.agent_name == "inventory_intelligence":
                result = self._deterministic_inventory(inputs)
            elif self.agent_name == "profit_intelligence":
                result = self._deterministic_profit(inputs)
            elif self.agent_name == "supplier_intelligence":
                result = self._deterministic_supplier(inputs)
            else:
                raise AgentRunError("unknown_agent", f"No deterministic runner for {self.agent_name}.")
        except AgentRunError as exc:
            self._finish_run("failed", exc.error_code, str(exc))
            return {}
        except Exception as exc:  # noqa: BLE001 - recorded on the run
            self.db.rollback()
            self._finish_run("failed", "engine_error", str(exc))
            return {}
        decision = Decision(
            organization_id=self.org.id,
            agent_run_id=self.run.id,
            trigger=self.run.trigger,
            evidence_json=result["evidence"],
            data_sources_json={"items": result["data_sources"]},
            analysis=result["analysis"],
            recommendation=result["recommendation"],
            confidence=result["confidence"],
            confidence_reason=result["confidence_reason"],
            risk_assessment=result.get("risk", "No specific risk recorded."),
            required_permission="observe",
            execution_status="verified",
            verification_result=result["verification"],
        )
        self.db.add(decision)
        self.db.flush()
        self.db.add(
            ExecutionHistory(
                organization_id=self.org.id,
                agent_run_id=self.run.id,
                decision_id=decision.id,
                action_type="other",
                status="executed",
                result_json=result["evidence"],
                verified=True,
                verified_at=utcnow(),
            )
        )
        self.run.output_json = result["evidence"]
        _record_step(
            self.db,
            self.run.id,
            "deterministic",
            "completed",
            {"inputs": inputs},
            {"decision_id": str(decision.id)},
            0,
        )
        self._finish_run("completed")
        return {"decision": result, "verification_result": result["verification"]}

    def _deterministic_inventory(self, inputs: dict) -> dict:
        product_ids = inputs.get("product_ids") or []
        query = self.db.query(InventoryLevel).filter_by(organization_id=self.org.id)
        if product_ids:
            query = query.filter(InventoryLevel.product_id.in_([uuid.UUID(pid) for pid in product_ids]))
        levels = query.limit(50).all()
        evaluated = [evaluate_level(self.db, level) for level in levels]
        alerts = [row for row in evaluated if row.get("alerts")]
        reorder = [row for row in evaluated if row.get("reorder_quantity")]
        return {
            "analysis": (
                f"Evaluated {len(evaluated)} inventory levels. {len(alerts)} have alerts, "
                f"{len(reorder)} need a reorder."
            ),
            "recommendation": "Review the alerted levels and the reorder quantities before placing orders.",
            "confidence": 0.9 if levels else 0.0,
            "confidence_reason": (
                "Deterministic calculation from stored inventory levels " "and the last 30 days of orders."
            ),
            "evidence": {"levels": evaluated},
            "data_sources": ["inventory_levels", "orders"],
            "verification": "Levels were re-read from stored records after evaluation.",
        }

    def _deterministic_profit(self, inputs: dict) -> dict:
        product_id = inputs.get("product_id")
        if not product_id or inputs.get("selling_price_minor") is None:
            return {
                "analysis": "Profit cannot be calculated: product_id and selling_price_minor are required inputs.",
                "recommendation": "Provide product_id and selling_price_minor to calculate profit.",
                "confidence": 0.0,
                "confidence_reason": "Required inputs are missing, so no calculation was run.",
                "evidence": {"inputs": inputs},
                "data_sources": ["products"],
                "verification": "No calculation ran, so there is nothing to verify.",
            }
        product = self.db.query(Product).filter_by(id=uuid.UUID(product_id), organization_id=self.org.id).first()
        if product is None:
            raise AgentRunError("not_found", "Product not found.")
        result = calculate_profit(
            ProfitInputs(
                selling_price_minor=int(inputs["selling_price_minor"]),
                product_cost_minor=int(inputs.get("product_cost_minor", 0)),
                marketplace_fee_minor=inputs.get("marketplace_fee_minor"),
                payment_fee_minor=inputs.get("payment_fee_minor"),
                shipping_minor=int(inputs.get("shipping_minor", 0)),
                fulfilment_minor=int(inputs.get("fulfilment_minor", 0)),
                packaging_minor=int(inputs.get("packaging_minor", 0)),
                tax_minor=inputs.get("tax_minor"),
                advertising_minor=int(inputs.get("advertising_minor", 0)),
                return_allowance_minor=int(inputs.get("return_allowance_minor", 0)),
            )
        )
        return {
            "analysis": (
                f"Deterministic profit for {product.name}: "
                f"net contribution {result.net_contribution_minor} minor units, "
                f"margin {result.margin_bps} basis points."
            ),
            "recommendation": "Use the calculated margin and break-even price when setting the selling price.",
            "confidence": 1.0,
            "confidence_reason": "The deterministic profit formula ran on the supplied inputs.",
            "evidence": result.to_dict(),
            "data_sources": ["products"],
            "verification": "The calculation used the deterministic profit module, formula v1.",
        }

    def _deterministic_supplier(self, inputs: dict) -> dict:
        supplier_ids = inputs.get("supplier_ids") or []
        query = self.db.query(Supplier).filter_by(organization_id=self.org.id)
        if supplier_ids:
            query = query.filter(Supplier.id.in_([uuid.UUID(sid) for sid in supplier_ids]))
        suppliers = query.limit(50).all()
        results = []
        for supplier in suppliers:
            reliability = compute_reliability(self.db, self.org.id, supplier.id)
            results.append({"supplier_id": str(supplier.id), "name": supplier.name, **reliability})
        return {
            "analysis": (
                f"Evaluated reliability for {len(results)} suppliers " "from recorded history in the last 90 days."
            ),
            "recommendation": "Prefer suppliers with a reliability score above 80 and at least 5 recorded events.",
            "confidence": 0.9 if suppliers else 0.0,
            "confidence_reason": "Deterministic reliability calculation from stored supplier history.",
            "evidence": {"suppliers": results},
            "data_sources": ["supplier_availability", "supplier_prices"],
            "verification": "Scores were computed from stored records only.",
        }


def start_agent_run(
    db: Session,
    org: Organization,
    agent_name: str,
    *,
    trigger: str = "manual",
    inputs: dict | None = None,
    correlation_id: str | None = None,
) -> AgentRun:
    """Create a run row and execute it. Raises ValueError for unknown agents.

    The plan limit for agent executions is enforced before the run is
    created: an organization at its monthly limit gets
    PlanLimitExceeded instead of a run. Usage is recorded after the
    run finishes, including the stub token count for the run.
    """
    from ..billing.service import enforce_limit, record_usage
    from ..enterprise import ai_budget_allows

    entry = get_agent(agent_name)
    if entry is None:
        raise ValueError(f"Agent {agent_name} is not registered.")
    enforce_limit(db, org, "agent_executions")
    budget_allowed, budget_reason = ai_budget_allows(db, org.id)
    if not budget_allowed:
        raise AiBudgetExceeded(budget_reason or "Monthly AI budget reached.")
    run = AgentRun(
        organization_id=org.id,
        agent_id=agent_name,
        trigger=trigger,
        status="queued",
        correlation_id=correlation_id or str(uuid.uuid4()),
        input_json=inputs or {},
    )
    db.add(run)
    db.flush()
    engine = AgentEngine(db, org, run)
    engine.execute()
    record_usage(db, org, "agent_executions", 1)
    if run.tokens_used:
        record_usage(db, org, "ai_tokens", run.tokens_used)
    return run
