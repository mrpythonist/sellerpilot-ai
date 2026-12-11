"""Beta and commercial launch endpoints (v1.3, v1.3.1).

Onboarding progress, product support requests, alerting rules,
metrics, and the beta-readiness report. Every figure comes from
stored rows only. No endpoint here creates a real seller, a real
store, a live marketplace connection, or a production deployment.
Plan prices are not set, so the public plans endpoint returns
price null with price_status not_set, never an invented price.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..audit import write_audit
from ..database import get_db, utcnow
from ..deps import get_current_user, get_organization, require_min_role
from ..launch.monitoring import compute_metrics, evaluate_alert_rules
from ..launch.onboarding import advance_step, get_or_create_progress, step_states
from ..launch.readiness import compute_beta_readiness
from ..models import (
    ONBOARDING_STEPS,
    SUPPORT_SENSITIVE_CATEGORIES,
    AlertRule,
    BetaReadinessReport,
    Organization,
    OrganizationMembership,
    Plan,
    SupportRequest,
    SupportRequestReply,
    User,
)
from ..notifications import notify
from ..schemas import (
    AlertRuleCreateIn,
    OnboardingAdvanceIn,
    SupportRequestCreateIn,
    SupportRequestReplyIn,
    SupportRequestStatusIn,
)

router = APIRouter(prefix="/api/v1/launch", tags=["launch"])

SUPPORT_STATUSES = ("open", "in_progress", "waiting_customer", "resolved", "escalated", "closed")
ALERT_METRICS = ("failed_agent_runs", "failed_syncs", "pending_approvals", "error_log_events", "token_usage")
ALERT_SEVERITIES = ("info", "warning", "critical")
ALERT_CHANNELS = ("in_app", "email")


def _plan_out(plan: Plan) -> dict:
    return {
        "id": str(plan.id),
        "name": plan.name,
        "description": plan.description,
        "limits": plan.limits_json or {},
        "price_minor": None,
        "price_status": "not_set",
        "price_note": "Prices are not set yet. The plan is defined by its limits only.",
    }


@router.get("/plans")
def list_public_plans(db: Session = Depends(get_db)):
    """Public pricing data: plan names, descriptions, and limits only.

    No price exists for any plan, so price is null and the status
    says so. This is the data the pricing page shows.
    """
    plans = db.query(Plan).order_by(Plan.name).all()
    return {"data": {"plans": [_plan_out(p) for p in plans], "price_status": "not_set"}}


def _support_request_out(db: Session, req: SupportRequest) -> dict:
    replies = db.query(SupportRequestReply).filter_by(request_id=req.id).order_by(SupportRequestReply.created_at).all()
    return {
        "id": str(req.id),
        "organization_id": str(req.organization_id),
        "user_id": str(req.user_id),
        "subject": req.subject,
        "category": req.category,
        "priority": req.priority,
        "status": req.status,
        "body": req.body,
        "created_at": req.created_at.isoformat() if req.created_at else None,
        "updated_at": req.updated_at.isoformat() if req.updated_at else None,
        "replies": [
            {
                "id": str(r.id),
                "user_id": str(r.user_id),
                "body": r.body,
                "is_staff": r.is_staff,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in replies
        ],
    }


@router.get("/organizations/{organization_id}/onboarding")
def get_onboarding(
    org: Organization = Depends(get_organization),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    progress = get_or_create_progress(db, org, user)
    db.commit()
    states = step_states(db, org, user, progress)
    return {
        "data": {
            "organization_id": str(org.id),
            "current_step": progress.current_step,
            "completed_at": progress.completed_at.isoformat() if progress.completed_at else None,
            "steps": [
                {"name": name, "status": states[name]["status"], "detail": states[name]["detail"]}
                for name in ONBOARDING_STEPS
            ],
        }
    }


@router.post("/organizations/{organization_id}/onboarding/advance")
def advance_onboarding(
    payload: OnboardingAdvanceIn,
    org: Organization = Depends(get_organization),
    user: User = Depends(get_current_user),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    if payload.step not in ONBOARDING_STEPS:
        raise HTTPException(status_code=400, detail=f"Unknown onboarding step: {payload.step}")
    try:
        progress = advance_step(db, org, user, payload.step, {"plan_name": payload.plan_name})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    states = step_states(db, org, user, progress)
    return {
        "data": {
            "organization_id": str(org.id),
            "current_step": progress.current_step,
            "completed_at": progress.completed_at.isoformat() if progress.completed_at else None,
            "steps": [
                {"name": name, "status": states[name]["status"], "detail": states[name]["detail"]}
                for name in ONBOARDING_STEPS
            ],
        }
    }


@router.get("/organizations/{organization_id}/metrics")
def get_launch_metrics(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    return {"data": compute_metrics(db, org.id)}


@router.get("/organizations/{organization_id}/alert-rules")
def list_alert_rules(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    rules = db.query(AlertRule).filter_by(organization_id=org.id).order_by(AlertRule.created_at).all()
    return {
        "data": [
            {
                "id": str(r.id),
                "name": r.name,
                "metric": r.metric,
                "threshold": r.threshold,
                "severity": r.severity,
                "channel": r.channel,
                "enabled": r.enabled,
                "last_triggered_at": r.last_triggered_at.isoformat() if r.last_triggered_at else None,
            }
            for r in rules
        ]
    }


@router.post("/organizations/{organization_id}/alert-rules")
def create_alert_rule(
    payload: AlertRuleCreateIn,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    if payload.metric not in ALERT_METRICS:
        raise HTTPException(status_code=400, detail=f"Unknown alert metric: {payload.metric}")
    if payload.severity not in ALERT_SEVERITIES:
        raise HTTPException(status_code=400, detail=f"Unknown severity: {payload.severity}")
    if payload.channel not in ALERT_CHANNELS:
        raise HTTPException(status_code=400, detail=f"Unknown channel: {payload.channel}")
    rule = AlertRule(
        organization_id=org.id,
        name=payload.name,
        metric=payload.metric,
        threshold=payload.threshold,
        severity=payload.severity,
        channel=payload.channel,
        enabled=payload.enabled,
    )
    db.add(rule)
    db.commit()
    write_audit(
        db,
        action="alert_rule_create",
        resource_type="alert_rule",
        resource_id=str(rule.id),
        result="success",
        organization_id=org.id,
        user_id=membership.user_id,
        details={"metric": rule.metric, "threshold": rule.threshold},
    )
    db.commit()
    return {"data": {"id": str(rule.id), "name": rule.name, "metric": rule.metric, "threshold": rule.threshold}}


@router.delete("/organizations/{organization_id}/alert-rules/{rule_id}")
def delete_alert_rule(
    rule_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    db: Session = Depends(get_db),
):
    rule = db.query(AlertRule).filter_by(id=rule_id, organization_id=org.id).first()
    if rule is None:
        raise HTTPException(status_code=404, detail="Alert rule not found.")
    db.delete(rule)
    db.commit()
    return {"data": {"deleted": True}}


@router.post("/organizations/{organization_id}/alert-rules/check")
def check_alert_rules(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    """Evaluate enabled rules and notify for each triggered rule.

    The notification goes through the Phase 6 notification engine.
    No live monitoring provider is involved.
    """
    triggered = evaluate_alert_rules(db, org.id)
    notified = []
    for item in triggered:
        rule = db.get(AlertRule, uuid.UUID(item["rule_id"]))
        if rule is None:
            continue
        notify(
            db,
            org,
            notification_type="alert_rule",
            severity=item["severity"],
            title=f"Alert: {item['name']}",
            body=(
                f"Alert rule {item['name']} triggered: {item['metric']} is {item['value']}, "
                f"threshold {item['threshold']}."
            ),
            related_type="alert_rule",
            related_id=item["rule_id"],
        )
        rule.last_triggered_at = utcnow()
        notified.append(item)
    db.commit()
    return {"data": {"triggered": notified, "notified": len(notified)}}


@router.post("/organizations/{organization_id}/support-requests")
def create_support_request(
    payload: SupportRequestCreateIn,
    org: Organization = Depends(get_organization),
    user: User = Depends(get_current_user),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    if payload.category not in (
        "billing",
        "account",
        "store_connection",
        "agents",
        "bug",
        "feature",
        "refund",
        "dispute",
        "legal",
        "other",
    ):
        raise HTTPException(status_code=400, detail=f"Unknown category: {payload.category}")
    sensitive = payload.category in SUPPORT_SENSITIVE_CATEGORIES
    req = SupportRequest(
        organization_id=org.id,
        user_id=user.id,
        subject=payload.subject,
        category=payload.category,
        priority="high" if sensitive else "normal",
        status="escalated" if sensitive else "open",
        body=payload.body,
    )
    db.add(req)
    db.commit()
    write_audit(
        db,
        action="support_request_create",
        resource_type="support_request",
        resource_id=str(req.id),
        result="success",
        organization_id=org.id,
        user_id=user.id,
        details={"category": req.category, "status": req.status},
    )
    db.commit()
    return {"data": _support_request_out(db, req)}


@router.get("/organizations/{organization_id}/support-requests")
def list_support_requests(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    reqs = db.query(SupportRequest).filter_by(organization_id=org.id).order_by(SupportRequest.created_at.desc()).all()
    return {"data": [_support_request_out(db, r) for r in reqs]}


@router.get("/organizations/{organization_id}/support-requests/{request_id}")
def get_support_request(
    request_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    req = db.query(SupportRequest).filter_by(id=request_id, organization_id=org.id).first()
    if req is None:
        raise HTTPException(status_code=404, detail="Support request not found.")
    return {"data": _support_request_out(db, req)}


@router.post("/organizations/{organization_id}/support-requests/{request_id}/replies")
def reply_support_request(
    request_id: uuid.UUID,
    payload: SupportRequestReplyIn,
    org: Organization = Depends(get_organization),
    user: User = Depends(get_current_user),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    req = db.query(SupportRequest).filter_by(id=request_id, organization_id=org.id).first()
    if req is None:
        raise HTTPException(status_code=404, detail="Support request not found.")
    is_staff = membership.role in ("owner", "admin")
    reply = SupportRequestReply(
        organization_id=org.id,
        request_id=req.id,
        user_id=user.id,
        body=payload.body,
        is_staff=is_staff,
    )
    db.add(reply)
    if req.status in ("open", "escalated"):
        req.status = "in_progress"
    db.commit()
    return {"data": _support_request_out(db, req)}


@router.post("/organizations/{organization_id}/support-requests/{request_id}/status")
def set_support_request_status(
    request_id: uuid.UUID,
    payload: SupportRequestStatusIn,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    db: Session = Depends(get_db),
):
    if payload.status not in SUPPORT_STATUSES:
        raise HTTPException(status_code=400, detail=f"Unknown status: {payload.status}")
    req = db.query(SupportRequest).filter_by(id=request_id, organization_id=org.id).first()
    if req is None:
        raise HTTPException(status_code=404, detail="Support request not found.")
    req.status = payload.status
    db.commit()
    return {"data": _support_request_out(db, req)}


@router.post("/organizations/{organization_id}/beta-readiness/run")
def run_beta_readiness(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    db: Session = Depends(get_db),
):
    summary = compute_beta_readiness(db, org.id)
    report = BetaReadinessReport(
        organization_id=org.id,
        summary_json=summary,
        generated_by="api",
    )
    db.add(report)
    db.commit()
    return {"data": {"id": str(report.id), "summary": summary}}


@router.get("/organizations/{organization_id}/beta-readiness/latest")
def latest_beta_readiness(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    report = (
        db.query(BetaReadinessReport)
        .filter_by(organization_id=org.id)
        .order_by(BetaReadinessReport.created_at.desc())
        .first()
    )
    if report is None:
        return {"data": None}
    return {"data": {"id": str(report.id), "summary": report.summary_json, "created_at": report.created_at.isoformat()}}
