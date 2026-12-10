"""Tool registry (v1.0).

Agents call tools, they do not call marketplace APIs or the
database directly. Every tool has a typed input and output, and
every call is timed and stored as an agent_tool_calls row by the
engine. Profit always comes from the deterministic profit module
through the profit_calculate tool; no tool lets a language model
produce a profit figure.
"""

import time
import uuid

from sqlalchemy.orm import Session

from ..integrations.suppliers import match_supplier_product
from ..intelligence.inventory import evaluate_level
from ..intelligence.profit import ProfitInputs, calculate_profit
from ..intelligence.research import category_trends, compute_research
from ..intelligence.similarity import text_similarity
from ..intelligence.suppliers_intel import compute_reliability
from ..models import (
    AgentToolCall,
    InventoryLevel,
    Listing,
    Order,
    Product,
    ProfitCalculation,
    SupplierProduct,
)
from .listing import score_listing, suggest_description, suggest_keywords, suggest_title
from .orders import detect_order_exceptions
from .support import classify_message


def _tool(name: str, description: str):
    def decorator(func):
        func.tool_name = name
        func.tool_description = description
        return func

    return decorator


@_tool("research_compute", "Compute explainable research dimensions for one product from stored data.")
def research_compute(db: Session, org, *, product_id: str, **kwargs) -> dict:
    product = db.query(Product).filter_by(id=uuid.UUID(product_id), organization_id=org.id).first()
    if product is None:
        return {"error": "Product not found.", "product_id": product_id}
    return compute_research(db, org.id, product)


@_tool("research_trends", "Category trends from the organization's own stored listings and orders.")
def research_trends(db: Session, org, **kwargs) -> dict:
    return {"trends": category_trends(db, org.id)}


@_tool("supplier_matches", "Deterministic supplier matches for a product by GTIN, SKU, title, or text similarity.")
def supplier_matches(db: Session, org, *, product_id: str, **kwargs) -> dict:
    product = db.query(Product).filter_by(id=uuid.UUID(product_id), organization_id=org.id).first()
    if product is None:
        return {"error": "Product not found.", "product_id": product_id}
    rows = []
    supplier_products = db.query(SupplierProduct).filter_by(organization_id=org.id).all()
    for supplier_product in supplier_products:
        match = match_supplier_product(
            product_gtin=product.gtin,
            product_sku=product.sku,
            product_name=product.name,
            supplier_gtin=supplier_product.gtin,
            supplier_sku=supplier_product.sku,
            supplier_name=supplier_product.name,
        )
        if match is not None:
            rows.append(
                {
                    "supplier_id": str(supplier_product.supplier_id),
                    "supplier_product_id": supplier_product.supplier_product_id,
                    "match_type": match[0],
                    "match_confidence": match[1],
                    "price_minor": supplier_product.price_minor,
                    "stock_quantity": supplier_product.stock_quantity,
                    "shipping_estimate_days": supplier_product.shipping_estimate_days,
                }
            )
            continue
        similarity = text_similarity(product.name, supplier_product.name)
        if similarity >= 0.6:
            rows.append(
                {
                    "supplier_id": str(supplier_product.supplier_id),
                    "supplier_product_id": supplier_product.supplier_product_id,
                    "match_type": "text",
                    "match_confidence": round(similarity, 4),
                    "price_minor": supplier_product.price_minor,
                    "stock_quantity": supplier_product.stock_quantity,
                    "shipping_estimate_days": supplier_product.shipping_estimate_days,
                }
            )
    rows.sort(key=lambda row: row["match_confidence"], reverse=True)
    return {"matches": rows}


