"""Advanced intelligence endpoints (v1.4).

Every figure comes from stored data with transparent statistics.
Forecasts are moving averages, least squares trends, or seasonal
naive values, with the method, inputs, and confidence interval
stored next to the result. Sentiment is a documented lexicon score.
Agent performance and workflow optimization measure stored runs
only. Nothing here calls a language model or a live marketplace.
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..advanced import (
    daily_units,
    detect_trend,
    forecast_demand,
    forecast_inventory,
)
from ..advanced.alerts import scan_opportunities, scan_return_patterns
from ..advanced.performance import (
    analyze_workflows,
    build_advanced_report,
    evaluate_agent_performance,
)
from ..advanced.planning import create_plan, execute_plan
from ..advanced.risk import competitor_position, cross_marketplace, predict_supplier_risk
from ..advanced.sentiment import analyze_sentiment, detect_return_patterns
from ..database import get_db
from ..deps import get_current_user, get_organization, require_min_role
from ..models import (
    AdvancedAlert,
    AgentPlan,
    Forecast,
    OptimizationSuggestion,
    Organization,
    OrganizationMembership,
    Product,
    User,
)
from ..schemas import AgentPlanIn

router = APIRouter(prefix="/api/v1/advanced", tags=["advanced"])

FORECAST_METHODS = ("moving_average", "linear_trend", "seasonal_naive")


def _forecast_out(row: Forecast) -> dict:
    return {
        "id": str(row.id),
        "product_id": str(row.product_id) if row.product_id else None,
        "supplier_id": str(row.supplier_id) if row.supplier_id else None,
        "kind": row.kind,
        "method": row.method,
        "horizon_days": row.horizon_days,
        "inputs": row.inputs_json,
        "forecast_value": row.forecast_value,
        "lower_bound": row.lower_bound,
        "upper_bound": row.upper_bound,
        "confidence": row.confidence,
        "status": row.status,
        "available": row.status == "available",
        "reason": row.reason,
        "created_at": row.created_at.isoformat(),
    }


def _alert_out(row: AdvancedAlert) -> dict:
    return {
        "id": str(row.id),
        "kind": row.kind,
        "severity": row.severity,
        "status": row.status,
        "title": row.title,
        "detail": row.detail,
        "related_type": row.related_type,
        "related_id": row.related_id,
        "method": row.method,
        "inputs": row.inputs_json,
        "created_at": row.created_at.isoformat(),
        "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
    }


def _plan_out(row: AgentPlan) -> dict:
    return {
        "id": str(row.id),
        "name": row.name,
        "description": row.description,
        "steps": row.steps_json,
        "output": row.output_json,
        "status": row.status,
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


def _get_product(org: Organization, product_id: uuid.UUID, db: Session) -> Product:
    product = db.query(Product).filter_by(id=product_id, organization_id=org.id).first()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    return product


@router.get("/forecasts/demand")
def get_demand_forecast(
    organization_id: uuid.UUID,
    product_id: uuid.UUID,
    method: str = Query(default="moving_average"),
    horizon_days: int = Query(default=7, ge=1, le=30),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    """Forecast demand for a product and store the forecast row."""
    if method not in FORECAST_METHODS:
        raise HTTPException(status_code=400, detail=f"Unknown forecast method: {method}.")
    _get_product(org, product_id, db)
    result = forecast_demand(db, org.id, product_id, method=method, horizon_days=horizon_days)
    row = Forecast(
        organization_id=org.id,
        product_id=product_id,
        kind="demand",
        method=method,
        horizon_days=horizon_days,
        inputs_json=result.get("inputs", {}),
        forecast_value=result.get("forecast_value"),
        lower_bound=result.get("lower_bound"),
        upper_bound=result.get("upper_bound"),
        confidence=result.get("confidence"),
        status="available" if result.get("available") else "unavailable",
        reason=result.get("reason"),
    )
    db.add(row)
    db.commit()
    return {"data": _forecast_out(row)}


@router.get("/forecasts/inventory")
def get_inventory_forecast(
    organization_id: uuid.UUID,
    product_id: uuid.UUID,
    lead_time_days: int | None = Query(default=None, ge=0, le=365),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    """Forecast when a product runs out and when to reorder, and store it."""
    _get_product(org, product_id, db)
    result = forecast_inventory(db, org.id, product_id, lead_time_days=lead_time_days)
    row = Forecast(
        organization_id=org.id,
        product_id=product_id,
        kind="inventory",
        method="moving_average",
        horizon_days=result.get("horizon_days", 0),
        inputs_json=result.get("inputs", {}),
        forecast_value=result.get("forecast_value"),
        lower_bound=result.get("lower_bound"),
        upper_bound=result.get("upper_bound"),
        confidence=result.get("confidence"),
        status="available" if result.get("available") else "unavailable",
        reason=result.get("reason"),
    )
    db.add(row)
    db.commit()
    return {"data": _forecast_out(row)}


@router.get("/forecasts")
def list_forecasts(
    organization_id: uuid.UUID,
    product_id: uuid.UUID | None = Query(default=None),
    kind: str | None = Query(default=None),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    query = db.query(Forecast).filter_by(organization_id=org.id)
    if product_id is not None:
        query = query.filter_by(product_id=product_id)
    if kind is not None:
        query = query.filter_by(kind=kind)
    rows = query.order_by(Forecast.created_at.desc()).limit(100).all()
    return {"data": [_forecast_out(row) for row in rows]}


@router.get("/trends")
def get_trend(
    organization_id: uuid.UUID,
    product_id: uuid.UUID,
    days: int = Query(default=30, ge=14, le=365),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    """Detect the trend for one product from its stored order history."""
    _get_product(org, product_id, db)
    series = daily_units(db, org.id, product_id, days=days)
    return {"data": {**detect_trend(series), "product_id": str(product_id)}}


@router.post("/alerts/scan")
def scan_alerts(
    organization_id: uuid.UUID,
    days: int = Query(default=30, ge=1, le=365),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
):
    """Scan stored data for opportunity, demand, and return alerts."""
    raised = scan_opportunities(db, org, days=days)
    raised.extend(scan_return_patterns(db, org, days=90))
    db.commit()
    return {"data": {"raised": raised, "count": len(raised)}}


@router.get("/alerts")
def list_alerts(
    organization_id: uuid.UUID,
    kind: str | None = Query(default=None),
    status: str | None = Query(default=None),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    query = db.query(AdvancedAlert).filter_by(organization_id=org.id)
    if kind is not None:
        query = query.filter_by(kind=kind)
    if status is not None:
        query = query.filter_by(status=status)
    rows = query.order_by(AdvancedAlert.created_at.desc()).limit(100).all()
    return {"data": [_alert_out(row) for row in rows]}


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_alert(
    organization_id: uuid.UUID,
    alert_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
):
    alert = db.query(AdvancedAlert).filter_by(id=alert_id, organization_id=org.id).first()
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found.")
    if alert.status != "open":
        raise HTTPException(status_code=400, detail=f"Alert status is '{alert.status}'.")
    alert.status = "acknowledged"
    db.commit()
    return {"data": _alert_out(alert)}


@router.post("/alerts/{alert_id}/resolve")
def resolve_alert(
    organization_id: uuid.UUID,
    alert_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
):
    alert = db.query(AdvancedAlert).filter_by(id=alert_id, organization_id=org.id).first()
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found.")
    if alert.status == "resolved":
        raise HTTPException(status_code=400, detail="Alert is already resolved.")
    alert.status = "resolved"
    alert.resolved_at = datetime.now(timezone.utc)
    db.commit()
    return {"data": _alert_out(alert)}


@router.get("/supplier-risk")
def get_supplier_risk(
    organization_id: uuid.UUID,
    supplier_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    return {"data": {**predict_supplier_risk(db, org.id, supplier_id), "supplier_id": str(supplier_id)}}


@router.get("/supplier-risk/overview")
def get_supplier_risk_overview(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    from ..models import Supplier

    suppliers = db.query(Supplier).filter_by(organization_id=org.id, deleted_at=None).all()
    rows = []
    for supplier in suppliers:
        result = predict_supplier_risk(db, org.id, supplier.id)
        rows.append({"supplier_id": str(supplier.id), "name": supplier.name, **result})
    return {"data": rows}


@router.get("/sentiment")
def get_sentiment(
    organization_id: uuid.UUID,
    product_id: uuid.UUID | None = Query(default=None),
    days: int = Query(default=90, ge=1, le=365),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    """Lexicon sentiment over stored reviews and inbound messages."""
    if product_id is not None:
        _get_product(org, product_id, db)
    return {"data": analyze_sentiment(db, org.id, product_id=product_id, days=days)}


@router.get("/returns")
def get_return_patterns(
    organization_id: uuid.UUID,
    product_id: uuid.UUID | None = Query(default=None),
    days: int = Query(default=90, ge=1, le=365),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    if product_id is not None:
        _get_product(org, product_id, db)
    return {"data": detect_return_patterns(db, org.id, product_id=product_id, days=days)}


@router.get("/competitor")
def get_competitor_position(
    organization_id: uuid.UUID,
    tracking_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    return {"data": competitor_position(db, org.id, tracking_id)}


@router.get("/cross-marketplace")
def get_cross_marketplace(
    organization_id: uuid.UUID,
    days: int = Query(default=30, ge=1, le=365),
    product_id: uuid.UUID | None = Query(default=None),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    if product_id is not None:
        _get_product(org, product_id, db)
    return {"data": cross_marketplace(db, org.id, days=days, product_id=product_id)}


@router.get("/performance")
def get_agent_performance(
    organization_id: uuid.UUID,
    days: int = Query(default=30, ge=1, le=365),
    agent: str | None = Query(default=None),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    return {"data": evaluate_agent_performance(db, org.id, days=days, agent_name=agent)}


@router.get("/workflow-optimization")
def get_workflow_optimization(
    organization_id: uuid.UUID,
    days: int = Query(default=30, ge=1, le=365),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    result = analyze_workflows(db, org.id, days=days)
    db.commit()
    return {"data": result}


@router.get("/optimization-suggestions")
def list_optimization_suggestions(
    organization_id: uuid.UUID,
    status: str | None = Query(default=None),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    query = db.query(OptimizationSuggestion).filter_by(organization_id=org.id)
    if status is not None:
        query = query.filter_by(status=status)
    rows = query.order_by(OptimizationSuggestion.created_at.desc()).limit(100).all()
    return {
        "data": [
            {
                "id": str(row.id),
                "area": row.area,
                "suggestion": row.suggestion,
                "evidence": row.evidence_json,
                "status": row.status,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]
    }


@router.post("/optimization-suggestions/{suggestion_id}/dismiss")
def dismiss_suggestion(
    organization_id: uuid.UUID,
    suggestion_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
):
    row = db.query(OptimizationSuggestion).filter_by(id=suggestion_id, organization_id=org.id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Suggestion not found.")
    if row.status != "open":
        raise HTTPException(status_code=400, detail=f"Suggestion status is '{row.status}'.")
    row.status = "dismissed"
    row.resolved_at = datetime.now(timezone.utc)
    db.commit()
    return {"data": {"id": str(row.id), "status": row.status}}


@router.post("/optimization-suggestions/{suggestion_id}/apply")
def apply_suggestion(
    organization_id: uuid.UUID,
    suggestion_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
):
    """Record that the seller acted on a suggestion.

    Applying a suggestion only records the seller's decision. It
    does not change a rule, a workflow, or a permission by itself;
    the seller makes the change, and this row is the record of it.
    """
    row = db.query(OptimizationSuggestion).filter_by(id=suggestion_id, organization_id=org.id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Suggestion not found.")
    if row.status != "open":
        raise HTTPException(status_code=400, detail=f"Suggestion status is '{row.status}'.")
    row.status = "applied"
    row.resolved_at = datetime.now(timezone.utc)
    db.commit()
    return {"data": {"id": str(row.id), "status": row.status}}


@router.get("/report")
def get_advanced_report(
    organization_id: uuid.UUID,
    days: int = Query(default=30, ge=1, le=365),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    result = build_advanced_report(db, org, days=days)
    db.commit()
    return {"data": result}


@router.post("/plans")
def create_agent_plan(
    organization_id: uuid.UUID,
    payload: AgentPlanIn,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
):
    plan, error = create_plan(
        db, org, name=payload.name, steps=payload.steps, description=payload.description, user=user
    )
    if plan is None:
        raise HTTPException(status_code=400, detail=error)
    db.commit()
    return {"data": _plan_out(plan)}


@router.get("/plans")
def list_agent_plans(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    rows = db.query(AgentPlan).filter_by(organization_id=org.id).order_by(AgentPlan.created_at.desc()).all()
    return {"data": [_plan_out(row) for row in rows]}


@router.get("/plans/{plan_id}")
def get_agent_plan(
    organization_id: uuid.UUID,
    plan_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    plan = db.query(AgentPlan).filter_by(id=plan_id, organization_id=org.id).first()
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found.")
    return {"data": _plan_out(plan)}


@router.post("/plans/{plan_id}/execute")
def execute_agent_plan(
    organization_id: uuid.UUID,
    plan_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
):
    plan = db.query(AgentPlan).filter_by(id=plan_id, organization_id=org.id).first()
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found.")
    result = execute_plan(db, org, plan, user=user)
    db.commit()
    return {"data": {**result, "plan": _plan_out(plan)}}


@router.post("/plans/{plan_id}/cancel")
def cancel_agent_plan(
    organization_id: uuid.UUID,
    plan_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
):
    plan = db.query(AgentPlan).filter_by(id=plan_id, organization_id=org.id).first()
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found.")
    if plan.status in ("completed", "cancelled"):
        raise HTTPException(status_code=400, detail=f"Plan status is '{plan.status}'.")
    plan.status = "cancelled"
    db.commit()
    return {"data": _plan_out(plan)}
