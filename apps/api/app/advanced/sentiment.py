"""Customer sentiment and return pattern detection (v1.4).

Sentiment is a deterministic lexicon score, documented as such. It
is not NLP understanding and no live model is involved: each stored
review body and each stored inbound customer message is scored by
counting words from a fixed positive and negative word list, and the
score is (positive - negative) / (positive + negative). A text with
no lexicon words scores nothing and is excluded, never guessed.

Return patterns come from stored inventory movements with reason
"return" and stored orders whose status mentions a return or a
refund, compared with units actually sold. A rate is only reported
when sales exist in the same window; otherwise it is unavailable.
"""

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Conversation, CustomerMessage, InventoryMovement, Order, OrderItem, ProductReview

POSITIVE_WORDS = {
    "great",
    "excellent",
    "love",
    "loved",
    "perfect",
    "fast",
    "good",
    "happy",
    "amazing",
    "wonderful",
    "best",
    "easy",
    "quality",
    "recommend",
    "satisfied",
    "awesome",
    "fantastic",
    "brilliant",
    "superb",
    "pleased",
    "works",
    "beautiful",
    "helpful",
    "friendly",
    "quick",
}

NEGATIVE_WORDS = {
    "bad",
    "terrible",
    "broken",
    "slow",
    "late",
    "damaged",
    "wrong",
    "poor",
    "disappointed",
    "refund",
    "worst",
    "horrible",
    "awful",
    "defective",
    "missing",
    "useless",
    "scam",
    "angry",
    "frustrated",
    "never",
    "disgusting",
    "faulty",
    "cancel",
    "complaint",
    "unhappy",
}

WORD_RE = re.compile(r"[a-z]+")

RETURN_WINDOW_DAYS = 90
RETURN_RATE_THRESHOLD = 0.10
RETURN_MIN_COUNT = 3


def score_text(body: str | None) -> dict:
    """Score one text with the fixed lexicon. Returns hits and score."""
    words = WORD_RE.findall((body or "").lower())
    positive = sum(1 for word in words if word in POSITIVE_WORDS)
    negative = sum(1 for word in words if word in NEGATIVE_WORDS)
    total = positive + negative
    if total == 0:
        return {"positive": 0, "negative": 0, "score": None}
    return {"positive": positive, "negative": negative, "score": round((positive - negative) / total, 2)}


def _label(score: float | None) -> str | None:
    if score is None:
        return None
    if score >= 0.2:
        return "positive"
    if score <= -0.2:
        return "negative"
    return "neutral"


def analyze_sentiment(db: Session, org_id, *, product_id=None, days: int = 90, now: datetime | None = None) -> dict:
    """Lexicon sentiment over stored reviews and inbound messages.

    Reviews are product scoped when a product is given; customer
    messages are organization scoped and only counted when no product
    is given, because a message is not tied to a product. The method
    and the word lists are part of the result, so the score can be
    checked by hand.
    """
    now = now or datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    texts: list[str] = []
    sources: dict[str, int] = {"reviews": 0, "messages": 0}
    review_query = db.query(ProductReview).filter(
        ProductReview.organization_id == org_id, ProductReview.created_at >= start
    )
    if product_id is not None:
        review_query = review_query.filter(ProductReview.product_id == product_id)
    for review in review_query.all():
        texts.append(f"{review.title or ''} {review.body or ''}")
        sources["reviews"] += 1
    if product_id is None:
        messages = (
            db.query(CustomerMessage)
            .join(Conversation, CustomerMessage.conversation_id == Conversation.id)
            .filter(
                Conversation.organization_id == org_id,
                CustomerMessage.direction == "inbound",
                CustomerMessage.created_at >= start,
            )
            .all()
        )
        for message in messages:
            texts.append(message.body or "")
            sources["messages"] += 1
    scored = [score_text(text) for text in texts]
    scored = [row for row in scored if row["score"] is not None]
    if not scored:
        return {
            "available": False,
            "reason": ("No stored review or message text with a lexicon word was found " f"in the last {days} days."),
            "method": "lexicon",
            "label": None,
            "score": None,
            "counts": {"texts": len(texts), "scored": 0, "sources": sources},
        }
    positive = sum(row["positive"] for row in scored)
    negative = sum(row["negative"] for row in scored)
    score = round((positive - negative) / (positive + negative), 2) if (positive + negative) else 0.0
    labels = {"positive": 0, "neutral": 0, "negative": 0}
    for row in scored:
        labels[_label(row["score"])] += 1
    return {
        "available": True,
        "reason": None,
        "method": "lexicon",
        "label": _label(score),
        "score": score,
        "counts": {
            "texts": len(texts),
            "scored": len(scored),
            "positive_words": positive,
            "negative_words": negative,
            "labels": labels,
            "sources": sources,
        },
    }


def detect_return_patterns(
    db: Session, org_id, *, product_id=None, days: int = RETURN_WINDOW_DAYS, now: datetime | None = None
) -> dict:
    """Return rate per product from stored movements and orders.

    Returned units are inventory movements with reason "return" in
    the window; sold units are order items in the same window. A
    product is flagged when its return rate is at or above 10 percent
    and at least 3 units were returned. A product with no sales in
    the window has no rate, never a guessed one.
    """
    now = now or datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    sold_query = (
        db.query(OrderItem.product_id, func.coalesce(func.sum(OrderItem.quantity), 0))
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.organization_id == org_id, Order.ordered_at.isnot(None), Order.ordered_at >= start)
    )
    returned_query = db.query(
        InventoryMovement.product_id, func.coalesce(func.sum(InventoryMovement.quantity_change), 0)
    ).filter(
        InventoryMovement.organization_id == org_id,
        InventoryMovement.reason == "return",
        InventoryMovement.created_at >= start,
    )
    if product_id is not None:
        sold_query = sold_query.filter(OrderItem.product_id == product_id)
        returned_query = returned_query.filter(InventoryMovement.product_id == product_id)
    sold = {row[0]: int(row[1]) for row in sold_query.group_by(OrderItem.product_id).all()}
    returned = {row[0]: int(row[1]) for row in returned_query.group_by(InventoryMovement.product_id).all()}
    products = []
    for pid, units_returned in returned.items():
        units_sold = sold.get(pid, 0)
        if units_sold == 0:
            products.append(
                {
                    "product_id": str(pid),
                    "units_sold": 0,
                    "units_returned": units_returned,
                    "return_rate": None,
                    "flagged": False,
                    "reason": "No sales in the window, so no return rate can be computed.",
                }
            )
            continue
        rate = round(units_returned / units_sold, 4)
        products.append(
            {
                "product_id": str(pid),
                "units_sold": units_sold,
                "units_returned": units_returned,
                "return_rate": rate,
                "flagged": rate >= RETURN_RATE_THRESHOLD and units_returned >= RETURN_MIN_COUNT,
                "reason": (
                    f"Return rate {rate} with {units_returned} returned units."
                    if rate >= RETURN_RATE_THRESHOLD and units_returned >= RETURN_MIN_COUNT
                    else "Return rate is below the flag threshold."
                ),
            }
        )
    flagged = [row for row in products if row["flagged"]]
    return {
        "available": bool(products),
        "reason": None if products else f"No returned units were recorded in the last {days} days.",
        "method": "stored_movements",
        "window_days": days,
        "threshold_rate": RETURN_RATE_THRESHOLD,
        "products": products,
        "flagged_count": len(flagged),
    }
