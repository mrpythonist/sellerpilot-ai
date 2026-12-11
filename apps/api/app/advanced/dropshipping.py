"""Dropshipping intelligence (v1.4.1).

A dropshipping seller ships nothing themselves: the supplier holds
the stock, sets the price, and ships the order. This module watches
exactly those three risks from stored data only:

- stock monitoring: the latest stored availability per mapped
  supplier product, from CSV imports and syncs.
- price monitoring: the latest stored price against the previous
  stored price.
- shipping time monitoring: the stored shipping estimate and the
  recorded shipping-change alerts.
- fulfillment monitoring: stored orders, their fulfillment state,
  and the time from order to fulfillment.

There is no live supplier API. AliExpress has no adapter (Phase 2
decision 0004 stands), and no other supplier API is configured, so
every signal here comes from stored supplier history and CSV data.
A supplier with no stored history reports unavailable, never a
guessed signal.

Supplier switching is approval-based only. The module prepares a
switch request with a persistent Decision and Approval; a human
approves it, the permission check runs again, and only then does
the stored product to supplier mapping change. No adapter contacts
a supplier.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ..agents.permissions import check_permission
from ..agents.tools import profit_calculate, supplier_matches
from ..audit import write_audit
from ..automation.decisions import build_decision, confidence_from_evidence
from ..intelligence.suppliers_intel import compute_reliability
from ..models import (
    AdvancedAlert,
    Listing,
    Order,
    Product,
    ProductSupplierMapping,
    Supplier,
    SupplierAlert,
    SupplierAvailability,
    SupplierPrice,
    SupplierProduct,
    SupplierSwitchRequest,
)
from .forecasting import ensure_aware

MONITOR_WINDOW_DAYS = 90
PRICE_SPIKE_PCT = 20.0
FAILURE_RELIABILITY = 50.0


def _get_product(db: Session, org_id, product_id):
    return db.query(Product).filter_by(id=product_id, organization_id=org_id).first()


def _latest_price(db: Session, org_id, supplier_id, supplier_product_id):
    return (
        db.query(SupplierPrice)
        .filter_by(organization_id=org_id, supplier_id=supplier_id, supplier_product_id=supplier_product_id)
        .order_by(SupplierPrice.recorded_at.desc())
        .first()
    )


def _previous_price(db: Session, org_id, supplier_id, supplier_product_id, latest_id):
    return (
        db.query(SupplierPrice)
        .filter(
            SupplierPrice.organization_id == org_id,
            SupplierPrice.supplier_id == supplier_id,
            SupplierPrice.supplier_product_id == supplier_product_id,
            SupplierPrice.id != latest_id,
        )
        .order_by(SupplierPrice.recorded_at.desc())
        .first()
    )


def _latest_availability(db: Session, org_id, supplier_id, supplier_product_id):
    return (
        db.query(SupplierAvailability)
        .filter_by(organization_id=org_id, supplier_id=supplier_id, supplier_product_id=supplier_product_id)
        .order_by(SupplierAvailability.recorded_at.desc())
        .first()
    )


def match_suppliers(db: Session, org, product_id) -> dict:
    """Product-to-supplier matching, reusing the deterministic matcher.

    Matches come from the Phase 3 supplier matching: GTIN (1.0),
    SKU (0.9), title (0.7), or text similarity at 0.6 or above.
    Each match is enriched with the latest stored price, stock, and
    shipping estimate, and with the supplier reliability score when
    enough history exists.
    """
    product = _get_product(db, org.id, product_id)
    if product is None:
        return {"available": False, "reason": "Product not found in this organization.", "matches": []}
    result = supplier_matches(db, org, product_id=str(product_id))
    matches = []
    for row in result.get("matches", []):
        supplier_id = row["supplier_id"]
        reliability = compute_reliability(db, org.id, supplier_id)
        matches.append(
            {
                **row,
                "reliability_score": reliability["score"],
                "reliability_reason": reliability["reason"],
            }
        )
    return {"available": True, "reason": None, "product_id": str(product_id), "matches": matches}


def monitor_supplier_product(db: Session, org_id, mapping: ProductSupplierMapping) -> dict:
    """Stock, price, and shipping signals for one mapped supplier product."""
    supplier_product = (
        db.query(SupplierProduct)
        .filter_by(supplier_id=mapping.supplier_id, supplier_product_id=mapping.supplier_product_id)
        .first()
    )
    latest_price = _latest_price(db, org_id, mapping.supplier_id, mapping.supplier_product_id)
    previous_price = (
        _previous_price(db, org_id, mapping.supplier_id, mapping.supplier_product_id, latest_price.id)
        if latest_price is not None
        else None
    )
    latest_availability = _latest_availability(db, org_id, mapping.supplier_id, mapping.supplier_product_id)
    price_change_pct = None
    if latest_price is not None and previous_price is not None and previous_price.price_minor:
        price_change_pct = round(
            (latest_price.price_minor - previous_price.price_minor) / previous_price.price_minor * 100.0, 1
        )
    shipping_changes = (
        db.query(SupplierAlert)
        .filter(
            SupplierAlert.organization_id == org_id,
            SupplierAlert.supplier_id == mapping.supplier_id,
            SupplierAlert.alert_type == "shipping_change",
            SupplierAlert.created_at >= datetime.now(timezone.utc) - timedelta(days=MONITOR_WINDOW_DAYS),
        )
        .count()
    )
    return {
        "supplier_id": str(mapping.supplier_id),
        "supplier_product_id": mapping.supplier_product_id,
        "match_type": mapping.match_type,
        "match_confidence": mapping.match_confidence,
        "price_minor": latest_price.price_minor if latest_price else None,
        "previous_price_minor": previous_price.price_minor if previous_price else None,
        "price_change_percent": price_change_pct,
        "price_source": "stored_history" if latest_price is not None else "unavailable",
        "in_stock": latest_availability.in_stock if latest_availability else None,
        "stock_quantity": latest_availability.quantity if latest_availability else None,
        "stock_source": "stored_history" if latest_availability is not None else "unavailable",
        "shipping_estimate_days": supplier_product.shipping_estimate_days if supplier_product else None,
        "shipping_changes_90d": shipping_changes,
        "last_checked_at": supplier_product.last_checked_at.isoformat()
        if supplier_product and supplier_product.last_checked_at
        else None,
    }


def monitor_product_suppliers(db: Session, org, product_id) -> dict:
    """Stock, price, and shipping monitoring for all mapped suppliers of a product."""
    product = _get_product(db, org.id, product_id)
    if product is None:
        return {"available": False, "reason": "Product not found in this organization.", "suppliers": []}
    mappings = db.query(ProductSupplierMapping).filter_by(organization_id=org.id, product_id=product_id).all()
    if not mappings:
        return {
            "available": False,
            "reason": "No supplier is mapped to this product yet.",
            "suppliers": [],
        }
    return {
        "available": True,
        "reason": None,
        "product_id": str(product_id),
        "suppliers": [monitor_supplier_product(db, org.id, mapping) for mapping in mappings],
    }


def monitor_fulfillment(db: Session, org_id, *, days: int = 30, now: datetime | None = None) -> dict:
    """Order fulfillment monitoring from stored orders.

    Fulfillment rate is fulfilled orders over orders with an order
    date in the window. Average fulfillment time is the mean of
    fulfilled minus ordered, over orders that have both timestamps.
    Orders unfulfilled for 3 days or more are listed as at risk.
    """
    now = now or datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    orders = (
        db.query(Order)
        .filter(Order.organization_id == org_id, Order.ordered_at.isnot(None), Order.ordered_at >= start)
        .all()
    )
    if not orders:
        return {
            "available": False,
            "reason": f"No orders with an order date in the last {days} days.",
            "fulfillment_rate": None,
        }
    fulfilled = [order for order in orders if order.fulfilled_at is not None]
    times = []
    for order in fulfilled:
        ordered_at = ensure_aware(order.ordered_at)
        fulfilled_at = ensure_aware(order.fulfilled_at)
        if ordered_at is not None and fulfilled_at is not None and fulfilled_at >= ordered_at:
            times.append((fulfilled_at - ordered_at).total_seconds() / 86400.0)
    at_risk = []
    for order in orders:
        ordered_at = ensure_aware(order.ordered_at)
        if order.fulfilled_at is None and ordered_at is not None and (now - ordered_at).days >= 3:
            at_risk.append(
                {
                    "order_id": str(order.id),
                    "order_number": order.order_number,
                    "status": order.status,
                    "ordered_at": ordered_at.isoformat(),
                    "days_unfulfilled": (now - ordered_at).days,
                }
            )
    return {
        "available": True,
        "reason": None,
        "window_days": days,
        "orders": len(orders),
        "fulfilled": len(fulfilled),
        "fulfillment_rate": round(len(fulfilled) / len(orders), 4),
        "average_fulfillment_days": round(sum(times) / len(times), 2) if times else None,
        "at_risk_count": len(at_risk),
        "at_risk": at_risk,
    }


def alternative_suppliers(db: Session, org, product_id) -> dict:
    """Unmapped supplier products that match the product.

    The same deterministic matching as match_suppliers, filtered to
    supplier products with no mapping for this product. Each
    alternative carries its latest stored price and reliability, so
    the seller can compare it with the current supplier.
    """
    result = match_suppliers(db, org, product_id)
    if not result["available"]:
        return result
    mapped = {
        (str(row.supplier_id), row.supplier_product_id)
        for row in db.query(ProductSupplierMapping).filter_by(organization_id=org.id, product_id=product_id).all()
    }
    alternatives = [row for row in result["matches"] if (row["supplier_id"], row["supplier_product_id"]) not in mapped]
    return {"available": True, "reason": None, "product_id": str(product_id), "alternatives": alternatives}


def profit_impact(db: Session, org, product_id, *, selling_price_minor: int | None = None) -> dict:
    """Profit impact per supplier, from the deterministic profit module.

    For each matched supplier, the net contribution is calculated
    with the supplier price as the product cost. The selling price
    comes from the stored listing when not given. A supplier with no
    stored price has no profit figure, never a guessed one.
    """
    product = _get_product(db, org.id, product_id)
    if product is None:
        return {"available": False, "reason": "Product not found in this organization.", "suppliers": []}
    if selling_price_minor is None:
        listing = (
            db.query(Listing)
            .filter_by(organization_id=org.id, product_id=product_id)
            .filter(Listing.price_minor.isnot(None))
            .order_by(Listing.updated_at.desc())
            .first()
        )
        selling_price_minor = listing.price_minor if listing else None
    if selling_price_minor is None:
        return {
            "available": False,
            "reason": "No selling price is stored for this product, so profit cannot be calculated.",
            "suppliers": [],
        }
    result = match_suppliers(db, org, product_id)
    rows = []
    for match in result.get("matches", []):
        if match["price_minor"] is None:
            rows.append({**match, "net_minor": None, "reason": "No stored price for this supplier product."})
            continue
        calculation = profit_calculate(
            db,
            org,
            product_id=str(product_id),
            selling_price_minor=selling_price_minor,
            product_cost_minor=match["price_minor"],
        )
        if "error" in calculation:
            rows.append({**match, "net_minor": None, "reason": calculation["error"]})
            continue
        rows.append(
            {
                **match,
                "net_minor": calculation.get("net_contribution_minor"),
                "margin_bps": calculation.get("margin_bps"),
                "break_even_minor": calculation.get("break_even_price_minor"),
                "reason": None,
            }
        )
    calculable = [row for row in rows if row.get("net_minor") is not None]
    return {
        "available": bool(calculable),
        "reason": None if calculable else "No matched supplier has a stored price.",
        "product_id": str(product_id),
        "selling_price_minor": selling_price_minor,
        "suppliers": sorted(rows, key=lambda row: (row.get("net_minor") is None, -(row.get("net_minor") or 0))),
    }


def check_supplier_failures(db: Session, org, *, now: datetime | None = None) -> list[dict]:
    """Raise failure alerts for suppliers whose stored signals are bad.

    A failure alert fires when a mapped supplier's reliability score
    is below 50, when its latest stored availability is out of stock,
    or when its latest price rose more than 20 percent over the
    previous stored price. Alerts are idempotent: an open alert of
    the same kind for the same supplier is reused. The caller commits.
    """
    now = now or datetime.now(timezone.utc)
    raised: list[dict] = []
    mappings = db.query(ProductSupplierMapping).filter_by(organization_id=org.id).all()
    seen_suppliers: set[str] = set()
    for mapping in mappings:
        if str(mapping.supplier_id) in seen_suppliers:
            continue
        seen_suppliers.add(str(mapping.supplier_id))
        supplier = db.query(Supplier).filter_by(id=mapping.supplier_id).first()
        name = supplier.name if supplier else str(mapping.supplier_id)
        signals = monitor_supplier_product(db, org.id, mapping)
        reliability = compute_reliability(db, org.id, mapping.supplier_id, now=now)
        failures: list[str] = []
        if reliability["score"] is not None and reliability["score"] < FAILURE_RELIABILITY:
            failures.append(f"reliability score {reliability['score']} is below {FAILURE_RELIABILITY}")
        if signals["in_stock"] is False:
            failures.append("latest stored availability is out of stock")
        if signals["price_change_percent"] is not None and signals["price_change_percent"] > PRICE_SPIKE_PCT:
            failures.append(f"price rose {signals['price_change_percent']}% over the previous stored price")
        if not failures:
            continue
        existing = (
            db.query(AdvancedAlert)
            .filter_by(
                organization_id=org.id,
                kind="supplier_failure",
                status="open",
                related_type="supplier",
                related_id=str(mapping.supplier_id),
            )
            .first()
        )
        if existing is not None:
            raised.append({"alert_id": str(existing.id), "supplier_id": str(mapping.supplier_id), "reused": True})
            continue
        alert = AdvancedAlert(
            organization_id=org.id,
            kind="supplier_failure",
            severity="critical",
            title=f"Supplier failure risk: {name}",
            detail="; ".join(failures) + ".",
            related_type="supplier",
            related_id=str(mapping.supplier_id),
            method="stored_history",
            inputs_json={"reliability_score": reliability["score"], "signals": signals},
        )
        db.add(alert)
        db.flush()
        raised.append({"alert_id": str(alert.id), "supplier_id": str(mapping.supplier_id), "reused": False})
    return raised


def request_supplier_switch(
    db: Session,
    org,
    *,
    product_id,
    to_supplier_id,
    to_supplier_product_id,
    reason: str,
    user=None,
) -> tuple[SupplierSwitchRequest | None, str | None]:
    """Prepare an approval-based supplier switch.

    Creates the switch request with a persistent Decision and an
    Approval for action type supplier_switch. The mapping does not
    change here. The seller approves in the Approval Centre, and
    only then does execute_supplier_switch run.
    """
    product = _get_product(db, org.id, product_id)
    if product is None:
        return None, "Product not found in this organization."
    to_supplier = db.query(Supplier).filter_by(id=to_supplier_id, organization_id=org.id).first()
    if to_supplier is None:
        return None, "Target supplier not found in this organization."
    to_product = (
        db.query(SupplierProduct)
        .filter_by(supplier_id=to_supplier_id, supplier_product_id=to_supplier_product_id)
        .first()
    )
    if to_product is None:
        return None, "Target supplier product not found."
    current = db.query(ProductSupplierMapping).filter_by(organization_id=org.id, product_id=product_id).first()
    if current is not None and str(current.supplier_id) == str(to_supplier_id):
        return None, "The product is already mapped to this supplier."
    pending = (
        db.query(SupplierSwitchRequest)
        .filter_by(organization_id=org.id, product_id=product_id, status="pending")
        .first()
    )
    if pending is not None:
        return None, "A supplier switch request is already pending for this product."
    impact = profit_impact(db, org, product_id)
    evidence: dict = {
        "product_id": str(product_id),
        "to_supplier_id": str(to_supplier_id),
        "to_supplier_product_id": to_supplier_product_id,
        "from_supplier_id": str(current.supplier_id) if current else None,
        "profit_impact": impact,
    }
    expected = ["product", "target_supplier", "profit_impact"]
    available = ["product", "target_supplier"]
    if impact.get("available"):
        available.append("profit_impact")
    confidence, confidence_reason = confidence_from_evidence(available, expected)
    decision, approval = build_decision(
        db,
        org,
        trigger="supplier_switch",
        evidence=evidence,
        data_sources=["stored_supplier_history", "deterministic_profit"],
        analysis=(
            f"Switch product '{product.name}' to supplier '{to_supplier.name}' " f"({to_supplier_product_id}). {reason}"
        ),
        recommendation=f"Switch to supplier '{to_supplier.name}'.",
        confidence=confidence,
        confidence_reason=confidence_reason,
        estimated_financial_impact_minor=None,
        financial_impact_calculable=False,
        risk_assessment=(
            "Switching changes the fulfilment source. The new supplier has not been contacted; "
            "verify its stock and shipping before approving."
        ),
        required_permission="execute",
        action_type="supplier_switch",
        action_payload={"product_id": str(product_id)},
        requires_approval=True,
        requested_by=user,
    )
    request = SupplierSwitchRequest(
        organization_id=org.id,
        product_id=product_id,
        from_supplier_id=current.supplier_id if current else None,
        to_supplier_id=to_supplier_id,
        from_supplier_product_id=current.supplier_product_id if current else None,
        to_supplier_product_id=to_supplier_product_id,
        reason=reason,
        decision_id=decision.id if decision else None,
        approval_id=approval.id if approval else None,
        status="pending",
        created_by=user.email if user else "system",
    )
    db.add(request)
    db.flush()
    if approval is not None:
        approval.action_payload_json = {
            **(approval.action_payload_json or {}),
            "supplier_switch_request_id": str(request.id),
        }
        db.flush()
    return request, None


def execute_supplier_switch(db: Session, org, request: SupplierSwitchRequest, *, user=None) -> dict:
    """Execute an approved supplier switch, after a permission check.

    The permission check runs again at execution time: an emergency
    stop or a permission level below execute still blocks the switch.
    On success the old mapping is replaced with a manual mapping to
    the new supplier, and the request is marked executed with an
    audit log row. No adapter contacts a supplier.
    """
    check = check_permission(
        db,
        organization_id=org.id,
        agent_name="supplier_intelligence",
        action_type="supplier_switch",
        approval_granted=True,
    )
    if not check["allowed"]:
        request.status = "failed"
        db.flush()
        return {"executed": False, "reason": check["reason"]}
    existing = db.query(ProductSupplierMapping).filter_by(organization_id=org.id, product_id=request.product_id).all()
    for mapping in existing:
        db.delete(mapping)
    db.add(
        ProductSupplierMapping(
            organization_id=org.id,
            product_id=request.product_id,
            supplier_id=request.to_supplier_id,
            supplier_product_id=request.to_supplier_product_id,
            match_type="manual",
            match_confidence=1.0,
        )
    )
    request.status = "executed"
    db.flush()
    write_audit(
        db,
        action="supplier_switch_executed",
        resource_type="supplier_switch_request",
        resource_id=str(request.id),
        result="success",
        organization_id=org.id,
        user_id=user.id if user else None,
        details={
            "product_id": str(request.product_id),
            "from_supplier_id": str(request.from_supplier_id) if request.from_supplier_id else None,
            "to_supplier_id": str(request.to_supplier_id),
        },
    )
    return {"executed": True, "reason": None}