@_tool("profit_calculate", "Deterministic profit calculation. Stores an audit record with calculated_by agent.")
def profit_calculate(
    db: Session,
    org,
    *,
    product_id: str,
    selling_price_minor: int,
    product_cost_minor: int = 0,
    marketplace_fee_minor: int | None = None,
    payment_fee_minor: int | None = None,
    shipping_minor: int = 0,
    fulfilment_minor: int = 0,
    packaging_minor: int = 0,
    tax_minor: int | None = None,
    advertising_minor: int = 0,
    return_allowance_minor: int = 0,
    store_id: str | None = None,
    supplier_id: str | None = None,
    **kwargs,
) -> dict:
    product = db.query(Product).filter_by(id=uuid.UUID(product_id), organization_id=org.id).first()
    if product is None:
        return {"error": "Product not found.", "product_id": product_id}
    result = calculate_profit(
        ProfitInputs(
            selling_price_minor=selling_price_minor,
            product_cost_minor=product_cost_minor,
            marketplace_fee_minor=marketplace_fee_minor,
            payment_fee_minor=payment_fee_minor,
            shipping_minor=shipping_minor,
            fulfilment_minor=fulfilment_minor,
            packaging_minor=packaging_minor,
            tax_minor=tax_minor,
            advertising_minor=advertising_minor,
            return_allowance_minor=return_allowance_minor,
        )
    )
    record = ProfitCalculation(
        organization_id=org.id,
        product_id=product.id,
        store_id=uuid.UUID(store_id) if store_id else None,
        supplier_id=uuid.UUID(supplier_id) if supplier_id else None,
        selling_price_minor=result.selling_price_minor,
        currency_code=result.currency_code,
        inputs_json={
            "selling_price_minor": selling_price_minor,
            "product_cost_minor": product_cost_minor,
            "marketplace_fee_minor": marketplace_fee_minor,
            "payment_fee_minor": payment_fee_minor,
            "shipping_minor": shipping_minor,
            "fulfilment_minor": fulfilment_minor,
            "packaging_minor": packaging_minor,
            "tax_minor": tax_minor,
            "advertising_minor": advertising_minor,
            "return_allowance_minor": return_allowance_minor,
        },
        assumptions_json={"items": result.assumptions},
        formula_version=result.formula_version,
        gross_profit_minor=result.gross_profit_minor,
        net_contribution_minor=result.net_contribution_minor,
        total_cost_minor=result.total_cost_minor,
        margin_bps=result.margin_bps,
        roi_bps=result.roi_bps,
        break_even_price_minor=result.break_even_price_minor,
        minimum_selling_price_minor=result.minimum_selling_price_minor,
        calculated_by="agent",
    )
    db.add(record)
    db.flush()
    data = result.to_dict()
    data["calculation_id"] = str(record.id)
    return data


@_tool("inventory_evaluate", "Evaluate inventory levels for a product: velocity, days of inventory, alerts, reorder.")
def inventory_evaluate(db: Session, org, *, product_id: str, store_id: str | None = None, **kwargs) -> dict:
    query = db.query(InventoryLevel).filter_by(organization_id=org.id, product_id=uuid.UUID(product_id))
    if store_id:
        query = query.filter_by(store_id=uuid.UUID(store_id))
    levels = query.all()
    return {"levels": [evaluate_level(db, level) for level in levels]}


@_tool("supplier_reliability", "Supplier reliability score from recorded history in the last 90 days.")
def supplier_reliability(db: Session, org, *, supplier_id: str, **kwargs) -> dict:
    return compute_reliability(db, org.id, uuid.UUID(supplier_id))


@_tool("listing_quality", "Deterministic listing quality and completeness score with issues.")
def listing_quality(db: Session, org, *, listing_id: str, **kwargs) -> dict:
    listing = db.query(Listing).filter_by(id=uuid.UUID(listing_id), organization_id=org.id).first()
    if listing is None:
        return {"error": "Listing not found.", "listing_id": listing_id}
    product = db.get(Product, listing.product_id) if listing.product_id else None
    return score_listing(listing, product)


@_tool("listing_draft_text", "Deterministic draft title, description, and keywords from stored product fields.")
def listing_draft_text(db: Session, org, *, product_id: str, provider: str = "shopify", **kwargs) -> dict:
    product = db.query(Product).filter_by(id=uuid.UUID(product_id), organization_id=org.id).first()
    if product is None:
        return {"error": "Product not found.", "product_id": product_id}
    return {
        "title": suggest_title(product, provider),
        "description": suggest_description(product),
        "keywords": suggest_keywords(product),
    }


@_tool("competitor_compare", "Compare stored listings for one product across stores: prices, titles, availability.")
def competitor_compare(db: Session, org, *, product_id: str, **kwargs) -> dict:
    listings = db.query(Listing).filter_by(organization_id=org.id, product_id=uuid.UUID(product_id)).all()
    rows = [
        {
            "listing_id": str(listing.id),
            "store_id": str(listing.store_id),
            "provider_listing_id": listing.provider_listing_id,
            "title": listing.title,
            "price_minor": listing.price_minor,
            "currency_code": listing.currency_code,
            "quantity": listing.quantity,
            "status": listing.status,
        }
        for listing in listings
    ]
    prices = [row["price_minor"] for row in rows if row["price_minor"] is not None]
    return {
        "listings": rows,
        "lowest_price_minor": min(prices) if prices else None,
        "highest_price_minor": max(prices) if prices else None,
        "price_spread_minor": (max(prices) - min(prices)) if len(prices) >= 2 else None,
    }


