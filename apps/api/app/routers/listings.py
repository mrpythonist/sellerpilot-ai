"""Listings, quality scores, and drafts (v1.0.3).

Drafts are prepared by the Listing Optimization Agent or by a
seller. Approving a draft is a human decision; publishing is a
controlled action that runs through the marketplace adapter after
approval. No adapter supports publishing yet, so an approved
publish is recorded as not supported, with the draft marked
publish_failed, rather than pretending it was published.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..agents.listing import score_listing
from ..agents.permissions import check_permission
from ..database import get_db, utcnow
from ..deps import get_current_user, get_organization, require_min_role
from ..integrations.base import NotSupportedError
from ..integrations.sync import get_adapter, read_access_token
from ..models import (
    ExecutionHistory,
    Listing,
    ListingDraft,
    ListingQualityScore,
    Organization,
    OrganizationMembership,
    Product,
    Store,
    User,
)
from ..schemas import ListingDraftCreateIn

router = APIRouter(prefix="/api/v1", tags=["listings"])


def _listing_out(listing: Listing, quality: ListingQualityScore | None) -> dict:
    return {
        "id": str(listing.id),
        "store_id": str(listing.store_id),
        "product_id": str(listing.product_id) if listing.product_id else None,
        "provider_listing_id": listing.provider_listing_id,
        "title": listing.title,
        "description": listing.description,
        "price_minor": listing.price_minor,
        "currency_code": listing.currency_code,
        "quantity": listing.quantity,
        "status": listing.status,
        "last_synced_at": listing.last_synced_at.isoformat() if listing.last_synced_at else None,
        "created_at": listing.created_at.isoformat(),
        "quality_score": quality.score if quality else None,
        "completeness_score": quality.completeness_score if quality else None,
        "quality_issues": quality.issues_json.get("items", [])
        if quality and isinstance(quality.issues_json, dict)
        else [],
    }


def _draft_out(draft: ListingDraft, db: Session | None = None) -> dict:
    original = None
    if db is not None:
        original = db.get(Listing, draft.listing_id)
    return {
        "id": str(draft.id),
        "listing_id": str(draft.listing_id),
        "created_by_user_id": str(draft.created_by_user_id) if draft.created_by_user_id else None,
        "agent_run_id": str(draft.agent_run_id) if draft.agent_run_id else None,
        "title": draft.title,
        "description": draft.description,
        "keywords": draft.keywords_json.get("items", []) if isinstance(draft.keywords_json, dict) else [],
        "attributes": draft.attributes_json,
        "status": draft.status,
        "approved_by_user_id": str(draft.approved_by_user_id) if draft.approved_by_user_id else None,
        "approved_at": draft.approved_at.isoformat() if draft.approved_at else None,
        "published_at": draft.published_at.isoformat() if draft.published_at else None,
        "publish_result": draft.publish_result,
        "created_at": draft.created_at.isoformat(),
        "updated_at": draft.updated_at.isoformat(),
        # Before-and-after comparison: the stored listing is the before,
        # the draft is the after. Both come from stored data only.
        "original_title": original.title if original else None,
        "original_description": original.description if original else None,
        "original_price_minor": original.price_minor if original else None,
    }


def _get_listing_scoped(listing_id: uuid.UUID, org: Organization, db: Session) -> Listing:
    listing = db.query(Listing).filter_by(id=listing_id, organization_id=org.id).first()
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found.")
    return listing


def _get_draft_scoped(draft_id: uuid.UUID, org: Organization, db: Session) -> ListingDraft:
    draft = db.query(ListingDraft).filter_by(id=draft_id, organization_id=org.id).first()
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found.")
    return draft


def _latest_quality(db: Session, listing_id: uuid.UUID) -> ListingQualityScore | None:
    return (
        db.query(ListingQualityScore)
        .filter_by(listing_id=listing_id)
        .order_by(ListingQualityScore.calculated_at.desc())
        .first()
    )


@router.get("/listings")
def list_listings(
    organization_id: uuid.UUID,
    store_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    query = db.query(Listing).filter_by(organization_id=org.id)
    if store_id:
        query = query.filter_by(store_id=store_id)
    listings = query.order_by(Listing.created_at.desc()).limit(limit).all()
    return {"data": [_listing_out(listing, _latest_quality(db, listing.id)) for listing in listings]}


@router.get("/listings/drafts/{draft_id}")
def get_draft(
    draft_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    draft = _get_draft_scoped(draft_id, org, db)
    return {"data": _draft_out(draft, db)}


@router.post("/listings/drafts/{draft_id}/approve")
def approve_draft(
    draft_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    draft = _get_draft_scoped(draft_id, org, db)
    if draft.status != "draft":
        raise HTTPException(status_code=409, detail=f"Draft is already {draft.status}.")
    draft.status = "approved"
    draft.approved_by_user_id = user.id
    draft.approved_at = utcnow()
    db.commit()
    db.refresh(draft)
    return {"data": _draft_out(draft, db)}


@router.post("/listings/drafts/{draft_id}/reject")
def reject_draft(
    draft_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    draft = _get_draft_scoped(draft_id, org, db)
    if draft.status != "draft":
        raise HTTPException(status_code=409, detail=f"Draft is already {draft.status}.")
    draft.status = "rejected"
    draft.approved_by_user_id = user.id
    draft.approved_at = utcnow()
    db.commit()
    db.refresh(draft)
    return {"data": _draft_out(draft, db)}


@router.post("/listings/drafts/{draft_id}/publish")
def publish_draft(
    draft_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    draft = _get_draft_scoped(draft_id, org, db)
    if draft.status != "approved":
        raise HTTPException(status_code=409, detail="Only an approved draft can be published.")
    listing = db.get(Listing, draft.listing_id)
    store = db.get(Store, listing.store_id) if listing else None
    if store is None:
        raise HTTPException(status_code=404, detail="Store not found.")
    check = check_permission(
        db,
        organization_id=org.id,
        agent_name="listing_optimization",
        store_id=store.id,
        action_type="listing_publish",
        approval_granted=True,
    )
    if not check["allowed"]:
        raise HTTPException(status_code=403, detail=check["reason"])
    try:
        adapter = get_adapter(store.provider)
        access_token = read_access_token(db, store.id)
        adapter.publish_listing_draft(
            access_token=access_token or "",
            draft_payload={"title": draft.title, "description": draft.description, "listing_id": str(listing.id)},
            shop=store.provider_store_id,
        )
        draft.status = "published"
        draft.published_at = utcnow()
        draft.publish_result = "Published through the marketplace adapter."
        result = "published"
        verified = True
    except NotSupportedError as exc:
        draft.status = "publish_failed"
        draft.publish_result = f"Publishing is not supported by the {store.provider} adapter yet: {exc}."
        result = "not_supported"
        verified = False
    db.add(
        ExecutionHistory(
            organization_id=org.id,
            agent_run_id=draft.agent_run_id,
            action_type="listing_publish",
            status="executed",
            result_json={"draft_id": str(draft.id), "result": result},
            verified=verified,
            verified_at=utcnow() if verified else None,
        )
    )
    db.commit()
    db.refresh(draft)
    return {"data": {**_draft_out(draft, db), "publish_result_detail": result}}


@router.get("/listings/{listing_id}")
def get_listing(
    listing_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    listing = _get_listing_scoped(listing_id, org, db)
    return {"data": _listing_out(listing, _latest_quality(db, listing.id))}


@router.get("/listings/{listing_id}/quality")
def get_listing_quality(
    listing_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    listing = _get_listing_scoped(listing_id, org, db)
    product = db.get(Product, listing.product_id) if listing.product_id else None
    result = score_listing(listing, product)
    row = ListingQualityScore(
        organization_id=org.id,
        listing_id=listing.id,
        score=result["score"],
        completeness_score=result["completeness_score"],
        issues_json={"items": result["issue_list"]},
    )
    db.add(row)
    db.commit()
    return {
        "data": {
            "listing_id": str(listing.id),
            "score": result["score"],
            "completeness_score": result["completeness_score"],
            "issues": result["issue_list"],
        }
    }


@router.post("/listings/{listing_id}/drafts", status_code=201)
def create_draft(
    listing_id: uuid.UUID,
    payload: ListingDraftCreateIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    listing = _get_listing_scoped(listing_id, org, db)
    draft = ListingDraft(
        organization_id=org.id,
        listing_id=listing.id,
        created_by_user_id=user.id,
        title=payload.title,
        description=payload.description,
        keywords_json={"items": payload.keywords},
        attributes_json=payload.attributes,
        status="draft",
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return {"data": _draft_out(draft, db)}


@router.get("/listings/{listing_id}/drafts")
def list_listing_drafts(
    listing_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    listing = _get_listing_scoped(listing_id, org, db)
    drafts = (
        db.query(ListingDraft)
        .filter_by(organization_id=org.id, listing_id=listing.id)
        .order_by(ListingDraft.created_at.desc())
        .all()
    )
    return {"data": [_draft_out(draft, db) for draft in drafts]}


@router.get("/drafts")
def list_drafts(
    organization_id: uuid.UUID,
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    query = db.query(ListingDraft).filter_by(organization_id=org.id)
    if status:
        query = query.filter_by(status=status)
    drafts = query.order_by(ListingDraft.created_at.desc()).limit(limit).all()
    return {"data": [_draft_out(draft, db) for draft in drafts]}
