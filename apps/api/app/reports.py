"""Report generation (v1.2.1).

Every report is computed from stored data only. A section with no
underlying data is marked unavailable with a reason, never filled
with invented figures. Report scheduling runs through Celery tasks in
app/tasks.py; Beat wiring for the schedules is a deployment concern,
as in Phases 4 and 5. CSV export is generated on demand from the same
stored rows the report summarised.
"""

import csv
import io
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from .models import (
    AgentRun,
    AgentToolCall,
    Approval,
    Decision,
    ExecutionHistory,
    InventoryAlert,
    InventoryLevel,
    InventoryMovement,
    Order,
    OrderException,
    Organization,
    ProfitCalculation,
    PurchaseOrder,
    ReorderRecommendation,
    Report,
    WorkflowRun,
)


def _range(days: int, end: datetime | None = None) -> tuple[datetime, datetime]:
    end = end or datetime.now(timezone.utc)
    return end - timedelta(days=days), end


def _count(db: Session, model, org_id, start: datetime, end: datetime, date_col: str = "created_at"):
    column = getattr(model, date_col)
    return (
        db.query(func.count(model.id)).filter(model.organization_id == org_id, column >= start, column < end).scalar()
        or 0
    )


def _by_status(db: Session, model, org_id, start: datetime, end: datetime, date_col: str = "created_at") -> dict:
    column = getattr(model, date_col)
    rows = (
        db.query(model.status, func.count(model.id))
        .filter(model.organization_id == org_id, column >= start, column < end)
        .group_by(model.status)
        .all()
    )
    return {status: count for status, count in rows}


def _profit_totals(db: Session, org_id, start: datetime, end: datetime) -> dict:
    row = (
        db.query(
            func.count(ProfitCalculation.id),
            func.coalesce(func.sum(ProfitCalculation.gross_profit_minor), 0),
            func.coalesce(func.sum(ProfitCalculation.net_contribution_minor), 0),
        )
        .filter(
            ProfitCalculation.organization_id == org_id,
            ProfitCalculation.created_at >= start,
            ProfitCalculation.created_at < end,
        )
        .first()
    )
    count, gross, net = row
    if count == 0:
        return {
            "available": False,
            "reason": "No profit calculations exist in this period.",
            "calculations": 0,
            "gross_profit_minor": 0,
            "net_contribution_minor": 0,
        }
    return {
        "available": True,
        "reason": None,
        "calculations": count,
        "gross_profit_minor": int(gross),
        "net_contribution_minor": int(net),
    }


def _usage_snapshot(db: Session, org) -> dict:
    from .billing.service import live_usage

    usage = live_usage(db, org)
    return {
        metric: {"used": entry["used"], "limit": entry["limit"], "over": entry["over"]}
        for metric, entry in usage["metrics"].items()
        if entry["available"]
    }


