"""Opportunity and pattern alerts (v1.4).

Scans run over stored data and raise AdvancedAlert rows. An alert
is idempotent: an open alert of the same kind for the same product
is reused, never duplicated. The caller commits.

- Product opportunity: a rising trend with a research total score
  of 60 or above, or a rising trend with a demand forecast
  available when no research run exists yet.
- Demand spike: a rising trend whose recent 7-day mean is at least
  50 percent above the previous 7 days.
- Demand drop: a falling trend whose recent 7-day mean is at least
  50 percent below the previous 7 days.
- Return pattern: a product flagged by the return pattern
  detector.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ..models import AdvancedAlert, Order, OrderItem, Product, ProductResearchResult
from .forecasting import daily_units, detect_trend, forecast_demand
from .sentiment import detect_return_patterns


def _open_alert(db: Session, org_id, kind: str, related_type: str, related_id: str) -> AdvancedAlert | None:
    return (
        db.query(AdvancedAlert)
        .filter_by(organization_id=org_id, kind=kind, status="open", related_type=related_type, related_id=related_id)
        .first()
    )


def _raise_alert(
    db: Session,
    org_id,
    *,
    kind: str,
    severity: str,
    title: str,
    detail: str,
    related_type: str,
    related_id: str,
    method: str,
    inputs: dict,
) -> tuple[AdvancedAlert, bool]:
    """Raise an alert, or reuse the open one. Returns the alert and whether it is new."""
    existing = _open_alert(db, org_id, kind, related_type, related_id)
    if existing is not None:
        return existing, False
    alert = AdvancedAlert(
        organization_id=org_id,
        kind=kind,
        severity=severity,
        title=title,
        detail=detail,
        related_type=related_type,
        related_id=related_id,
        method=method,
        inputs_json=inputs,
    )
    db.add(alert)
    db.flush()
    return alert, True


def scan_opportunities(db: Session, org, *, days: int = 30, now: datetime | None = None) -> list[dict]:
    """Scan products with stored orders for opportunity and demand alerts."""
    now = now or datetime.now(timezone.utc)
    product_ids = (
        db.query(OrderItem.product_id)
        .join(Order, OrderItem.order_id == Order.id)
        .filter(
            Order.organization_id == org.id,
            Order.ordered_at.isnot(None),
            Order.ordered_at >= now - timedelta(days=days),
            OrderItem.product_id.isnot(None),
        )
        .distinct()
        .all()
    )
    raised: list[dict] = []
    for (product_id,) in product_ids:
        product = db.query(Product).filter_by(id=product_id).first()
        if product is None:
            continue
        series = daily_units(db, org.id, product_id, days=days, end=now)
        trend = detect_trend(series)
        if not trend.get("available"):
            continue
        latest_research = (
            db.query(ProductResearchResult)
            .filter_by(organization_id=org.id, product_id=product_id)
            .order_by(ProductResearchResult.created_at.desc())
            .first()
        )
        research_score = latest_research.total_score if latest_research else None
        if trend["trend"] == "rising" and trend.get("change_percent") is not None and trend["change_percent"] >= 50:
            alert, is_new = _raise_alert(
                db,
                org.id,
                kind="demand_spike",
                severity="warning",
                title=f"Demand spike: {product.name}",
                detail=(
                    f"Units sold in the last 7 days are {trend['change_percent']}% above the "
                    "previous 7 days. Check stock before the spike clears the shelf."
                ),
                related_type="product",
                related_id=str(product_id),
                method="trend_detection",
                inputs={"trend": trend, "research_total_score": research_score},
            )
            if is_new:
                raised.append({"kind": "demand_spike", "alert_id": str(alert.id), "product_id": str(product_id)})
        if trend["trend"] == "falling" and trend.get("change_percent") is not None and trend["change_percent"] <= -50:
            alert, is_new = _raise_alert(
                db,
                org.id,
                kind="demand_drop",
                severity="warning",
                title=f"Demand drop: {product.name}",
                detail=(
                    f"Units sold in the last 7 days are {abs(trend['change_percent'])}% below the "
                    "previous 7 days. Check the listing and the supplier before reordering."
                ),
                related_type="product",
                related_id=str(product_id),
                method="trend_detection",
                inputs={"trend": trend, "research_total_score": research_score},
            )
            if is_new:
                raised.append({"kind": "demand_drop", "alert_id": str(alert.id), "product_id": str(product_id)})
        if trend["trend"] == "rising":
            forecast = forecast_demand(db, org.id, product_id, now=now)
            opportunity = False
            reason = ""
            if research_score is not None and research_score >= 60:
                opportunity = True
                reason = f"Research total score is {research_score} and demand is rising."
            elif research_score is None and forecast.get("available"):
                opportunity = True
                reason = (
                    f"No research run exists yet, but demand is rising and a forecast is "
                    f"available ({forecast['forecast_value']} units over "
                    f"{forecast['horizon_days']} days)."
                )
            if opportunity:
                alert, is_new = _raise_alert(
                    db,
                    org.id,
                    kind="opportunity",
                    severity="info",
                    title=f"Product opportunity: {product.name}",
                    detail=reason,
                    related_type="product",
                    related_id=str(product_id),
                    method="trend_detection",
                    inputs={"trend": trend, "research_total_score": research_score, "forecast": forecast},
                )
                if is_new:
                    raised.append({"kind": "opportunity", "alert_id": str(alert.id), "product_id": str(product_id)})
    return raised


def scan_return_patterns(db: Session, org, *, days: int = 90, now: datetime | None = None) -> list[dict]:
    """Raise return-pattern alerts for flagged products."""
    now = now or datetime.now(timezone.utc)
    result = detect_return_patterns(db, org.id, days=days, now=now)
    raised: list[dict] = []
    for row in result.get("products", []):
        if not row["flagged"]:
            continue
        product = db.query(Product).filter_by(id=row["product_id"]).first()
        name = product.name if product else row["product_id"]
        alert, is_new = _raise_alert(
            db,
            org.id,
            kind="return_pattern",
            severity="warning",
            title=f"Return pattern: {name}",
            detail=row["reason"],
            related_type="product",
            related_id=row["product_id"],
            method="stored_movements",
            inputs={"return_rate": row["return_rate"], "units_returned": row["units_returned"]},
        )
        if is_new:
            raised.append({"kind": "return_pattern", "alert_id": str(alert.id), "product_id": row["product_id"]})
    return raised
