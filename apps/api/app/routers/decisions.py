"""Decisions, approvals, and execution history (v1.0).

Approvals are the human gate for controlled actions. Approving
an approval resumes the waiting agent run through the engine;
rejecting one stops the action and records the decision. An
approval that is not pending cannot be decided again.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..agents.engine import AgentEngine
from ..database import get_db
from ..deps import get_current_user, get_organization, require_min_role
from ..models import AgentRun, Approval, Decision, ExecutionHistory, Organization, OrganizationMembership, User
from ..schemas import ApprovalDecisionIn
from .agents import _decision_out

router = APIRouter(prefix="/api/v1", tags=["decisions"])


def _approval_out(approval: Approval) -> dict:
    return {
        "id": str(approval.id),
        "agent_run_id": str(approval.agent_run_id) if approval.agent_run_id else None,
        "decision_id": str(approval.decision_id) if approval.decision_id else None,
        "action_type": approval.action_type,
        "action_payload": approval.action_payload_json,
        "requested_by": approval.requested_by,
        "requested_at": approval.requested_at.isoformat(),
        "status": approval.status,
        "decided_by_user_id": str(approval.decided_by_user_id) if approval.decided_by_user_id else None,
        "decided_at": approval.decided_at.isoformat() if approval.decided_at else None,
        "decision_reason": approval.decision_reason,
    }


def _get_approval_scoped(approval_id: uuid.UUID, org: Organization, db: Session) -> Approval:
    approval = db.query(Approval).filter_by(id=approval_id, organization_id=org.id).first()
    if approval is None:
        raise HTTPException(status_code=404, detail="Approval not found.")
    return approval


@router.get("/decisions")
def list_decisions(
    organization_id: uuid.UUID,
    agent_run_id: uuid.UUID | None = Query(default=None),
    execution_status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    query = db.query(Decision).filter_by(organization_id=org.id)
    if agent_run_id:
        query = query.filter_by(agent_run_id=agent_run_id)
    if execution_status:
        query = query.filter_by(execution_status=execution_status)
    decisions = query.order_by(Decision.created_at.desc()).limit(limit).all()
    return {"data": [_decision_out(decision) for decision in decisions]}


@router.get("/decisions/{decision_id}")
def get_decision(
    decision_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    decision = db.query(Decision).filter_by(id=decision_id, organization_id=org.id).first()
    if decision is None:
        raise HTTPException(status_code=404, detail="Decision not found.")
    return {"data": _decision_out(decision)}


@router.get("/approvals")
def list_approvals(
    organization_id: uuid.UUID,
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    query = db.query(Approval).filter_by(organization_id=org.id)
    if status:
        query = query.filter_by(status=status)
    approvals = query.order_by(Approval.requested_at.desc()).limit(limit).all()
    return {"data": [_approval_out(approval) for approval in approvals]}


@router.get("/approvals/{approval_id}")
def get_approval(
    approval_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    approval = _get_approval_scoped(approval_id, org, db)
    return {"data": _approval_out(approval)}


def _decide_approval(
    approval_id: uuid.UUID,
    approved: bool,
    payload: ApprovalDecisionIn,
    org: Organization,
    user: User,
    db: Session,
) -> dict:
    approval = _get_approval_scoped(approval_id, org, db)
    if approval.status != "pending":
        raise HTTPException(status_code=409, detail=f"Approval is already {approval.status}.")
    run = db.get(AgentRun, approval.agent_run_id) if approval.agent_run_id else None
    if run is None:
        raise HTTPException(status_code=404, detail="Agent run not found.")
    if run.status != "waiting_approval":
        raise HTTPException(status_code=409, detail=f"Agent run is {run.status}, not waiting for approval.")
    engine = AgentEngine(db, org, run)
    engine.resume(approved=approved, decided_by_user_id=user.id, reason=payload.reason)
    db.refresh(approval)
    db.refresh(run)
    return {
        "data": {
            "approval": _approval_out(approval),
            "run": {
                "id": str(run.id),
                "agent_id": run.agent_id,
                "status": run.status,
                "error_code": run.error_code,
                "error_message": run.error_message,
            },
        }
    }


@router.post("/approvals/{approval_id}/approve")
def approve_approval(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _decide_approval(approval_id, True, payload, org, user, db)


@router.post("/approvals/{approval_id}/reject")
def reject_approval(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _decide_approval(approval_id, False, payload, org, user, db)


@router.get("/executions")
def list_execution_history(
    organization_id: uuid.UUID,
    agent_run_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    query = db.query(ExecutionHistory).filter_by(organization_id=org.id)
    if agent_run_id:
        query = query.filter_by(agent_run_id=agent_run_id)
    rows = query.order_by(ExecutionHistory.created_at.desc()).limit(limit).all()
    return {
        "data": [
            {
                "id": str(row.id),
                "agent_run_id": str(row.agent_run_id) if row.agent_run_id else None,
                "decision_id": str(row.decision_id) if row.decision_id else None,
                "approval_id": str(row.approval_id) if row.approval_id else None,
                "action_type": row.action_type,
                "status": row.status,
                "result": row.result_json,
                "verified": row.verified,
                "verified_at": row.verified_at.isoformat() if row.verified_at else None,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]
    }