def build_summary(db: Session, org: Organization, report_type: str, start: datetime, end: datetime) -> dict:
    org_id = org.id
    if report_type == "daily_summary":
        return {
            "period_days": 1,
            "agent_runs": _by_status(db, AgentRun, org_id, start, end),
            "agent_runs_total": _count(db, AgentRun, org_id, start, end),
            "decisions": _count(db, Decision, org_id, start, end),
            "approvals_pending": db.query(Approval).filter_by(organization_id=org_id, status="pending").count(),
            "orders_created": _count(db, Order, org_id, start, end),
            "order_exceptions_open": db.query(OrderException).filter_by(organization_id=org_id, status="open").count(),
            "inventory_alerts_open": db.query(InventoryAlert).filter_by(organization_id=org_id, status="open").count(),
            "usage": _usage_snapshot(db, org),
        }
    if report_type == "weekly_report":
        summary = build_summary(db, org, "daily_summary", start, end)
        summary["period_days"] = 7
        summary["profit"] = _profit_totals(db, org_id, start, end)
        return summary
    if report_type == "profit":
        return {"profit": _profit_totals(db, org_id, start, end)}
    if report_type == "inventory":
        levels = db.query(InventoryLevel).filter_by(organization_id=org_id).all()
        stockouts = sum(1 for level in levels if level.quantity_available == 0)
        overstock = sum(1 for level in levels if level.quantity_available > 0 and level.quantity_on_hand > 0)
        return {
            "levels": len(levels),
            "units_on_hand": sum(level.quantity_on_hand for level in levels),
            "units_available": sum(level.quantity_available for level in levels),
            "stockouts": stockouts,
            "overstock": overstock,
            "open_alerts": db.query(InventoryAlert).filter_by(organization_id=org_id, status="open").count(),
            "open_reorder_recommendations": db.query(ReorderRecommendation)
            .filter_by(organization_id=org_id, status="open")
            .count(),
            "movements_in_period": _count(db, InventoryMovement, org_id, start, end),
        }
    if report_type == "agent_activity":
        runs = _by_status(db, AgentRun, org_id, start, end)
        by_agent = dict(
            db.query(AgentRun.agent_id, func.count(AgentRun.id))
            .filter(AgentRun.organization_id == org_id, AgentRun.created_at >= start, AgentRun.created_at < end)
            .group_by(AgentRun.agent_id)
            .all()
        )
        tokens = (
            db.query(func.coalesce(func.sum(AgentRun.tokens_used), 0))
            .filter(AgentRun.organization_id == org_id, AgentRun.created_at >= start, AgentRun.created_at < end)
            .scalar()
            or 0
        )
        tool_calls = (
            db.query(func.count(AgentToolCall.id))
            .join(AgentRun, AgentToolCall.agent_run_id == AgentRun.id)
            .filter(AgentRun.organization_id == org_id, AgentRun.created_at >= start, AgentRun.created_at < end)
            .scalar()
            or 0
        )
        return {
            "runs_by_status": runs,
            "runs_by_agent": by_agent,
            "tokens_used": int(tokens),
            "token_source": "stub",
            "tool_calls": tool_calls,
            "decisions": _count(db, Decision, org_id, start, end),
        }
    if report_type == "automation":
        impact = (
            db.query(func.coalesce(func.sum(Decision.estimated_financial_impact_minor), 0))
            .filter(
                Decision.organization_id == org_id,
                Decision.financial_impact_calculable.is_(True),
                Decision.created_at >= start,
                Decision.created_at < end,
            )
            .scalar()
            or 0
        )
        not_calculable = (
            db.query(func.count(Decision.id))
            .filter(
                Decision.organization_id == org_id,
                Decision.financial_impact_calculable.is_(False),
                Decision.created_at >= start,
                Decision.created_at < end,
            )
            .scalar()
            or 0
        )
        return {
            "workflow_runs": _by_status(db, WorkflowRun, org_id, start, end, date_col="started_at"),
            "workflow_runs_by_name": dict(
                db.query(WorkflowRun.workflow_name, func.count(WorkflowRun.id))
                .filter(
                    WorkflowRun.organization_id == org_id,
                    WorkflowRun.started_at >= start,
                    WorkflowRun.started_at < end,
                )
                .group_by(WorkflowRun.workflow_name)
                .all()
            ),
            "decisions": _count(db, Decision, org_id, start, end),
            "financial_impact_minor": int(impact),
            "financial_impact_calculable": True,
            "financial_impact_not_calculable_count": not_calculable,
            "execution_history": _count(db, ExecutionHistory, org_id, start, end),
            "purchase_orders_by_status": dict(
                db.query(PurchaseOrder.status, func.count(PurchaseOrder.id))
                .filter(PurchaseOrder.organization_id == org_id)
                .group_by(PurchaseOrder.status)
                .all()
            ),
        }
    raise ValueError(f"Unknown report type: {report_type}.")


