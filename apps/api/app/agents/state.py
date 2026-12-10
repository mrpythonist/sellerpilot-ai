"""Agent state and structured outputs (v1.0).

LangGraph state is a TypedDict so the graph can persist it in a
checkpoint. Agent outputs are Pydantic models: every handler result
is validated against its schema before it is stored, and an invalid
output is retried inside limits, then recorded as a failure. No
free-text output is stored as a decision without this validation.
"""

from typing import TypedDict

from pydantic import BaseModel, Field


class DecisionOutput(BaseModel):
    """Structured output of an agent analysis step."""

    analysis: str = Field(min_length=1, max_length=10000)
    recommendation: str = Field(min_length=1, max_length=10000)
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_reason: str = Field(min_length=1, max_length=5000)
    estimated_financial_impact_minor: int | None = None
    financial_impact_calculable: bool = False
    risk_assessment: str = Field(min_length=1, max_length=5000)
    required_permission: str = Field(default="observe", max_length=20)
    evidence: dict = Field(default_factory=dict)
    data_sources: dict = Field(default_factory=dict)
    action_type: str | None = Field(default=None, max_length=30)
    action_payload: dict = Field(default_factory=dict)
    requires_approval: bool = False


class AgentState(TypedDict, total=False):
    """LangGraph state for one agent run.

    Only JSON-serializable values live here, so the checkpointer can
    persist the state. Database access happens through the engine
    closure, not through this state.
    """

    organization_id: str
    agent_name: str
    run_id: str
    correlation_id: str
    trigger: str
    inputs: dict
    context: dict
    tool_results: dict
    decision: dict
    decision_id: str | None
    approval_id: str | None
    approval_required: bool
    approval_status: str
    action_type: str | None
    action_payload: dict
    execute_kind: str | None
    execution_result: dict
    verification_result: str | None
    error_code: str | None
    error_message: str | None
    tokens_used: int
    attempts: int


def new_state(
    *,
    organization_id: str,
    agent_name: str,
    run_id: str,
    correlation_id: str,
    trigger: str,
    inputs: dict,
) -> AgentState:
    return {
        "organization_id": organization_id,
        "agent_name": agent_name,
        "run_id": run_id,
        "correlation_id": correlation_id,
        "trigger": trigger,
        "inputs": inputs,
        "context": {},
        "tool_results": {},
        "decision": {},
        "decision_id": None,
        "approval_id": None,
        "approval_required": False,
        "approval_status": "none",
        "action_type": None,
        "action_payload": {},
        "execute_kind": None,
        "execution_result": {},
        "verification_result": None,
        "error_code": None,
        "error_message": None,
        "tokens_used": 0,
        "attempts": 0,
    }
