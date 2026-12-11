"""Dropshipping intelligence endpoints (v1.4.1).

A dropshipping seller holds no stock: the supplier does. These
endpoints watch the supplier risks from stored data only: stock,
price, shipping time, fulfillment, and reliability. There is no
live supplier API and no adapter contacts a supplier.

Supplier switching is approval-based. A switch request creates a
Decision and an Approval; the Approval Centre decides it here, not
through the agent-run approval endpoints, because a switch has no
agent run. Approving re-checks permissions and only then replaces
the stored mapping.
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..advanced.dropshipping import (
    alternative_suppliers,
    check_supplier_failures,
    execute_supplier_switch,
    match_suppliers,
    monitor_fulfillment,
    monitor_product_suppliers,
    profit_impact,
    request_supplier_switch,
)
from ..database import get_db
from ..deps import get_current_user, get_organization, require_min_role
from ..models import (
    Approval,
    Decision,
    Organization,
    OrganizationMembership,
    Product,
    ProductSupplierMapping,
    SupplierSwitchRequest,
    User,
)
from ..schemas import ApprovalDecisionIn, SupplierSwitchRequestIn

router = APIRouter(prefix="/api/v1/dropshipping", tags=["dropshipping"])


def _switch_out(row: SupplierSwitchRequest) -> dict:
    return {
        "id": str(row.id),
        "product_id": str(row.product_id),
        "from_supplier_id": str(row.from_supplier_id) if row.from_supplier_id else None,
        "to_supplier_id": str(row.to_supplier_id),
        "from_supplier_product_id": row.from_supplier_product_id,
        "to_supplier_product_id": row.to_supplier_product_id,
        "reason": row.reason,
        "decision_id": str(row.decision_id) if row.decision_id else None,
        "approval_id": str(row.approval_id) if row.approval_id else None,
        "status": row.status,
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


def _get_product(org: Organization, product_id: uuid.UUID, db: Session) -> Product:
    product = db.query(Product).filter_by(id=product_id, organization_id=org.id).first()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    return product


@router.get("/products/{product_id}/matches")
def get_product_supplier_matches(
    organization_id: uuid.UUID,
    product_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    _get_product(org, product_id, db)
    return {"data": match_suppliers(db, org, product_id)}


@router.get("/products/{product_id}/monitoring")
def get_product_supplier_monitoring(
    organization_id: uuid.UUID,
    product_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    _get_product(org, product_id, db)
    return {"data": monitor_product_suppliers(db, org, product_id)}


@router.get("/overview")
def get_dropshipping_overview(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    """Monitoring signals for every product with a supplier mapping."""
    mappings = db.query(ProductSupplierMapping).filter_by(organization_id=org.id).all()
    product_ids = sorted({mapping.product_id for mapping in mappings}, key=str)
    rows = []
    for product_id in product_ids:
        result = monitor_product_suppliers(db, org, product_id)
        product = db.query(Product).filter_by(id=product_id).first()
        rows.append(
            {
                "product_id": str(product_id),
                "name": product.name if product else None,
                **result,
            }
        )
    return {"data": rows}


@router.get("/fulfillment")
def get_fulfillment_monitoring(
    organization_id: uuid.UUID,
    days: int = Query(default=30, ge=1, le=365),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    return {"data": monitor_fulfillment(db, org.id, days=days)}


@router.get("/products/{product_id}/alternatives")
def get_alternative_suppliers(
    organization_id: uuid.UUID,
    product_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    _get_product(org, product_id, db)
    return {"data": alternative_suppliers(db, org, product_id)}


@router.get("/products/{product_id}/profit-impact")
def get_profit_impact(
    organization_id: uuid.UUID,
    product_id: uuid.UUID,
    selling_price_minor: int | None = Query(default=None, ge=0),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    _get_product(org, product_id, db)
    return {"data": profit_impact(db, org, product_id, selling_price_minor=selling_price_minor)}


@router.post("/supplier-failure-check")
def run_supplier_failure_check(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
):
    raised = check_supplier_failures(db, org)
    db.commit()
    return {"data": {"raised": raised, "count": len(raised)}}


@router.post("/switch-requests")
def create_switch_request(
    organization_id: uuid.UUID,
    payload: SupplierSwitchRequestIn,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
):
    request, error = request_supplier_switch(
        db,
        org,
        product_id=payload.product_id,
        to_supplier_id=payload.to_supplier_id,
        to_supplier_product_id=payload.to_supplier_product_id,
        reason=payload.reason,
        user=user,
    )
    if request is None:
        raise HTTPException(status_code=400, detail=error)
    db.commit()
    return {"data": _switch_out(request)}


@router.get("/switch-requests")
def list_switch_requests(
    organization_id: uuid.UUID,
    status: str | None = Query(default=None),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    query = db.query(SupplierSwitchRequest).filter_by(organization_id=org.id)
    if status is not None:
        query = query.filter_by(status=status)
    rows = query.order_by(SupplierSwitchRequest.created_at.desc()).all()
    return {"data": [_switch_out(row) for row in rows]}


@router.get("/switch-requests/{request_id}")
def get_switch_request(
    organization_id: uuid.UUID,
    request_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
):
    row = db.query(SupplierSwitchRequest).filter_by(id=request_id, organization_id=org.id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Switch request not found.")
    return {"data": _switch_out(row)}


def _decide_switch(
    request_id: uuid.UUID, approved: bool, payload: ApprovalDecisionIn, org: Organization, user: User, db: Session
) -> dict:
    request = db.query(SupplierSwitchRequest).filter_by(id=request_id, organization_id=org.id).first()
    if request is None:
        raise HTTPException(status_code=404, detail="Switch request not found.")
    if request.status != "pending":
        raise HTTPException(status_code=409, detail=f"Switch request is already {request.status}.")
    approval = db.query(Approval).filter_by(id=request.approval_id, organization_id=org.id).first()
    if approval is None or approval.status != "pending":
        raise HTTPException(status_code=409, detail="The switch approval is not pending.")
    decision = db.query(Decision).filter_by(id=request.decision_id, organization_id=org.id).first()
    approval.status = "approved" if approved else "rejected"
    approval.decided_by_user_id = user.id
    approval.decided_at = datetime.now(timezone.utc)
    approval.decision_reason = payload.reason
    if decision is not None:
        decision.execution_status = "approved" if approved else "rejected"
    if not approved:
        request.status = "rejected"
        db.commit()
        return {"data": _switch_out(request)}
    request.status = "approved"
    result = execute_supplier_switch(db, org, request, user=user)
    if not result["executed"]:
        if decision is not None:
            decision.execution_status = "failed"
            decision.verification_result = result["reason"]
        db.commit()
        return {"data": {**_switch_out(request), "execution": result}}
    if decision is not None:
        decision.execution_status = "executed"
        decision.verification_result = "Stored supplier mapping was replaced after approval."
    db.commit()
    return {"data": {**_switch_out(request), "execution": result}}


@router.post("/switch-requests/{request_id}/approve")
def approve_switch_request(
    organization_id: uuid.UUID,
    request_id: uuid.UUID,
    payload: ApprovalDecisionIn,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
):
    return _decide_switch(request_id, True, payload, org, user, db)


@router.post("/switch-requests/{request_id}/reject")
def reject_switch_request(
    organization_id: uuid.UUID,
    request_id: uuid.UUID,
    payload: ApprovalDecisionIn,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
):
    return _decide_switch(request_id, False, payload, org, user, db)
