"""Product research and explainable ranking (v0.7).

Computed from stored data only: orders, listings, imported
reviews, supplier mappings and products, the latest profit
calculation, and inventory levels. A dimension whose inputs are
missing is null and is listed in missing_data, never guessed.
Weights and dimension mappings are settled in
docs/decisions/0006-research-ranking.md.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ..models import (
    Listing,
    Order,
    OrderItem,
    Product,
    ProductReview,
    ProductSupplierMapping,
    ProfitCalculation,
    Store,
    SupplierProduct,
)

RANKING_WEIGHTS = {
    "demand": 0.20,
    "sales_velocity": 0.15,
    "trend_momentum": 0.10,
    "competition": 0.10,
    "exact_supplier_match": 0.10,
    "supplier_availability": 0.10,
    "shipping": 0.05,
    "profitability": 0.10,
    "returns_risk": 0.05,
    "compliance_risk": 0.03,
    "data_confidence": 0.02,
}


def _units_sold(db: Session, product_id, start: datetime, end: datetime) -> int:
    rows = (
        db.query(OrderItem.quantity)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(
            OrderItem.product_id == product_id,
            Order.ordered_at.isnot(None),
            Order.ordered_at >= start,
            Order.ordered_at < end,
        )
        .all()
    )
    return sum(row[0] for row in rows)


def _orders_in_window(db: Session, org_id, start: datetime, end: datetime) -> int:
    return (
        db.query(Order)
        .filter(
            Order.organization_id == org_id,
            Order.ordered_at.isnot(None),
            Order.ordered_at >= start,
            Order.ordered_at < end,
        )
        .count()
    )


def compute_research(db: Session, org_id, product: Product, now: datetime | None = None) -> dict:
    """Compute research dimensions for one product from stored data.

    Returns dimension scores (0-100 or None), evidence, missing data
    notes, a total score, and a confidence score.
    """
    now = now or datetime.now(timezone.utc)
    day7 = now - timedelta(days=7)
    day14 = now - timedelta(days=14)
    day30 = now - timedelta(days=30)

    scores: dict[str, float | None] = {}
    evidence: dict = {}
    missing: list[str] = []

    units_30 = _units_sold(db, product.id, day30, now)
    units_7 = _units_sold(db, product.id, day7, now)
    units_prior7 = _units_sold(db, product.id, day14, day7)
    orders_30 = _orders_in_window(db, org_id, day30, now)
    evidence["units_sold_30d"] = units_30
    evidence["units_sold_7d"] = units_7
    evidence["units_sold_prior_7d"] = units_prior7
    evidence["orders_in_30d"] = orders_30

    if orders_30 == 0:
        scores["demand"] = None
        scores["sales_velocity"] = None
        scores["trend_momentum"] = None
        missing.append("No orders in the last 30 days, so demand, sales velocity and trend momentum are unavailable.")
    else:
        scores["demand"] = min(100.0, units_30 * 5.0)
        velocity_7 = units_7 / 7.0
        scores["sales_velocity"] = min(100.0, velocity_7 * 50.0)
        evidence["sales_velocity_per_day_7d"] = round(velocity_7, 3)
        if units_prior7 == 0 and units_7 == 0:
            scores["trend_momentum"] = None
            missing.append("No sales in either 7 day window, so trend momentum is unavailable.")
        else:
            prior_velocity = units_prior7 / 7.0
            momentum = (velocity_7 - prior_velocity) / max(prior_velocity, 0.1)
            momentum = max(-1.0, min(1.0, momentum))
            scores["trend_momentum"] = round(50.0 + 50.0 * momentum, 2)
            evidence["trend_momentum"] = round(momentum, 3)

    if orders_30 == 0:
        scores["seven_day_demand"] = None
        evidence["seven_day_demand_available"] = False
        missing.append("Seven day demand is unavailable: no orders in the last 7 days.")
    else:
        scores["seven_day_demand"] = units_7
        evidence["seven_day_demand_available"] = True

    reviews = db.query(ProductReview).filter_by(organization_id=org_id, product_id=product.id).all()
    if reviews:
        ratings = [review.rating for review in reviews]
        evidence["review_count"] = len(reviews)
        evidence["average_rating"] = round(sum(ratings) / len(ratings), 2)
        scores["review"] = round((sum(ratings) / len(ratings)) / 5.0 * 100.0, 2)
    else:
        scores["review"] = None
        evidence["review_count"] = 0
        missing.append("No imported reviews for this product, so review analysis is unavailable.")

    category_listings = 0
    if product.category:
        category_listings = (
            db.query(Listing)
            .join(Product, Product.id == Listing.product_id)
            .filter(
                Listing.organization_id == org_id,
                Product.category == product.category,
                Listing.id.isnot(None),
            )
            .count()
        )
    other_category_listings = max(0, category_listings - 1)
    evidence["listings_in_category"] = category_listings
    if category_listings == 0:
        scores["competition"] = None
        missing.append("No listings in this product category, so competition is unavailable.")
    else:
        scores["competition"] = float(max(0, 100 - other_category_listings * 5))
    product_listings = db.query(Listing).filter_by(organization_id=org_id, product_id=product.id).all()
    evidence["listings_for_product"] = len(product_listings)
    if len(product_listings) >= 2:
        prices = [listing.price_minor for listing in product_listings if listing.price_minor is not None]
        if len(prices) >= 2:
            evidence["price_spread_minor"] = max(prices) - min(prices)
            evidence["lowest_price_minor"] = min(prices)
            evidence["highest_price_minor"] = max(prices)

    mappings = db.query(ProductSupplierMapping).filter_by(organization_id=org_id, product_id=product.id).all()
    if mappings:
        best = max(mapping.match_confidence for mapping in mappings)
        scores["exact_supplier_match"] = round(best * 100.0, 2)
        evidence["supplier_mappings"] = len(mappings)
        evidence["best_match_type"] = max(mappings, key=lambda m: m.match_confidence).match_type
        in_stock = 0
        shipping_days: list[int] = []
        for mapping in mappings:
            supplier_product = (
                db.query(SupplierProduct)
                .filter_by(supplier_id=mapping.supplier_id, supplier_product_id=mapping.supplier_product_id)
                .first()
            )
            if supplier_product is None:
                continue
            if supplier_product.stock_quantity is not None and supplier_product.stock_quantity > 0:
                in_stock += 1
            if supplier_product.shipping_estimate_days is not None:
                shipping_days.append(supplier_product.shipping_estimate_days)
        scores["supplier_availability"] = round(in_stock / len(mappings) * 100.0, 2)
        evidence["supplier_products_in_stock"] = in_stock
        evidence["supplier_products_checked"] = len(mappings)
        if shipping_days:
            best_shipping = min(shipping_days)
            evidence["best_shipping_estimate_days"] = best_shipping
            if best_shipping <= 3:
                scores["shipping"] = 100.0
            elif best_shipping <= 7:
                scores["shipping"] = 70.0
            elif best_shipping <= 14:
                scores["shipping"] = 40.0
            else:
                scores["shipping"] = 20.0
        else:
            scores["shipping"] = None
            missing.append("No shipping estimate on any mapped supplier product, so shipping is unavailable.")
    else:
        scores["exact_supplier_match"] = None
        scores["supplier_availability"] = None
        scores["shipping"] = None
        missing.append(
            "No supplier mapping for this product, so supplier match, availability and shipping are unavailable."
        )

    latest_profit = (
        db.query(ProfitCalculation)
        .filter_by(organization_id=org_id, product_id=product.id)
        .order_by(ProfitCalculation.created_at.desc())
        .first()
    )
    if latest_profit is not None and latest_profit.margin_bps is not None:
        margin_percent = latest_profit.margin_bps / 100.0
        scores["profitability"] = float(max(0.0, min(100.0, margin_percent / 40.0 * 100.0)))
        evidence["latest_margin_percent"] = round(margin_percent, 2)
        evidence["latest_profit_calculation_id"] = str(latest_profit.id)
        if latest_profit.selling_price_minor and latest_profit.selling_price_minor > 0:
            return_share = latest_profit.return_allowance_minor / latest_profit.selling_price_minor
            if return_share <= 0.02:
                scores["returns_risk"] = 100.0
            elif return_share >= 0.15:
                scores["returns_risk"] = 0.0
            else:
                scores["returns_risk"] = round(100.0 - (return_share - 0.02) / 0.13 * 100.0, 2)
            evidence["return_allowance_share"] = round(return_share, 4)
        else:
            scores["returns_risk"] = None
            missing.append("Latest profit calculation has no selling price, so returns risk is unavailable.")
    else:
        scores["profitability"] = None
        scores["returns_risk"] = None
        missing.append("No profit calculation for this product, so profitability and returns risk are unavailable.")

    completeness = 0
    if product.gtin or product.upc or product.ean:
        completeness += 25
    if product.category:
        completeness += 25
    if product.description:
        completeness += 25
    if product.brand:
        completeness += 25
    scores["compliance_risk"] = float(completeness)
    evidence["compliance_completeness"] = completeness
    evidence["compliance_note"] = (
        "Completeness of stored identifiers and fields only. This is not a legal compliance check."
    )

    available_weight = sum(weight for name, weight in RANKING_WEIGHTS.items() if scores.get(name) is not None)
    total_weight = sum(RANKING_WEIGHTS.values())
    confidence = round(available_weight / total_weight, 4) if total_weight else 0.0
    scores["data_confidence"] = round(confidence * 100.0, 2)
    if available_weight > 0:
        total = sum(
            scores[name] * RANKING_WEIGHTS[name]
            for name in RANKING_WEIGHTS
            if name != "data_confidence" and scores.get(name) is not None
        ) / sum(
            RANKING_WEIGHTS[name]
            for name in RANKING_WEIGHTS
            if name != "data_confidence" and scores.get(name) is not None
        )
        total_score = round(total, 2)
    else:
        total_score = None
        missing.append("No evidence exists for this product, so no total score can be computed.")

    return {
        "dimension_scores": scores,
        "evidence": evidence,
        "missing_data": missing,
        "total_score": total_score,
        "confidence_score": confidence,
    }


def category_trends(db: Session, org_id, provider: str | None = None, now: datetime | None = None) -> list[dict]:
    """Category aggregates from the seller's own stored data.

    Units sold come from synced orders, listing counts from synced
    listings. This is not a live marketplace trend feed.
    """
    now = now or datetime.now(timezone.utc)
    day30 = now - timedelta(days=30)
    day7 = now - timedelta(days=7)
    day14 = now - timedelta(days=14)
    products = db.query(Product).filter_by(organization_id=org_id, deleted_at=None).all()
    by_category: dict[str, dict] = {}
    for product in products:
        category = product.category or "Uncategorized"
        entry = by_category.setdefault(
            category,
            {
                "category": category,
                "products": 0,
                "listings": 0,
                "units_sold_30d": 0,
                "units_sold_7d": 0,
                "units_sold_prior_7d": 0,
                "prices": [],
            },
        )
        entry["products"] += 1
        listings = db.query(Listing).filter_by(organization_id=org_id, product_id=product.id)
        if provider:
            listings = listings.join(Store, Listing.store_id == Store.id).filter(Store.provider == provider)
        listings = listings.all()
        entry["listings"] += len(listings)
        for listing in listings:
            if listing.price_minor is not None:
                entry["prices"].append(listing.price_minor)
        entry["units_sold_30d"] += _units_sold(db, product.id, day30, now)
        entry["units_sold_7d"] += _units_sold(db, product.id, day7, now)
        entry["units_sold_prior_7d"] += _units_sold(db, product.id, day14, day7)
    trends = []
    for entry in by_category.values():
        prices = sorted(entry["prices"])
        median_price = prices[len(prices) // 2] if prices else None
        prior = entry["units_sold_prior_7d"]
        current = entry["units_sold_7d"]
        if prior == 0 and current == 0:
            momentum = None
        else:
            momentum = round((current - prior) / max(prior, 1), 3)
        trends.append(
            {
                "category": entry["category"],
                "products": entry["products"],
                "listings": entry["listings"],
                "units_sold_30d": entry["units_sold_30d"],
                "units_sold_7d": entry["units_sold_7d"],
                "units_sold_prior_7d": prior,
                "trend_momentum": momentum,
                "median_price_minor": median_price,
                "data_available": entry["units_sold_30d"] > 0 or entry["listings"] > 0,
            }
        )
    trends.sort(key=lambda row: row["units_sold_30d"], reverse=True)
    return trends
