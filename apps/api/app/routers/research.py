"""Product research endpoints (v0.7).

Research is computed from stored data only: synced orders and
listings, imported reviews, supplier records, profit calculations,
and inventory levels. A research run stores one result per product
with its dimension scores, evidence, and missing data, plus a
ranking row. Nothing here calls a marketplace or invents data.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db, utcnow
from ..deps import get_organization, require_min_role
from ..intelligence.research import category_trends, compute_research
from ..models import Organization, OrganizationMembership, Product, ProductRanking, ProductResearchResult, ResearchRun
from ..schemas import ResearchRunIn

router = APIRouter(prefix="/api/v1/research", tags=["research"])


def _result_out(result: ProductResearchResult) -> dict:
    return {
        "id": str(result.id),
        "product_id": str(result.product_id),
        "research_run_id": str(result.research_run_id) if result.research_run_id else None,
        "demand_score": result.demand_score,
        "sales_velocity": result.sales_velocity,
        "trend_momentum": result.trend_momentum,
        "competition_score": result.competition_score,
        "supplier_match_score": result.supplier_match_score,
        "profitability_score": result.profitability_score,
        "risk_score": result.risk_score,
        "confidence_score": result.confidence_score,
        "total_score": result.total_score,
        "dimension_scores": result.dimension_scores_json,
        "evidence": result.evidence_json,
        "missing_data": result.missing_data_json.get("items", [])
        if isinstance(result.missing_data_json, dict)
        else result.missing_data_json,
        "data_sources": result.data_sources_json,
        "created_at": result.created_at.isoformat(),
    }


@router.post("/runs", status_code=201)
def start_research_run(
    payload: ResearchRunIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    run = ResearchRun(
        organization_id=org.id,
        trigger="manual",
        scope_json={
            "category": payload.category,
            "provider": payload.provider,
            "store_id": str(payload.store_id) if payload.store_id else None,
            "product_ids": [str(product_id) for product_id in payload.product_ids],
        },
        status="running",
        started_at=utcnow(),
    )
    db.add(run)
    db.flush()
    query = db.query(Product).filter_by(organization_id=org.id, deleted_at=None)
    if payload.product_ids:
        query = query.filter(Product.id.in_(payload.product_ids))
    if payload.category:
        query = query.filter_by(category=payload.category)
    products = query.all()
    results = []
    for product in products:
        computed = compute_research(db, org.id, product)
        result = ProductResearchResult(
            organization_id=org.id,
            product_id=product.id,
            research_run_id=run.id,
            demand_score=computed["dimension_scores"].get("demand"),
            sales_velocity=computed["dimension_scores"].get("sales_velocity"),
            trend_momentum=computed["dimension_scores"].get("trend_momentum"),
            competition_score=computed["dimension_scores"].get("competition"),
            supplier_match_score=computed["dimension_scores"].get("exact_supplier_match"),
            profitability_score=computed["dimension_scores"].get("profitability"),
            risk_score=computed["dimension_scores"].get("returns_risk"),
            confidence_score=computed["confidence_score"],
            total_score=computed["total_score"],
            data_sources_json={
                "orders": "synced orders",
                "listings": "synced listings",
                "reviews": "imported reviews",
                "suppliers": "stored supplier records",
                "profit": "latest profit calculation",
            },
            missing_data_json={"items": computed["missing_data"]},
            dimension_scores_json=computed["dimension_scores"],
            evidence_json=computed["evidence"],
        )
        db.add(result)
        db.flush()
        results.append(result)
    ranked = sorted(results, key=lambda row: (row.total_score is None, -(row.total_score or 0)))
    for position, result in enumerate(ranked, start=1):
        db.add(
            ProductRanking(
                organization_id=org.id,
                product_id=result.product_id,
                research_run_id=run.id,
                research_result_id=result.id,
                rank=position,
                total_score=result.total_score,
                dimension_scores_json=result.dimension_scores_json,
                confidence_score=result.confidence_score,
            )
        )
    run.status = "completed"
    run.results_count = len(results)
    run.finished_at = utcnow()
    db.commit()
    return {
        "data": {
            "id": str(run.id),
            "status": run.status,
            "results_count": run.results_count,
            "scope": run.scope_json,
            "created_at": run.created_at.isoformat(),
        }
    }


@router.get("/runs/{run_id}")
def get_research_run(
    run_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    run = db.query(ResearchRun).filter_by(id=run_id, organization_id=org.id).first()
    if run is None:
        raise HTTPException(status_code=404, detail="Research run not found.")
    rankings = (
        db.query(ProductRanking)
        .filter_by(organization_id=org.id, research_run_id=run.id)
        .order_by(ProductRanking.rank)
        .all()
    )
    return {
        "data": {
            "id": str(run.id),
            "status": run.status,
            "results_count": run.results_count,
            "scope": run.scope_json,
            "rankings": [
                {
                    "rank": ranking.rank,
                    "product_id": str(ranking.product_id),
                    "total_score": ranking.total_score,
                    "confidence_score": ranking.confidence_score,
                    "dimension_scores": ranking.dimension_scores_json,
                }
                for ranking in rankings
            ],
        }
    }


@router.get("/results")
def list_research_results(
    organization_id: uuid.UUID,
    run_id: uuid.UUID | None = Query(default=None),
    product_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    query = db.query(ProductResearchResult).filter_by(organization_id=org.id)
    if run_id:
        query = query.filter_by(research_run_id=run_id)
    if product_id:
        query = query.filter_by(product_id=product_id)
    total = query.count()
    results = (
        query.order_by(ProductResearchResult.total_score.desc().nulls_last(), ProductResearchResult.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {"data": [_result_out(result) for result in results], "total": total}


@router.get("/results/{result_id}")
def get_research_result(
    result_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    result = db.query(ProductResearchResult).filter_by(id=result_id, organization_id=org.id).first()
    if result is None:
        raise HTTPException(status_code=404, detail="Research result not found.")
    product = db.get(Product, result.product_id)
    data = _result_out(result)
    data["product_name"] = product.name if product else None
    return {"data": data}


@router.get("/rankings")
def list_rankings(
    organization_id: uuid.UUID,
    run_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    query = db.query(ProductRanking).filter_by(organization_id=org.id)
    if run_id:
        query = query.filter_by(research_run_id=run_id)
    else:
        latest_run = (
            db.query(ResearchRun)
            .filter_by(organization_id=org.id, status="completed")
            .order_by(ResearchRun.created_at.desc())
            .first()
        )
        if latest_run is None:
            return {"data": [], "total": 0, "note": "No research run has completed yet."}
        query = query.filter_by(research_run_id=latest_run.id)
    total = query.count()
    rankings = query.order_by(ProductRanking.rank).offset(offset).limit(limit).all()
    rows = []
    for ranking in rankings:
        product = db.get(Product, ranking.product_id)
        rows.append(
            {
                "rank": ranking.rank,
                "product_id": str(ranking.product_id),
                "product_name": product.name if product else None,
                "product_sku": product.sku if product else None,
                "total_score": ranking.total_score,
                "confidence_score": ranking.confidence_score,
                "dimension_scores": ranking.dimension_scores_json,
                "research_run_id": str(ranking.research_run_id) if ranking.research_run_id else None,
            }
        )
    return {"data": rows, "total": total}


@router.get("/trends")
def get_trends(
    organization_id: uuid.UUID,
    provider: str | None = Query(default=None, max_length=30),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    trends = category_trends(db, org.id, provider=provider)
    return {
        "data": trends,
        "note": (
            "Category aggregates from this organization's own stored listings and orders. "
            "This is not a live marketplace trend feed, and no exact seven day sold data is claimed."
        ),
    }
