"""Listing quality analysis and deterministic draft text (v1.0.3).

Quality scoring is deterministic: a listing earns points for a
title, a description, a price, a quantity, an identifier, a
category, and a brand, and loses points for the issues listed in
the score. Title, description, and keyword suggestions are built
from stored product fields only. A language model may polish the
wording through the model router, but the facts in a draft always
come from stored data.
"""

import re

from ..models import Listing, Product

TITLE_MAX = {"shopify": 140, "ebay": 80, "amazon": 200}


def score_listing(listing: Listing, product: Product | None = None) -> dict:
    """Score a listing from 0 to 100 and list its issues."""
    issues: list[str] = []
    points = 0
    title = (listing.title or "").strip()
    if len(title) >= 10:
        points += 20
    elif title:
        points += 10
        issues.append("Title is shorter than 10 characters.")
    else:
        issues.append("Title is missing.")
    description = (listing.description or "").strip()
    if len(description) >= 100:
        points += 20
    elif description:
        points += 10
        issues.append("Description is shorter than 100 characters.")
    else:
        issues.append("Description is missing.")
    if listing.price_minor is not None and listing.price_minor > 0:
        points += 15
    else:
        issues.append("Price is missing or zero.")
    if listing.quantity is not None and listing.quantity > 0:
        points += 10
    else:
        issues.append("Quantity is missing or zero.")
    if product is not None:
        if product.gtin or product.upc or product.ean:
            points += 15
        else:
            issues.append("No GTIN, UPC, or EAN is stored for this product.")
        if product.category:
            points += 10
        else:
            issues.append("Category is missing.")
        if product.brand:
            points += 10
        else:
            issues.append("Brand is missing.")
    else:
        issues.append("No product is linked to this listing.")
        points += 0
    completeness = points
    if product is not None:
        filled = sum(
            [
                bool(product.gtin or product.upc or product.ean),
                bool(product.category),
                bool(product.description),
                bool(product.brand),
            ]
        )
        completeness = filled * 25
    return {
        "score": points,
        "completeness_score": completeness,
        "issues": {"items": issues},
        "issue_list": issues,
    }


def suggest_title(product: Product, provider: str = "shopify") -> str:
    """Build an optimized title from stored product fields."""
    parts = [part for part in (product.brand, product.name) if part]
    title = " ".join(parts)
    limit = TITLE_MAX.get(provider, 140)
    return title[:limit].strip()


def suggest_description(product: Product) -> str:
    lines = [product.name]
    if product.brand:
        lines.append(f"Brand: {product.brand}.")
    if product.category:
        lines.append(f"Category: {product.category}.")
    if product.description:
        lines.append(product.description)
    if product.gtin:
        lines.append(f"GTIN: {product.gtin}.")
    return "\n".join(lines)


def suggest_keywords(product: Product) -> list[str]:
    text = " ".join(part for part in (product.name, product.brand, product.category) if part)
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    seen: list[str] = []
    for token in tokens:
        if len(token) > 2 and token not in seen:
            seen.append(token)
    return seen[:10]


def suggest_attributes(product: Product) -> dict:
    attributes = {}
    if product.brand:
        attributes["brand"] = product.brand
    if product.category:
        attributes["category"] = product.category
    if product.gtin:
        attributes["gtin"] = product.gtin
    if product.sku:
        attributes["sku"] = product.sku
    return attributes
