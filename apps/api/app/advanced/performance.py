"""Agent performance evaluation, workflow optimization, and advanced
reporting (v1.4).

All measures come from stored executions only: agent runs, approvals,
workflow runs, and automation rules. Token counts are stub counts,
labelled as such, because no live model key exists. Durations use
started and finished timestamps where both are stored; a run with
no finished timestamp has no duration, never a guessed one.

Optimization suggestions are recommendations. Computing them never
changes a rule, a workflow, or a permission; applying a suggestion
is a separate, explicit seller action.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ..models import (
    AgentRun,
    Approval,
    AutomationRule,
    AutomationSettings,
    Decision,
    OptimizationSuggestion,
    Order,
    OrderItem,
    Product,
    WorkflowRun,
)

TOKEN_SOURCE = "stub"


def _duration_seconds(started_at, finished_at) -> float | None:
    if started_at is None or finished_at is None:
        return None
    return round((finished_at - started_at).total_seconds(), 2)


def evaluate_agent_performance(
    db: Session, org_id, *, days: int = 30, agent_name: str | None = None, now: datetime | None = None
) -> dict:
    """Success rates, durations, and token use per agent from stored runs."""
    now = now or datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    query = db.query(AgentRun).filter(AgentRun.organization_id == org_id, AgentRun.created_at >= start)
    if agent_name is not None:
        query = query.filter(AgentRun.agent_id == agent_name)
    runs = query.all()
    by_agent: dict[str, dict] = {}
    for run in runs:
        entry = by_agent.setdefault(
            run.agent_id, {"runs": 0, "completed": 0, "failed": 0, "tokens": 0, "durations": []}
        )
        entry["runs"] += 1
        if run.status == "completed":
            entry["completed"] += 1
        if run.status == "failed":
            entry["failed"] += 1
        entry["tokens"] += int(run.tokens_used or 0)
        duration = _duration_seconds(run.started_at, run.finished_at)
        if duration is not None:
            entry["durations"].append(duration)
    agents = []
    for name, entry in sorted(by_agent.items()):
        durations = entry["durations"]
        agents.append(
            {
                "agent": name,
                "runs": entry["runs"],
                "completed": entry["completed"],
                "failed": entry["failed"],
                "success_rate": round(entry["completed"] / entry["runs"], 4) if entry["runs"] else None,
                "tokens_used": entry["tokens"],
                "tokens_source": TOKEN_SOURCE,
                "average_duration_seconds": round(sum(durations) / len(durations), 2) if durations else None,
                "runs_with_duration": len(durations),
            }
        )
    approvals = db.query(Approval).filter(Approval.organization_id == org_id, Approval.created_at >= start).all()
    decided = [row for row in approvals if row.status in ("approved", "rejected")]
    return {
        "available": bool(runs),
        "reason": None if runs else f"No agent runs are stored in the last {days} days.",
        "window_days": days,
        "tokens_source": TOKEN_SOURCE,
        "agents": agents,
        "totals": {
            "runs": len(runs),
            "completed": sum(entry["completed"] for entry in by_agent.values()),
            "failed": sum(entry["failed"] for entry in by_agent.values()),
            "tokens_used": sum(entry["tokens"] for entry in by_agent.values()),
        },
        "approvals": {
            "total": len(approvals),
            "approved": sum(1 for row in approvals if row.status == "approved"),
            "rejected": sum(1 for row in approvals if row.status == "rejected"),
            "pending": sum(1 for row in approvals if row.status == "pending"),
            "approval_rate": round(sum(1 for row in decided if row.status == "approved") / len(decided), 4)
            if decided
            else None,
        },
    }


def analyze_workflows(db: Session, org_id, *, days: int = 30, now: datetime | None = None) -> dict:
    """Workflow outcomes from stored runs, plus optimization suggestions.

    Suggestions are generated and stored as open
    OptimizationSuggestion rows, idempotently: an open suggestion
    with the same area and text is reused, not duplicated. Nothing
    is changed by generating them.
    """
    now = now or datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    runs = db.query(WorkflowRun).filter(WorkflowRun.organization_id == org_id, WorkflowRun.started_at >= start).all()
    by_workflow: dict[str, dict] = {}
    for run in runs:
        entry = by_workflow.setdefault(
            run.workflow_name, {"runs": 0, "completed": 0, "failed": 0, "waiting_approval": 0, "durations": []}
        )
        entry["runs"] += 1
        if run.status == "completed":
            entry["completed"] += 1
        if run.status == "failed":
            entry["failed"] += 1
        if run.status == "waiting_approval":
            entry["waiting_approval"] += 1
        duration = _duration_seconds(run.started_at, run.finished_at)
        if duration is not None:
            entry["durations"].append(duration)
    workflows = []
    suggestions: list[dict] = []
    for name, entry in sorted(by_workflow.items()):
        durations = entry["durations"]
        failure_rate = round(entry["failed"] / entry["runs"], 4) if entry["runs"] else None
        waiting_share = round(entry["waiting_approval"] / entry["runs"], 4) if entry["runs"] else None
        workflows.append(
            {
                "workflow": name,
                "runs": entry["runs"],
                "completed": entry["completed"],
                "failed": entry["failed"],
                "waiting_approval": entry["waiting_approval"],
                "failure_rate": failure_rate,
                "waiting_approval_share": waiting_share,
                "average_duration_seconds": round(sum(durations) / len(durations), 2) if durations else None,
            }
        )
        if failure_rate is not None and failure_rate > 0.25:
            suggestions.append(
                {
                    "area": "workflow",
                    "suggestion": (
                        f"Workflow '{name}' failed in {entry['failed']} of {entry['runs']} runs "
                        f"in the last {days} days (failure rate {failure_rate}). "
                        "Review the failed runs before running it again."
                    ),
                    "evidence": {"workflow": name, "runs": entry["runs"], "failed": entry["failed"]},
                }
            )
        if waiting_share is not None and waiting_share > 0.5:
            suggestions.append(
                {
                    "area": "approval",
                    "suggestion": (
                        f"Workflow '{name}' waited on human approval in {entry['waiting_approval']} of "
                        f"{entry['runs']} runs in the last {days} days. Consider narrowing which "
                        "actions need approval, or reviewing approvals sooner."
                    ),
                    "evidence": {
                        "workflow": name,
                        "runs": entry["runs"],
                        "waiting_approval": entry["waiting_approval"],
                    },
                }
            )
    rules = db.query(AutomationRule).filter_by(organization_id=org_id, enabled=True).all()
    rule_names_started = {run.workflow_name for run in runs}
    for rule in rules:
        action = rule.action_json or {}
        workflow_name = action.get("workflow")
        if workflow_name and workflow_name not in rule_names_started:
            suggestions.append(
                {
                    "area": "rule",
                    "suggestion": (
                        f"Rule '{rule.name}' has not started a workflow in the last {days} days. "
                        "Check whether its trigger still matches real events, or disable it."
                    ),
                    "evidence": {"rule": rule.name, "workflow": workflow_name, "window_days": days},
                }
            )
    stored = []
    for item in suggestions:
        existing = (
            db.query(OptimizationSuggestion)
            .filter_by(organization_id=org_id, area=item["area"], status="open", suggestion=item["suggestion"])
            .first()
        )
        if existing is None:
            existing = OptimizationSuggestion(
                organization_id=org_id,
                area=item["area"],
                suggestion=item["suggestion"],
                evidence_json=item["evidence"],
            )
            db.add(existing)
            db.flush()
        stored.append(existing)
    return {
        "available": bool(runs),
        "reason": None if runs else f"No workflow runs are stored in the last {days} days.",
        "window_days": days,
        "workflows": workflows,
        "suggestions": [
            {"id": str(row.id), "area": row.area, "suggestion": row.suggestion, "status": row.status} for row in stored
        ],
    }


def build_advanced_report(db: Session, org, *, days: int = 30, now: datetime | None = None) -> dict:
    """Advanced report: forecasts, risks, sentiment, cross-marketplace, performance.

    Each section is computed from stored data by the modules in this
    package and the Phase 3 intelligence modules. A section with no
    data is marked unavailable with a reason, never filled in.
    """
    from .forecasting import daily_units, detect_trend
    from .risk import cross_marketplace
    from .sentiment import analyze_sentiment

    now = now or datetime.now(timezone.utc)
    org_id = org.id
    performance = evaluate_agent_performance(db, org_id, days=days, now=now)
    workflows = analyze_workflows(db, org_id, days=days, now=now)
    sentiment = analyze_sentiment(db, org_id, days=days, now=now)
    cross = cross_marketplace(db, org_id, days=days, now=now)
    decisions = (
        db.query(Decision)
        .filter(Decision.organization_id == org_id, Decision.created_at >= now - timedelta(days=days))
        .all()
    )
    trends = []
    # Trend detection needs stored order history; only products with
    # orders in the window are considered, and only rising or falling
    # trends are listed.
    product_ids = (
        db.query(OrderItem.product_id)
        .join(Order, OrderItem.order_id == Order.id)
        .filter(
            Order.organization_id == org_id,
            Order.ordered_at.isnot(None),
            Order.ordered_at >= now - timedelta(days=days),
            OrderItem.product_id.isnot(None),
        )
        .distinct()
        .all()
    )
    for (product_id,) in product_ids:
        series = daily_units(db, org_id, product_id, days=days, end=now)
        result = detect_trend(series)
        if result.get("available") and result.get("trend") in ("rising", "falling"):
            product = db.query(Product).filter_by(id=product_id).first()
            trends.append(
                {
                    "product_id": str(product_id),
                    "name": product.name if product else None,
                    "trend": result["trend"],
                    "slope_per_day": result["slope_per_day"],
                    "change_percent": result["change_percent"],
                }
            )
    settings = db.query(AutomationSettings).filter_by(organization_id=org_id).first()
    return {
        "generated_at": now.isoformat(),
        "window_days": days,
        "source": "stored_data_only",
        "sections": {
            "agent_performance": performance,
            "workflow_optimization": workflows,
            "sentiment": sentiment,
            "cross_marketplace": cross,
            "trends": {"available": bool(trends), "trends": trends},
            "decisions": {
                "total": len(decisions),
                "average_confidence": round(sum(d.confidence for d in decisions) / len(decisions), 2)
                if decisions
                else None,
                "verified": sum(1 for d in decisions if d.execution_status == "verified"),
            },
            "automation_enabled": settings.enabled if settings else True,
        },
    }
