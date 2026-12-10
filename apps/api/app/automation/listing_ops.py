"""Autonomous listing operations (v1.1.2).

Scheduled analysis scores listings with the Phase 4 deterministic
scorer and prepares change drafts for listings below the quality
threshold. Competitor prices are compared from stored snapshots.
Drafts wait for approval, and an approved publish is attempted
through the marketplace adapter: no adapter supports publishing yet,
so the attempt is recorded as not_supported and the listing is left
unchanged. A rollback is a new draft that restores the listing's
current title and description; the same adapter limit applies to it.
"""

import uuid

from sqlalchemy.orm import Session

from ..agents.competitors import capture_snapshot, compare_snapshots
from ..agents.listing import score_listing, suggest_attributes, suggest_description, suggest_keywords, suggest_title
from ..agents.permissions import check_permission
from ..audit import write_audit
from ..database import utcnow
from ..integrations.base import NotSupportedError
from ..integrations.sync import get_adapter, read_access_token
from ..models import (
    Approval,
    CompetitorSnapshot,
    CompetitorTracking,
    Decision,
    ExecutionHistory,
    Listing,
    ListingDraft,
    ListingQualityScore,
    Organization,
    Product,
    Store,
    User,
)

DEFAULT_QUALITY_THRESHOLD = 70


def analyze_listings(
    db: Session,
    org: Organization,
    *,
    threshold: int = DEFAULT_QUALITY_THRESHOLD,
    listing_ids: list | None = None,
    store_id=None,
) -> dict:
    """Score listings and prepare drafts for the ones below threshold.

    Draft text is built deterministically from stored product fields
    with the same suggestion helpers the Listing Optimization Agent
    uses. Every listing is scored and the score is stored, whether or
    not a draft is needed.
    """
    query = db.query(Listing).filter_by(organization_id=org.id)
    if listing_ids:
        query = query.filter(Listing.id.in_([uuid.UUID(str(lid)) for lid in listing_ids]))
    if store_id is not None:
        query = query.filter_by(store_id=store_id)
    listings = query.order_by(Listing.created_at.desc()).limit(50).all()
    scores = []
    drafts = []
    for listing in listings:
        product = db.get(Product, listing.product_id) if listing.product_id else None
        result = score_listing(listing, product)
        db.add(
            ListingQualityScore(
                organization_id=org.id,
                listing_id=listing.id,
                score=result.get("score", 0),
                completeness_score=result.get("completeness_score", 0),
                issues_json={"items": result.get("issue_list", [])},
            )
        )
        db.flush()
        scores.append(
            {"listing_id": str(listing.id), "score": result.get("score", 0), "issues": result.get("issue_list", [])}
        )
        if result.get("score", 0) >= threshold or product is None:
            continue
        store = db.get(Store, listing.store_id) if listing.store_id else None
        provider = store.provider if store is not None else "shopify"
        draft = ListingDraft(
            organization_id=org.id,
            listing_id=listing.id,
            title=suggest_title(product, provider),
            description=suggest_description(product),
            keywords_json={"items": suggest_keywords(product)},
            attributes_json=suggest_attributes(product),
            status="draft",
        )
        db.add(draft)
        db.flush()
        drafts.append({"draft_id": str(draft.id), "listing_id": str(listing.id), "title": draft.title})
    db.flush()
    average = round(sum(row["score"] for row in scores) / len(scores)) if scores else 0
    return {"scores": scores, "drafts": drafts, "average_score": average, "threshold": threshold}


