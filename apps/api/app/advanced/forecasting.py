"""Transparent demand and inventory forecasting (v1.4).

No machine learning, no ML model, no "AI predicts" claim. Three
methods, all recomputable by hand from the stored order history:

- moving_average: the mean of the last 7 daily unit totals.
- linear_trend: least squares fit on the daily totals; the forecast
  is the fitted value for the coming days.
- seasonal_naive: for each coming day, the mean of the same weekday
  in the stored history.

Every forecast carries its method, its inputs, and a 95 percent
interval from the residual standard deviation, plus a confidence
score from the coefficient of variation. A product with fewer than
14 days of stored history gets no forecast: the result is
unavailable with the reason stated, never an invented number.

Inventory forecasting reuses the Phase 3 velocity (units sold per
day from orders in the last 30 days) and the stored available stock:
days until stockout and the date a reorder must be placed.
"""

import math
import statistics
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ..intelligence.inventory import DEFAULT_LEAD_TIME_DAYS, velocity_per_day
from ..models import InventoryLevel, Order, OrderItem, Product

MIN_HISTORY_DAYS = 14
SERIES_DAYS = 30
MOVING_WINDOW_DAYS = 7
Z_95 = 1.96


def ensure_aware(value: datetime | None) -> datetime | None:
    """Make a stored timestamp timezone aware.

    SQLite returns naive datetimes, PostgreSQL returns aware ones.
    Stored timestamps are UTC, so a naive value is treated as UTC
    instead of raising a naive versus aware comparison error.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def daily_units(db: Session, org_id, product_id, days: int = SERIES_DAYS, end: datetime | None = None) -> list[dict]:
    """Daily units sold for a product, one row per day, zeros included.

    The series always covers whole days ending at `end`, so a day
    with no orders is a zero, not a gap. Orders without an ordered_at
    timestamp are not counted, because they have no day to belong to.
    """
    end = end or datetime.now(timezone.utc)
    end_day = end.date()
    start_day = end_day - timedelta(days=days - 1)
    rows = (
        db.query(OrderItem.quantity, Order.ordered_at)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(
            OrderItem.product_id == product_id,
            Order.organization_id == org_id,
            Order.ordered_at.isnot(None),
            Order.ordered_at >= datetime(start_day.year, start_day.month, start_day.day, tzinfo=timezone.utc),
            Order.ordered_at
            < datetime(end_day.year, end_day.month, end_day.day, tzinfo=timezone.utc) + timedelta(days=1),
        )
        .all()
    )
    totals: dict[date, int] = {}
    for quantity, ordered_at in rows:
        totals[ordered_at.date()] = totals.get(ordered_at.date(), 0) + int(quantity)
    series = []
    for offset in range(days):
        day = start_day + timedelta(days=offset)
        series.append({"date": day.isoformat(), "units": totals.get(day, 0)})
    return series


def _interval(values: list[float], forecast: float) -> tuple[float, float]:
    """95 percent interval from the residual standard deviation."""
    if len(values) < 2:
        return round(max(0.0, forecast), 2), round(forecast, 2)
    std = statistics.pstdev(values)
    half = Z_95 * std
    return round(max(0.0, forecast - half), 2), round(forecast + half, 2)


def _confidence(values: list[float]) -> float:
    """Confidence from the coefficient of variation, 0 to 1.

    A steady series scores near 1; a series whose standard
    deviation is as large as its mean scores near 0. A series of
    all zeros has no variation to judge, so it scores 0.
    """
    if not values:
        return 0.0
    mean = statistics.fmean(values)
    if mean <= 0:
        return 0.0
    std = statistics.pstdev(values)
    return round(max(0.0, min(1.0, 1.0 - std / mean)), 2)


def moving_average_forecast(series: list[dict], horizon_days: int = 7) -> dict:
    """Forecast total units over the horizon as the 7-day mean times horizon."""
    values = [row["units"] for row in series[-MOVING_WINDOW_DAYS:]]
    mean = statistics.fmean(values)
    total = round(mean * horizon_days, 2)
    lower, upper = _interval(values, total)
    return {
        "method": "moving_average",
        "forecast_value": total,
        "lower_bound": lower,
        "upper_bound": upper,
        "confidence": _confidence(values),
        "inputs": {
            "window_days": MOVING_WINDOW_DAYS,
            "horizon_days": horizon_days,
            "last_window_units": values,
            "window_mean_per_day": round(mean, 2),
        },
    }


def linear_trend_forecast(series: list[dict], horizon_days: int = 7) -> dict:
    """Least squares forecast: fitted daily values summed over the horizon."""
    values = [float(row["units"]) for row in series]
    n = len(values)
    xs = list(range(n))
    mean_x = statistics.fmean(xs)
    mean_y = statistics.fmean(values)
    numerator = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, values))
    denominator = sum((x - mean_x) ** 2 for x in xs)
    slope = numerator / denominator if denominator else 0.0
    intercept = mean_y - slope * mean_x
    fitted = [intercept + slope * t for t in range(n, n + horizon_days)]
    total = round(sum(max(0.0, value) for value in fitted), 2)
    residuals = [values[i] - (intercept + slope * i) for i in range(n)]
    lower, upper = _interval(residuals, total)
    return {
        "method": "linear_trend",
        "forecast_value": total,
        "lower_bound": lower,
        "upper_bound": upper,
        "confidence": _confidence(values),
        "inputs": {
            "series_days": n,
            "horizon_days": horizon_days,
            "slope_per_day": round(slope, 4),
            "intercept": round(intercept, 2),
            "fitted_daily": [round(value, 2) for value in fitted],
        },
    }


def seasonal_naive_forecast(series: list[dict], horizon_days: int = 7) -> dict:
    """Same-weekday forecast: each coming day uses its weekday mean from history."""
    by_weekday: dict[int, list[int]] = {}
    for row in series:
        weekday = date.fromisoformat(row["date"]).weekday()
        by_weekday.setdefault(weekday, []).append(row["units"])
    last_date = date.fromisoformat(series[-1]["date"])
    daily: list[float] = []
    for offset in range(1, horizon_days + 1):
        day = last_date + timedelta(days=offset)
        past = by_weekday.get(day.weekday(), [])
        daily.append(statistics.fmean(past) if past else 0.0)
    total = round(sum(daily), 2)
    all_values = [float(row["units"]) for row in series]
    lower, upper = _interval(all_values, total)
    return {
        "method": "seasonal_naive",
        "forecast_value": total,
        "lower_bound": lower,
        "upper_bound": upper,
        "confidence": _confidence(all_values),
        "inputs": {
            "series_days": len(series),
            "horizon_days": horizon_days,
            "forecast_daily": [round(value, 2) for value in daily],
            "weekday_means": {
                str(weekday): round(statistics.fmean(values), 2) for weekday, values in sorted(by_weekday.items())
            },
        },
    }


METHODS = {
    "moving_average": moving_average_forecast,
    "linear_trend": linear_trend_forecast,
    "seasonal_naive": seasonal_naive_forecast,
}


def forecast_demand(
    db: Session,
    org_id,
    product_id,
    *,
    method: str = "moving_average",
    horizon_days: int = 7,
    now: datetime | None = None,
) -> dict:
    """Forecast demand for one product over the next horizon days.

    Returns available False with a reason when the product does not
    exist or has fewer than 14 days of stored history. The caller
    stores the returned dict as a Forecast row.
    """
    now = now or datetime.now(timezone.utc)
    product = db.query(Product).filter_by(id=product_id, organization_id=org_id).first()
    if product is None:
        return {
            "available": False,
            "reason": "Product not found in this organization.",
            "method": method,
            "horizon_days": horizon_days,
            "inputs": {},
        }
    if method not in METHODS:
        return {
            "available": False,
            "reason": f"Unknown forecast method: {method}.",
            "method": method,
            "horizon_days": horizon_days,
            "inputs": {},
        }
    series = daily_units(db, org_id, product_id, days=SERIES_DAYS, end=now)
    days_with_orders = sum(1 for row in series if row["units"] > 0)
    if days_with_orders < MIN_HISTORY_DAYS:
        return {
            "available": False,
            "reason": (
                f"Only {days_with_orders} days with orders in the last {SERIES_DAYS} days; "
                f"at least {MIN_HISTORY_DAYS} are needed for a demand forecast."
            ),
            "method": method,
            "horizon_days": horizon_days,
            "inputs": {"series_days": SERIES_DAYS, "days_with_orders": days_with_orders},
        }
    result = METHODS[method](series, horizon_days=horizon_days)
    result["available"] = True
    result["reason"] = None
    result["horizon_days"] = horizon_days
    result["inputs"]["series_days"] = SERIES_DAYS
    result["inputs"]["days_with_orders"] = days_with_orders
    return result


def detect_trend(series: list[dict]) -> dict:
    """Detect the trend in a daily series: rising, falling, or stable.

    Compares the mean of the last 7 days with the mean of the
    previous 7 days, and the least squares slope over the whole
    series. A trend needs a slope of at least 0.05 units per day and
    a window change of at least 10 percent in the same direction.
    Fewer than 14 points means the trend is unavailable.
    """
    if len(series) < MIN_HISTORY_DAYS:
        return {
            "available": False,
            "reason": f"Only {len(series)} days of history; at least {MIN_HISTORY_DAYS} are needed.",
            "trend": None,
        }
    values = [float(row["units"]) for row in series]
    recent = values[-7:]
    previous = values[-14:-7]
    recent_mean = statistics.fmean(recent)
    previous_mean = statistics.fmean(previous)
    if previous_mean > 0:
        change_pct = round((recent_mean - previous_mean) / previous_mean * 100.0, 1)
    else:
        change_pct = None
    n = len(values)
    mean_x = statistics.fmean(range(n))
    mean_y = statistics.fmean(values)
    denominator = sum((x - mean_x) ** 2 for x in range(n))
    slope = sum((x - mean_x) * (y - mean_y) for x, y in enumerate(values)) / denominator if denominator else 0.0
    if slope >= 0.05 and (change_pct is None or change_pct >= 10.0):
        trend = "rising"
    elif slope <= -0.05 and (change_pct is None or change_pct <= -10.0):
        trend = "falling"
    else:
        trend = "stable"
    return {
        "available": True,
        "reason": None,
        "trend": trend,
        "slope_per_day": round(slope, 4),
        "recent_7_day_mean": round(recent_mean, 2),
        "previous_7_day_mean": round(previous_mean, 2),
        "change_percent": change_pct,
    }


def forecast_inventory(
    db: Session,
    org_id,
    product_id,
    *,
    lead_time_days: int | None = None,
    now: datetime | None = None,
) -> dict:
    """Forecast when a product runs out and when to reorder.

    Uses the Phase 3 velocity and the stored available stock. With
    no velocity (no orders in the last 30 days) or no inventory
    level, the forecast is unavailable with the reason stated.
    """
    now = now or datetime.now(timezone.utc)
    velocity = velocity_per_day(db, product_id, now)
    if velocity is None:
        return {
            "available": False,
            "reason": "Velocity is unavailable: no orders in the last 30 days.",
            "method": "moving_average",
            "horizon_days": 0,
            "inputs": {},
        }
    level = (
        db.query(InventoryLevel)
        .filter_by(organization_id=org_id, product_id=product_id)
        .order_by(InventoryLevel.updated_at.desc())
        .first()
    )
    if level is None:
        return {
            "available": False,
            "reason": "No inventory level is stored for this product.",
            "method": "moving_average",
            "horizon_days": 0,
            "inputs": {"velocity_per_day": round(velocity, 3)},
        }
    available = level.quantity_available
    lead = lead_time_days if lead_time_days is not None else DEFAULT_LEAD_TIME_DAYS
    days_left = available / velocity if velocity > 0 else None
    stockout_date = (now.date() + timedelta(days=math.ceil(days_left))).isoformat() if days_left is not None else None
    reorder_date = (
        (now.date() + timedelta(days=max(0, math.ceil(days_left) - lead))).isoformat()
        if days_left is not None
        else None
    )
    return {
        "available": True,
        "reason": None,
        "method": "moving_average",
        "horizon_days": math.ceil(days_left) if days_left is not None else 0,
        "forecast_value": round(days_left, 1) if days_left is not None else None,
        "lower_bound": None,
        "upper_bound": None,
        "confidence": None,
        "inputs": {
            "velocity_per_day": round(velocity, 3),
            "available": available,
            "lead_time_days": lead,
            "days_of_inventory": round(days_left, 1) if days_left is not None else None,
            "stockout_date": stockout_date,
            "reorder_by_date": reorder_date,
        },
    }
