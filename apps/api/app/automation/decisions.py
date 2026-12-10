"""Shared decision engine (v1.1).

Every decision a workflow or agent makes is persistent and traceable:
trigger, evidence, data sources, analysis, recommendation, confidence
with its reason, estimated financial impact, risk, required
permission, execution status, and verification result. Financial
impact is always calculated by the caller with the deterministic
profit module; this module only stores it, it never invents it.

A decision that needs a state-changing action also creates an
Approval row. Nothing executes until that approval is decided by a
human and the permission check passes.
"""

from sqlalchemy.orm import Session

from ..models import Approval, Decision, Organization, User


def confidence_from_evidence(available: list[str], expected: list[str]) -> tuple[float, str]:
    """Confidence from the share of expected evidence that is present.

    Missing evidence lowers confidence and is named in the reason.
    No data source is ever treated as present when it is missing.
    """
    if not expected:
        return 0.0, "No evidence was expected, so confidence cannot be estimated."
    present = [name for name in expected if name in available]
    missing = [name for name in expected if name not in available]
    confidence = round(len(present) / len(expected), 2)
    if missing:
        reason = f"Evidence available: {', '.join(present) or 'none'}. Missing: {', '.join(missing)}."
    else:
        reason = f"All expected evidence present: {', '.join(expected)}."
    return confidence, reason


def build_decision(
    db: Session,
    org: Organization,
    *,
    trigger: str,
    agent_run_id=None,
    agent_name: str | None = None,
    evidence: dict | None = None,
    data_sources: list[str] | None = None,
    analysis: str,
    recommendation: str,
    confidence: float,
    confidence_reason: str,
    estimated_financial_impact_minor: int | None = None,
    financial_impact_calculable: bool = False,
    risk_assessment: str,
    required_permission: str = "execute",
    action_type: str | None = None,
    action_payload: dict | None = None,
    requires_approval: bool = False,
    requested_by: User | None = None,
    workflow_run_id=None,
) -> tuple[Decision, Approval | None]:
    """Create a persistent Decision, plus an Approval when one is needed.

    The approval carries the workflow run id in its payload so the
    approval endpoint can finish the workflow after a human decides.
    """
    decision = Decision(
        organization_id=org.id,
        agent_run_id=agent_run_id,
        trigger=trigger,
        evidence_json=evidence or {},
        data_sources_json=data_sources or [],
        analysis=analysis,
        recommendation=recommendation,
        confidence=confidence,
        confidence_reason=confidence_reason,
        estimated_financial_impact_minor=estimated_financial_impact_minor,
        financial_impact_calculable=financial_impact_calculable,
        risk_assessment=risk_assessment,
        required_permission=required_permission,
        execution_status="pending",
    )
    db.add(decision)
    db.flush()
    approval = None
    if requires_approval and action_type is not None:
        payload = dict(action_payload or {})
        if workflow_run_id is not None:
            payload["workflow_run_id"] = str(workflow_run_id)
        approval = Approval(
            organization_id=org.id,
            decision_id=decision.id,
            agent_run_id=agent_run_id,
            action_type=action_type,
            action_payload_json=payload,
            requested_by=agent_name or "automation",
        )
        db.add(approval)
        db.flush()
    return decision, approval