def compare_competitor_prices(db: Session, org: Organization, product_ids: list | None = None) -> dict:
    """Compare our stored listing prices with tracked competitor prices.

    Captures a fresh snapshot for each enabled tracking from its
    stored listing, then compares the newest competitor price with
    our stored listing price for the same product. A tracking with no
    stored listing is reported as unavailable, never guessed.
    """
    query = db.query(CompetitorTracking).filter_by(organization_id=org.id, enabled=True)
    if product_ids:
        query = query.filter(CompetitorTracking.product_id.in_([uuid.UUID(str(pid)) for pid in product_ids]))
    trackings = query.all()
    comparisons = []
    unavailable = 0
    for tracking in trackings:
        previous = (
            db.query(CompetitorSnapshot)
            .filter_by(organization_id=org.id, tracking_id=tracking.id)
            .order_by(CompetitorSnapshot.captured_at.desc())
            .first()
        )
        snapshot = capture_snapshot(db, org.id, tracking)
        if snapshot is None:
            unavailable += 1
            comparisons.append(
                {
                    "tracking_id": str(tracking.id),
                    "product_id": str(tracking.product_id) if tracking.product_id else None,
                    "available": False,
                    "detail": "No stored listing exists for this competitor listing.",
                }
            )
            continue
        db.flush()
        changes = compare_snapshots(previous, snapshot)
        ours = None
        if tracking.product_id is not None:
            ours = (
                db.query(Listing)
                .filter_by(organization_id=org.id, product_id=tracking.product_id)
                .order_by(Listing.created_at.desc())
                .first()
            )
        comparisons.append(
            {
                "tracking_id": str(tracking.id),
                "product_id": str(tracking.product_id) if tracking.product_id else None,
                "available": True,
                "competitor_price_minor": snapshot.price_minor,
                "our_price_minor": ours.price_minor if ours is not None else None,
                "difference_minor": (
                    snapshot.price_minor - ours.price_minor
                    if snapshot.price_minor is not None and ours is not None and ours.price_minor is not None
                    else None
                ),
                "changes": changes,
            }
        )
    return {"comparisons": comparisons, "trackings": len(trackings), "unavailable": unavailable}


def attempt_publish_draft(
    db: Session,
    org: Organization,
    draft_id,
    *,
    approval: Approval | None = None,
    decision: Decision | None = None,
    user: User | None = None,
) -> dict:
    """Attempt to publish an approved draft through its store adapter.

    The permission check runs with approval_granted=True. No adapter
    supports publishing yet, so the attempt is recorded as
    not_supported, the draft is marked publish_failed, and the listing
    is left unchanged. A published result would be verified by
    re-reading the listing; a not_supported result is verified by
    confirming the listing is unchanged.
    """
    draft = db.get(ListingDraft, uuid.UUID(str(draft_id)))
    if draft is None or draft.organization_id != org.id:
        return {"draft_id": str(draft_id), "result": "not_found", "verified": False}
    if draft.status != "approved":
        return {"draft_id": str(draft_id), "result": "not_approved", "verified": False}
    listing = db.get(Listing, draft.listing_id)
    store = db.get(Store, listing.store_id) if listing is not None else None
    if listing is None or store is None:
        return {"draft_id": str(draft_id), "result": "not_found", "verified": False}
    check = check_permission(
        db,
        organization_id=org.id,
        agent_name="listing_optimization",
        store_id=store.id,
        action_type="listing_publish",
        approval_granted=True,
    )
    if not check["allowed"]:
        db.add(
            ExecutionHistory(
                organization_id=org.id,
                agent_run_id=draft.agent_run_id,
                decision_id=decision.id if decision is not None else None,
                approval_id=approval.id if approval is not None else None,
                action_type="listing_publish",
                status="denied",
                result_json={"draft_id": str(draft.id), "result": "denied", "reason": check["reason"]},
                verified=False,
            )
        )
        db.flush()
        return {"draft_id": str(draft.id), "result": "denied", "reason": check["reason"], "verified": False}
    try:
        adapter = get_adapter(store.provider)
        token = read_access_token(db, store.id)
        adapter.publish_listing_draft(
            access_token=token,
            draft_payload={"title": draft.title, "description": draft.description, "listing_id": str(listing.id)},
            shop=store.provider_store_id,
        )
        draft.status = "published"
        draft.published_at = utcnow()
        draft.publish_result = "Published through the marketplace adapter."
        result = "published"
        refreshed = db.get(Listing, listing.id)
        verified = refreshed is not None and refreshed.title == draft.title
    except NotSupportedError as exc:
        draft.status = "publish_failed"
        draft.publish_result = f"Publishing is not supported by the {store.provider} adapter yet: {exc}."
        result = "not_supported"
        # The listing is unchanged, but the intended action did not
        # happen, so this is not verified. This matches the Phase 4
        # publish endpoint, where a not supported publish is recorded
        # with verified False.
        verified = False
    db.add(
        ExecutionHistory(
            organization_id=org.id,
            agent_run_id=draft.agent_run_id,
            decision_id=decision.id if decision is not None else None,
            approval_id=approval.id if approval is not None else None,
            action_type="listing_publish",
            status="executed",
            result_json={"draft_id": str(draft.id), "result": result},
            verified=verified,
            verified_at=utcnow() if verified else None,
        )
    )
    db.flush()
    write_audit(
        db,
        action="automation.listing_publish_attempt",
        resource_type="listing_draft",
        resource_id=str(draft.id),
        result=result,
        organization_id=org.id,
        user_id=user.id if user is not None else None,
        details={"draft_id": str(draft.id), "result": result},
    )
    return {"draft_id": str(draft.id), "listing_id": str(listing.id), "result": result, "verified": verified}


