"""Advanced intelligence (v1.4) and dropshipping intelligence (v1.4.1).

Everything here is computed from stored data only with transparent
statistics: moving averages, least squares trend, and seasonal naive
forecasts, with the method, inputs, and confidence interval stored
next to every forecast. There is no machine learning in this package
and no model is claimed. Profit always comes from the deterministic
Phase 3 profit module, never from a language model.
"""

from .forecasting import (
    MIN_HISTORY_DAYS,
    daily_units,
    detect_trend,
    forecast_demand,
    forecast_inventory,
    linear_trend_forecast,
    moving_average_forecast,
    seasonal_naive_forecast,
)

__all__ = [
    "MIN_HISTORY_DAYS",
    "daily_units",
    "detect_trend",
    "forecast_demand",
    "forecast_inventory",
    "linear_trend_forecast",
    "moving_average_forecast",
    "seasonal_naive_forecast",
]
