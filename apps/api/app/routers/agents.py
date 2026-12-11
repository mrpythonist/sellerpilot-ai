"""Agent workforce endpoints (v1.0).

Registry, configuration, runs, steps, tool calls, and decisions.
A run is created and executed synchronously by the engine when it
is started from this API; the Celery task in app/tasks.py runs the
same engine for scheduled and webhook triggered runs. Starting a
run for an unknown agent returns 404. Starting a run for a
disabled agent or while the emergency stop is active records the
failure on the run instead of raising.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..agents.engine import AiBudgetExceeded, get_or_create_config, start_agent_run
from ..agents.registry import AGENT_REGISTRY, get_agent
from ..billing.service import PlanLimitExceeded
from ..database import get_db
from ..deps import get_organization, require_min_role
from ..models import AgentConfig, AgentRun, AgentRunStep, AgentToolCall, Decision, Organization, OrganizationMembership
from ..schemas import AgentConfigUpdateIn, AgentRunStartIn

router = APIRouter(prefix="/api/v1/agents", tags=["agents"])


def _agent_out(name: str, entry: dict, config: AgentConfig | None, last_run: AgentRun | None) -> dict:
    return {
        "name": name,
        "version": entry["version"],
        "kind": entry["kind"],
        "description": entry["description"],
        "default_permission": entry["default_permission"],
        "allowed_tools": entry["allowed_tools"],
        "enabled": config.enabled if config else entry["config_schema"].get("enabled", True),
        "permission_level": config.permission_level if config else entry["default_permission"],
        "schedule": config.schedule if config else None,
        "model": config.model if config else entry["config_schema"].get("model", "stub"),
        "token_budget": config.token_budget if config else entry["config_schema"].get("token_budget", 10000),
        "timeout_seconds": config.timeout_seconds if config else 300,
        "retry_limit": config.retry_limit if config else 2,
        "settings": config.settings_json if config else entry["config_schema"].get("settings", {}),
        "last_run": _run_out(last_run) if last_run else None,
    }


def _run_out(run: AgentRun) -> dict:
    return {
        "id": str(run.id),
        "agent_id": run.agent_id,
        "trigger": run.trigger,
        "status": run.status,
        "correlation_id": run.correlation_id,
        "input": run.input_json,
        "output": run.output_json,
        "tokens_used": run.tokens_used,
        "duration_ms": run.duration_ms,
        "error_code": run.error_code,
        "error_message": run.error_message,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "created_at": run.created_at.isoformat(),
    }


def _get_run_scoped(run_id: uuid.UUID, org: Organization, db: Session) -> AgentRun:
    run = db.query(AgentRun).filter_by(id=run_id, organization_id=org.id).first()
    if run is None:
        raise HTTPException(status_code=404, detail="Agent run not found.")
    return run


@router.get("")
def list_agents(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    rows = []
    for name, entry in AGENT_REGISTRY.items():
        config = db.query(AgentConfig).filter_by(organization_id=org.id, agent_id=name).first()
        last_run = (
            db.query(AgentRun)
            .filter_by(organization_id=org.id, agent_id=name)
            .order_by(AgentRun.created_at.desc())
            .first()
        )
        rows.append(_agent_out(name, entry, config, last_run))
    return {"data": rows}


@router.get("/{agent_name}")
def get_agent_detail(
    agent_name: str,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    entry = get_agent(agent_name)
    if entry is None:
        raise HTTPException(status_code=404, detail="Agent not found.")
    config = db.query(AgentConfig).filter_by(organization_id=org.id, agent_id=agent_name).first()
    last_run = (
        db.query(AgentRun)
        .filter_by(organization_id=org.id, agent_id=agent_name)
        .order_by(AgentRun.created_at.desc())
        .first()
    )
    return {"data": _agent_out(agent_name, entry, config, last_run)}


@router.get("/{agent_name}/config")
def get_agent_config(
    agent_name: str,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    entry = get_agent(agent_name)
    if entry is None:
        raise HTTPException(status_code=404, detail="Agent not found.")
    config = get_or_create_config(db, org, agent_name)
    return {
        "data": {
            "agent_id": agent_name,
            "enabled": config.enabled,
            "permission_level": config.permission_level,
            "schedule": config.schedule,
            "model": config.model,
            "token_budget": config.token_budget,
            "timeout_seconds": config.timeout_seconds,
            "retry_limit": config.retry_limit,
            "settings": config.settings_json,
        }
    }


@router.patch("/{agent_name}/config")
def update_agent_config(
    agent_name: str,
    payload: AgentConfigUpdateIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    entry = get_agent(agent_name)
    if entry is None:
        raise HTTPException(status_code=404, detail="Agent not found.")
    config = get_or_create_config(db, org, agent_name)
    if payload.enabled is not None:
        config.enabled = payload.enabled
    if payload.permission_level is not None:
        if payload.permission_level not in ("observe", "recommend", "draft", "approve", "execute"):
            raise HTTPException(status_code=400, detail="Permission level is not valid.")
        config.permission_level = payload.permission_level
    if payload.schedule is not None:
        config.schedule = payload.schedule
    if payload.model is not None:
        config.model = payload.model
    if payload.token_budget is not None:
        # v1.5: the per-run token cap in the AI cost budget is the
        # ceiling. A config above the cap is refused, not silently
        # lowered, so the seller sees the limit.
        from ..enterprise import get_budget

        budget = get_budget(db, org.id)
        if budget is not None and payload.token_budget > budget.per_run_token_cap:
            raise HTTPException(
                status_code=400,
                detail=f"Token budget exceeds the per-run cap of {budget.per_run_token_cap} tokens.",
            )
        config.token_budget = payload.token_budget
    if payload.timeout_seconds is not None:
        config.timeout_seconds = payload.timeout_seconds
    if payload.retry_limit is not None:
        config.retry_limit = payload.retry_limit
    if payload.settings:
        config.settings_json = payload.settings
    db.commit()
    last_run = (
        db.query(AgentRun)
        .filter_by(organization_id=org.id, agent_id=agent_name)
        .order_by(AgentRun.created_at.desc())
        .first()
    )
    return {"data": _agent_out(agent_name, entry, config, last_run)}


@router.post("/{agent_name}/runs", status_code=201)
def start_run(
    agent_name: str,
    payload: AgentRunStartIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    if get_agent(agent_name) is None:
        raise HTTPException(status_code=404, detail="Agent not found.")
    if payload.trigger not in ("schedule", "webhook", "event", "manual", "agent_handoff"):
        raise HTTPException(status_code=400, detail="Trigger is not valid.")
    try:
        run = start_agent_run(
            db,
            org,
            agent_name,
            trigger=payload.trigger,
            inputs=payload.inputs,
            correlation_id=payload.correlation_id,
        )
    except PlanLimitExceeded as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except AiBudgetExceeded as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    db.refresh(run)
    return {"data": _run_out(run)}


@router.get("/runs")
def list_runs(
    organization_id: uuid.UUID,
    agent_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    query = db.query(AgentRun).filter_by(organization_id=org.id)
    if agent_id:
        query = query.filter_by(agent_id=agent_id)
    if status:
        query = query.filter_by(status=status)
    runs = query.order_by(AgentRun.created_at.desc()).limit(limit).all()
    return {"data": [_run_out(run) for run in runs]}


@router.get("/runs/{run_id}")
def get_run(
    run_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    run = _get_run_scoped(run_id, org, db)
    return {"data": _run_out(run)}


@router.get("/runs/{run_id}/steps")
def list_run_steps(
    run_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    run = _get_run_scoped(run_id, org, db)
    steps = db.query(AgentRunStep).filter_by(agent_run_id=run.id).order_by(AgentRunStep.created_at).all()
    return {
        "data": [
            {
                "id": str(step.id),
                "step_name": step.step_name,
                "status": step.status,
                "input": step.input_json,
                "output": step.output_json,
                "duration_ms": step.duration_ms,
                "created_at": step.created_at.isoformat(),
            }
            for step in steps
        ]
    }


@router.get("/runs/{run_id}/tool-calls")
def list_run_tool_calls(
    run_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    run = _get_run_scoped(run_id, org, db)
    calls = db.query(AgentToolCall).filter_by(agent_run_id=run.id).order_by(AgentToolCall.created_at).all()
    return {
        "data": [
            {
                "id": str(call.id),
                "tool_name": call.tool_name,
                "input": call.input_json,
                "output": call.output_json,
                "duration_ms": call.duration_ms,
                "tokens_used": call.tokens_used,
                "created_at": call.created_at.isoformat(),
            }
            for call in calls
        ]
    }


@router.get("/runs/{run_id}/decisions")
def list_run_decisions(
    run_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    run = _get_run_scoped(run_id, org, db)
    decisions = db.query(Decision).filter_by(agent_run_id=run.id).order_by(Decision.created_at).all()
    return {"data": [_decision_out(decision) for decision in decisions]}


def _decision_out(decision: Decision) -> dict:
    return {
        "id": str(decision.id),
        "agent_run_id": str(decision.agent_run_id) if decision.agent_run_id else None,
        "trigger": decision.trigger,
        "analysis": decision.analysis,
        "recommendation": decision.recommendation,
        "confidence": decision.confidence,
        "confidence_reason": decision.confidence_reason,
        "estimated_financial_impact_minor": decision.estimated_financial_impact_minor,
        "financial_impact_calculable": decision.financial_impact_calculable,
        "risk_assessment": decision.risk_assessment,
        "required_permission": decision.required_permission,
        "execution_status": decision.execution_status,
        "verification_result": decision.verification_result,
        "evidence": decision.evidence_json,
        "data_sources": decision.data_sources_json,
        "created_at": decision.created_at.isoformat(),
    }


@router.post("/runs/{run_id}/retry", status_code=201)
def retry_run(
    run_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    """Retry a failed or timed out run as a new run with the same inputs."""
    run = _get_run_scoped(run_id, org, db)
    if run.status not in ("failed", "timed_out"):
        raise HTTPException(status_code=409, detail="Only a failed or timed out run can be retried.")
    try:
        new_run = start_agent_run(
            db,
            org,
            run.agent_id,
            trigger=run.trigger,
            inputs=run.input_json,
            correlation_id=run.correlation_id,
        )
    except PlanLimitExceeded as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except AiBudgetExceeded as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    db.refresh(new_run)
    return {"data": _run_out(new_run)}