@_tool("competitor_snapshots", "Latest competitor snapshots for a tracking, newest first.")
def competitor_snapshots(db: Session, org, *, tracking_id: str, limit: int = 2, **kwargs) -> dict:
    from ..models import CompetitorSnapshot

    snapshots = (
        db.query(CompetitorSnapshot)
        .filter_by(organization_id=org.id, tracking_id=uuid.UUID(tracking_id))
        .order_by(CompetitorSnapshot.captured_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "snapshots": [
            {
                "id": str(snapshot.id),
                "title": snapshot.title,
                "price_minor": snapshot.price_minor,
                "currency_code": snapshot.currency_code,
                "quantity": snapshot.quantity,
                "status": snapshot.status,
                "captured_at": snapshot.captured_at.isoformat(),
            }
            for snapshot in snapshots
        ]
    }


@_tool("support_classify", "Classify a customer message with deterministic keyword rules.")
def support_classify(db: Session, org, *, body: str, **kwargs) -> dict:
    return classify_message(body)


@_tool("support_order_context", "Retrieve a stored order and its items for a support conversation.")
def support_order_context(
    db: Session, org, *, order_id: str | None = None, order_number: str | None = None, **kwargs
) -> dict:
    order = None
    if order_id:
        order = db.query(Order).filter_by(id=uuid.UUID(order_id), organization_id=org.id).first()
    elif order_number:
        order = db.query(Order).filter_by(organization_id=org.id, order_number=order_number).first()
    if order is None:
        return {"found": False, "order_number": order_number}
    from ..models import OrderItem

    items = db.query(OrderItem).filter_by(order_id=order.id).all()
    return {
        "found": True,
        "order_id": str(order.id),
        "order_number": order.order_number,
        "status": order.status,
        "total_minor": order.total_minor,
        "currency_code": order.currency_code,
        "tracking_number": order.tracking_number,
        "carrier": order.carrier,
        "items": [{"sku": item.sku, "quantity": item.quantity, "price_minor": item.price_minor} for item in items],
    }


@_tool("support_draft_reply", "Draft a support reply from a template built on stored order context.")
def support_draft_reply(db: Session, org, *, classification: str, order_number: str | None = None, **kwargs) -> dict:
    from .model import StubProvider

    text, tokens = StubProvider().complete(
        task="support_reply", payload={"classification": classification, "order_number": order_number or ""}
    )
    import json

    return {"reply": json.loads(text)["reply"], "tokens_used": tokens, "provider": "stub"}


@_tool("order_exceptions_detect", "Detect order exceptions with deterministic rules over stored orders.")
def order_exceptions_detect(db: Session, org, *, order_id: str | None = None, **kwargs) -> dict:
    if order_id:
        order = db.query(Order).filter_by(id=uuid.UUID(order_id), organization_id=org.id).first()
        if order is None:
            return {"error": "Order not found.", "order_id": order_id}
        return {"exceptions": detect_order_exceptions(db, org.id, order), "order_id": order_id}
    orders = db.query(Order).filter_by(organization_id=org.id).all()
    found = []
    for order in orders:
        for exception in detect_order_exceptions(db, org.id, order):
            found.append({"order_id": str(order.id), **exception})
    return {"exceptions": found, "orders_checked": len(orders)}


TOOLS: dict[str, object] = {
    func.tool_name: func
    for func in (
        research_compute,
        research_trends,
        supplier_matches,
        profit_calculate,
        inventory_evaluate,
        supplier_reliability,
        listing_quality,
        listing_draft_text,
        competitor_compare,
        competitor_snapshots,
        support_classify,
        support_order_context,
        support_draft_reply,
        order_exceptions_detect,
    )
}


class ToolRegistry:
    """Registry of agent tools, with call logging."""

    def __init__(self, db: Session, org, run_id=None, step_id=None):
        self.db = db
        self.org = org
        self.run_id = run_id
        self.step_id = step_id

    def call(self, name: str, **kwargs) -> dict:
        func = TOOLS.get(name)
        if func is None:
            raise ValueError(f"Unknown tool: {name}.")
        started = time.monotonic()
        output = func(self.db, self.org, **kwargs)
        duration_ms = int((time.monotonic() - started) * 1000)
        if self.run_id is not None:
            self.db.add(
                AgentToolCall(
                    agent_run_id=self.run_id,
                    step_id=self.step_id,
                    tool_name=name,
                    input_json={key: str(value) for key, value in kwargs.items()},
                    output_json=output if isinstance(output, dict) else {"result": str(output)},
                    duration_ms=duration_ms,
                    tokens_used=output.get("tokens_used", 0) if isinstance(output, dict) else 0,
                )
            )
            self.db.flush()
        return output