def build_report(
    db: Session,
    org: Organization,
    report_type: str,
    *,
    days: int | None = None,
    period_start: datetime | None = None,
    period_end: datetime | None = None,
    generated_by: str = "system",
) -> Report:
    """Generate and store a report. The caller commits."""
    if period_start is None or period_end is None:
        if report_type in ("daily_summary",):
            days = days or 1
        elif report_type in ("weekly_report",):
            days = days or 7
        else:
            days = days or 30
        period_start, period_end = _range(days)
    try:
        summary = build_summary(db, org, report_type, period_start, period_end)
        status = "generated"
    except Exception as exc:  # stored, not hidden
        summary = {"error": str(exc)}
        status = "failed"
    report = Report(
        organization_id=org.id,
        report_type=report_type,
        period_start=period_start,
        period_end=period_end,
        status=status,
        summary_json=summary,
        generated_by=generated_by,
    )
    db.add(report)
    db.flush()
    return report


def report_to_csv(db: Session, org: Organization, report: Report) -> str:
    """Render a report as CSV from the stored rows it summarised."""
    output = io.StringIO()
    writer = csv.writer(output)
    start = report.period_start or datetime.now(timezone.utc) - timedelta(days=30)
    end = report.period_end or datetime.now(timezone.utc)
    if report.report_type == "profit":
        writer.writerow(
            [
                "product_id",
                "selling_price_minor",
                "gross_profit_minor",
                "net_contribution_minor",
                "margin_bps",
                "calculated_at",
            ]
        )
        rows = (
            db.query(ProfitCalculation)
            .filter(
                ProfitCalculation.organization_id == org.id,
                ProfitCalculation.created_at >= start,
                ProfitCalculation.created_at < end,
            )
            .order_by(ProfitCalculation.created_at)
            .all()
        )
        for row in rows:
            writer.writerow(
                [
                    row.product_id,
                    row.selling_price_minor,
                    row.gross_profit_minor,
                    row.net_contribution_minor,
                    row.margin_bps,
                    row.calculated_at,
                ]
            )
    elif report.report_type == "inventory":
        writer.writerow(
            ["store_id", "product_id", "quantity_on_hand", "quantity_reserved", "quantity_available", "last_synced_at"]
        )
        for level in (
            db.query(InventoryLevel).filter_by(organization_id=org.id).order_by(InventoryLevel.created_at).all()
        ):
            writer.writerow(
                [
                    level.store_id,
                    level.product_id,
                    level.quantity_on_hand,
                    level.quantity_reserved,
                    level.quantity_available,
                    level.last_synced_at,
                ]
            )
    elif report.report_type == "agent_activity":
        writer.writerow(["agent_id", "status", "tokens_used", "duration_ms", "started_at", "finished_at"])
        for run in (
            db.query(AgentRun)
            .filter(AgentRun.organization_id == org.id, AgentRun.created_at >= start, AgentRun.created_at < end)
            .order_by(AgentRun.created_at)
            .all()
        ):
            writer.writerow(
                [run.agent_id, run.status, run.tokens_used, run.duration_ms, run.started_at, run.finished_at]
            )
    elif report.report_type == "automation":
        writer.writerow(["workflow_name", "status", "correlation_id", "started_at", "finished_at"])
        for run in (
            db.query(WorkflowRun)
            .filter(
                WorkflowRun.organization_id == org.id, WorkflowRun.started_at >= start, WorkflowRun.started_at < end
            )
            .order_by(WorkflowRun.started_at)
            .all()
        ):
            writer.writerow([run.workflow_name, run.status, run.correlation_id, run.started_at, run.finished_at])
    else:
        writer.writerow(["section", "key", "value"])
        summary = report.summary_json or {}
        for section, value in summary.items():
            if isinstance(value, dict):
                for key, item in value.items():
                    writer.writerow([section, key, item])
            else:
                writer.writerow([section, "", value])
    return output.getvalue()