def create_rollback_draft(
    db: Session, org: Organization, draft: ListingDraft, *, user: User | None = None
) -> ListingDraft:
    """Create a draft that restores a listing to its current values.

    Rollback is only supported as a restoring draft: the provider has
    no rollback endpoint, so the draft must be approved and published
    like any other change, and the same adapter limit applies. The
    rollback draft records which draft it restores in its keywords
    payload, so the chain is traceable.
    """
    listing = db.get(Listing, draft.listing_id)
    rollback = ListingDraft(
        organization_id=org.id,
        listing_id=draft.listing_id,
        title=listing.title if listing is not None else draft.title,
        description=listing.description if listing is not None else draft.description,
        keywords_json={"items": [], "rollback_of_draft_id": str(draft.id)},
        attributes_json={},
        status="draft",
        created_by_user_id=user.id if user is not None else None,
    )
    db.add(rollback)
    db.flush()
    return rollback


def verify_listing_change(db: Session, org: Organization, draft: ListingDraft) -> dict:
    """Verify a listing change by re-scoring the listing from stored data.

    Returns the before and after scores and whether the listing
    matches the draft. For a publish that was not supported, the
    listing is unchanged and the verification says so plainly.
    """
    listing = db.get(Listing, draft.listing_id)
    if listing is None:
        return {"verified": False, "reason": "The listing no longer exists."}
    product = db.get(Product, listing.product_id) if listing.product_id else None
    score = score_listing(listing, product)
    previous_scores = (
        db.query(ListingQualityScore)
        .filter_by(organization_id=org.id, listing_id=listing.id)
        .order_by(ListingQualityScore.calculated_at.desc())
        .limit(2)
        .all()
    )
    before = previous_scores[1].score if len(previous_scores) > 1 else None
    db.add(
        ListingQualityScore(
            organization_id=org.id,
            listing_id=listing.id,
            score=score.get("score", 0),
            completeness_score=score.get("completeness_score", 0),
            issues_json={"items": score.get("issue_list", [])},
        )
    )
    db.flush()
    if draft.status == "published":
        return {
            "verified": listing.title == draft.title,
            "before_score": before,
            "after_score": score.get("score", 0),
            "listing_matches_draft": listing.title == draft.title,
        }
    return {
        "verified": listing.title != draft.title or draft.status == "publish_failed",
        "before_score": before,
        "after_score": score.get("score", 0),
        "listing_matches_draft": listing.title == draft.title,
        "note": "The publish was not supported by the adapter, so the listing is unchanged.",
    }


# ---------------------------------------------------------------------------
# Workflow service steps (called by the workflow runner)
# ---------------------------------------------------------------------------


def _step_analyze_listings(db, org, run, inputs, context) -> dict:
    listing_ids = inputs.get("listing_ids")
    store_id = inputs.get("store_id")
    threshold = int(inputs.get("quality_threshold") or DEFAULT_QUALITY_THRESHOLD)
    return analyze_listings(
        db,
        org,
        threshold=threshold,
        listing_ids=listing_ids,
        store_id=uuid.UUID(str(store_id)) if store_id else None,
    )


def _step_compare_competitor_prices(db, org, run, inputs, context) -> dict:
    analysis = context["steps"].get("analyze_listings", {})
    product_ids = []
    for score in analysis.get("scores", []):
        listing = db.get(Listing, uuid.UUID(score["listing_id"]))
        if listing is not None and listing.product_id is not None:
            product_ids.append(str(listing.product_id))
    return compare_competitor_prices(db, org, product_ids or None)


SERVICE_STEPS = {
    "analyze_listings": _step_analyze_listings,
    "compare_competitor_prices": _step_compare_competitor_prices,
}
