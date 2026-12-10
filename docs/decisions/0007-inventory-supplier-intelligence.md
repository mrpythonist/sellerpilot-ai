# Decision 0007: Inventory velocity, alerts, and supplier reliability (v0.9)

Date: 2026-12-10
Status: Accepted

## Context

Inventory and supplier intelligence must come from recorded history:
stock movements, synced orders, supplier price and availability
history. Where history is missing, the figure is unavailable, not
estimated from a guess.

## Decision

- Inventory velocity is units sold per day from order items whose
  order has an `ordered_at` in the last 30 days. With no orders in
  the window, velocity is unavailable and days of inventory is
  null. Days of inventory is available quantity divided by
  velocity, rounded to one decimal place.
- Stockout is available quantity 0, or days of inventory at or
  below the supplier lead time. Overstock is days of inventory
  above 90 days. Thresholds are constants in
  `app/intelligence/inventory.py` and are recorded on the alert.
- A reorder recommendation exists only when velocity is known. It
  is `ceil(velocity * (lead_time_days + safety_days)) - available`,
  floored at 0, with lead time from the best in-stock mapped
  supplier's shipping estimate, or 7 days when no supplier is
  mapped (recorded as an assumption), and safety stock of 7 days.
- Discrepancy alerts are raised when a level row is internally
  inconsistent (available is not on hand minus reserved) or when a
  level has not synced in 7 days while its store has synced more
  recently. Stock movements are the history; a manual adjustment
  writes a movement with reason `adjustment`.
- Alerts are recomputed idempotently: an open alert of the same
  type for the same product and store is reused, and alerts whose
  condition no longer holds are resolved.
- Supplier reliability is computed from recorded history only,
  over the last 90 days: availability is the in-stock share of
  availability records (50 percent of the score), price stability
  is 100 minus 5 per price increase, floored at 0 (30 percent),
  shipping stability is 100 minus 10 per shipping estimate change,
  floored at 0 (20 percent). Fewer than 5 history records means
  no score, with reason `insufficient_data`. The score is stored
  with its components, never as a bare number.
- Price change alerts are created during CSV price imports by
  comparing the new price with the previous latest price.
  Availability alerts are created when an availability import
  flips in-stock state. Shipping estimate alerts are created when
  a catalog import changes the estimate. A discontinued candidate
  is a supplier product not checked in 90 days whose latest
  availability is out of stock; it is labelled a candidate, not a
  confirmed discontinuation.
