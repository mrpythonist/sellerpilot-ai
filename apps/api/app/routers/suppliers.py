"""Supplier endpoints (v0.6).

Supplier profiles, CSV catalog, price and availability imports,
supplier products, manual supplier mapping, and supplier comparison.
Supplier data comes from CSV uploads in v0.6. A live supplier API is
built only where a supported official API exists, and none is
configured in this version.
"""

import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from ..audit import write_audit
from ..database import get_db
from ..deps import client_ip, get_organization, require_min_role
from ..integrations.csv_import import import_supplier_csv
from ..integrations.suppliers import match_supplier_product
from ..models import (
    CsvImport,
    Organization,
    OrganizationMembership,
    Product,
    ProductSupplierMapping,
    Supplier,
    SupplierProduct,
)
from ..schemas import (
    CsvImportOut,
    SupplierIn,
    SupplierMappingIn,
    SupplierOut,
    SupplierProductOut,
    SupplierUpdateIn,
)

router = APIRouter(prefix="/api/v1/suppliers", tags=["suppliers"])

SUPPLIER_STATUSES = ("active", "inactive", "unverified")


def _supplier_out(supplier: Supplier) -> SupplierOut:
    return SupplierOut(
        id=supplier.id,
        organization_id=supplier.organization_id,
        name=supplier.name,
        website=supplier.website,
        contact_email=supplier.contact_email,
        status=supplier.status,
        created_at=supplier.created_at,
    )


def _get_supplier(supplier_id: uuid.UUID, org: Organization, db: Session) -> Supplier:
    supplier = db.query(Supplier).filter_by(id=supplier_id, organization_id=org.id, deleted_at=None).first()
    if supplier is None:
        raise HTTPException(status_code=404, detail="Supplier not found.")
    return supplier


@router.get("/compare")
def compare_suppliers(
    product_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    product = db.query(Product).filter_by(id=product_id, organization_id=org.id, deleted_at=None).first()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    mappings = db.query(ProductSupplierMapping).filter_by(product_id=product.id, organization_id=org.id).all()
    rows = []
    for mapping in mappings:
        supplier_product = (
            db.query(SupplierProduct)
            .filter_by(supplier_id=mapping.supplier_id, supplier_product_id=mapping.supplier_product_id)
            .first()
        )
        supplier = db.get(Supplier, mapping.supplier_id)
        rows.append(
            {
                "supplier_id": str(mapping.supplier_id),
                "supplier_name": supplier.name if supplier else "",
                "supplier_product_id": mapping.supplier_product_id,
                "match_type": mapping.match_type,
                "match_confidence": mapping.match_confidence,
                "price_minor": supplier_product.price_minor if supplier_product else None,
                "currency_code": supplier_product.currency_code if supplier_product else "USD",
                "stock_quantity": supplier_product.stock_quantity if supplier_product else None,
            }
        )
    rows.sort(key=lambda row: (row["price_minor"] is None, row["price_minor"] or 0))
    return {"data": rows}


@router.get("")
def list_suppliers(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    suppliers = (
        db.query(Supplier).filter_by(organization_id=org.id, deleted_at=None).order_by(Supplier.created_at).all()
    )
    return {"data": [_supplier_out(supplier) for supplier in suppliers]}


@router.post("", status_code=201)
def create_supplier(
    payload: SupplierIn,
    request: Request,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    if payload.status not in SUPPLIER_STATUSES:
        raise HTTPException(status_code=400, detail="Supplier status is not valid.")
    supplier = Supplier(
        organization_id=org.id,
        name=payload.name,
        website=payload.website,
        contact_email=payload.contact_email,
        status=payload.status,
    )
    db.add(supplier)
    write_audit(
        db,
        action="supplier_created",
        resource_type="supplier",
        resource_id=str(supplier.id),
        result="success",
        organization_id=org.id,
        user_id=membership.user_id,
        ip_address=client_ip(request),
    )
    db.commit()
    return {"data": _supplier_out(supplier)}


@router.get("/{supplier_id}")
def get_supplier(
    supplier_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    return {"data": _supplier_out(_get_supplier(supplier_id, org, db))}


@router.patch("/{supplier_id}")
def update_supplier(
    supplier_id: uuid.UUID,
    payload: SupplierUpdateIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    supplier = _get_supplier(supplier_id, org, db)
    if payload.status is not None and payload.status not in SUPPLIER_STATUSES:
        raise HTTPException(status_code=400, detail="Supplier status is not valid.")
    if payload.name is not None:
        supplier.name = payload.name
    if payload.website is not None:
        supplier.website = payload.website
    if payload.contact_email is not None:
        supplier.contact_email = payload.contact_email
    if payload.status is not None:
        supplier.status = payload.status
    db.commit()
    return {"data": _supplier_out(supplier)}


@router.delete("/{supplier_id}")
def delete_supplier(
    supplier_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    db: Session = Depends(get_db),
):
    from datetime import datetime, timezone

    supplier = _get_supplier(supplier_id, org, db)
    supplier.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"data": {"deleted": True}}


@router.get("/{supplier_id}/reliability")
def get_supplier_reliability(
    supplier_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    from ..intelligence.suppliers_intel import compute_reliability
    from ..models import SupplierReliabilityScore

    supplier = _get_supplier(supplier_id, org, db)
    latest = (
        db.query(SupplierReliabilityScore)
        .filter_by(organization_id=org.id, supplier_id=supplier.id)
        .order_by(SupplierReliabilityScore.calculated_at.desc())
        .first()
    )
    if latest is None:
        computed = compute_reliability(db, org.id, supplier.id)
        latest = SupplierReliabilityScore(
            organization_id=org.id,
            supplier_id=supplier.id,
            score=computed["score"],
            components_json=computed.get("components", {}),
            reason=computed.get("reason"),
            records_count=computed.get("records_count", 0),
        )
        db.add(latest)
        db.commit()
        computed["calculated_at"] = latest.calculated_at.isoformat()
        return {"data": computed}
    return {
        "data": {
            "score": latest.score,
            "reason": latest.reason,
            "components": latest.components_json,
            "records_count": latest.records_count,
            "calculated_at": latest.calculated_at.isoformat(),
        }
    }


@router.post("/{supplier_id}/reliability", status_code=201)
def refresh_supplier_reliability(
    supplier_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    from ..intelligence.suppliers_intel import compute_reliability, discontinued_candidates
    from ..models import SupplierAlert, SupplierReliabilityScore

    supplier = _get_supplier(supplier_id, org, db)
    computed = compute_reliability(db, org.id, supplier.id)
    record = SupplierReliabilityScore(
        organization_id=org.id,
        supplier_id=supplier.id,
        score=computed["score"],
        components_json=computed.get("components", {}),
        reason=computed.get("reason"),
        records_count=computed.get("records_count", 0),
    )
    db.add(record)
    discontinued = 0
    for candidate in discontinued_candidates(db, org.id, supplier.id):
        existing = (
            db.query(SupplierAlert)
            .filter_by(
                organization_id=org.id,
                supplier_id=supplier.id,
                supplier_product_id=candidate.supplier_product_id,
                alert_type="discontinued_candidate",
                status="open",
            )
            .first()
        )
        if existing is None:
            db.add(
                SupplierAlert(
                    organization_id=org.id,
                    supplier_id=supplier.id,
                    supplier_product_id=candidate.supplier_product_id,
                    alert_type="discontinued_candidate",
                    detail=(
                        "Supplier product was not checked in 90 days and its latest "
                        "availability is out of stock. Confirm with the supplier "
                        "before treating it as discontinued."
                    ),
                )
            )
            discontinued += 1
    db.commit()
    computed["calculated_at"] = record.calculated_at.isoformat()
    computed["discontinued_candidates"] = discontinued
    return {"data": computed}


@router.get("/{supplier_id}/alerts")
def list_supplier_alerts(
    supplier_id: uuid.UUID,
    organization_id: uuid.UUID,
    status: str | None = None,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    from ..models import SupplierAlert

    supplier = _get_supplier(supplier_id, org, db)
    query = db.query(SupplierAlert).filter_by(organization_id=org.id, supplier_id=supplier.id)
    if status:
        query = query.filter_by(status=status)
    alerts = query.order_by(SupplierAlert.created_at.desc()).limit(200).all()
    return {
        "data": [
            {
                "id": str(alert.id),
                "supplier_product_id": alert.supplier_product_id,
                "alert_type": alert.alert_type,
                "old_value": alert.old_value,
                "new_value": alert.new_value,
                "detail": alert.detail,
                "status": alert.status,
                "created_at": alert.created_at.isoformat(),
            }
            for alert in alerts
        ]
    }


@router.get("/{supplier_id}/price-history")
def list_supplier_price_history(
    supplier_id: uuid.UUID,
    organization_id: uuid.UUID,
    supplier_product_id: str | None = None,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    from ..models import SupplierPrice

    supplier = _get_supplier(supplier_id, org, db)
    query = db.query(SupplierPrice).filter_by(organization_id=org.id, supplier_id=supplier.id)
    if supplier_product_id:
        query = query.filter_by(supplier_product_id=supplier_product_id)
    rows = query.order_by(SupplierPrice.recorded_at.desc()).limit(200).all()
    return {
        "data": [
            {
                "supplier_product_id": row.supplier_product_id,
                "price_minor": row.price_minor,
                "currency_code": row.currency_code,
                "recorded_at": row.recorded_at.isoformat(),
            }
            for row in rows
        ]
    }


@router.get("/{supplier_id}/availability-history")
def list_supplier_availability_history(
    supplier_id: uuid.UUID,
    organization_id: uuid.UUID,
    supplier_product_id: str | None = None,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    from ..models import SupplierAvailability

    supplier = _get_supplier(supplier_id, org, db)
    query = db.query(SupplierAvailability).filter_by(organization_id=org.id, supplier_id=supplier.id)
    if supplier_product_id:
        query = query.filter_by(supplier_product_id=supplier_product_id)
    rows = query.order_by(SupplierAvailability.recorded_at.desc()).limit(200).all()
    return {
        "data": [
            {
                "supplier_product_id": row.supplier_product_id,
                "in_stock": row.in_stock,
                "quantity": row.quantity,
                "recorded_at": row.recorded_at.isoformat(),
            }
            for row in rows
        ]
    }


@router.get("/{supplier_id}/products")
def list_supplier_products(
    supplier_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    supplier = _get_supplier(supplier_id, org, db)
    products = (
        db.query(SupplierProduct)
        .filter_by(supplier_id=supplier.id, organization_id=org.id)
        .order_by(SupplierProduct.created_at)
        .all()
    )
    return {"data": [SupplierProductOut.model_validate(product).model_dump(mode="json") for product in products]}


@router.get("/{supplier_id}/imports")
def list_supplier_imports(
    supplier_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    _get_supplier(supplier_id, org, db)
    imports = (
        db.query(CsvImport).filter_by(organization_id=org.id).order_by(CsvImport.created_at.desc()).limit(50).all()
    )
    return {"data": [CsvImportOut.model_validate(record).model_dump(mode="json") for record in imports]}


@router.post("/{supplier_id}/import", status_code=201)
async def import_supplier_file(
    supplier_id: uuid.UUID,
    request: Request,
    organization_id: uuid.UUID,
    import_type: str = Form(...),
    file: UploadFile = File(...),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    supplier = _get_supplier(supplier_id, org, db)
    if import_type not in ("supplier_catalog", "supplier_prices", "supplier_availability"):
        raise HTTPException(status_code=400, detail="Import type is not valid.")
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Upload a CSV file.")
    raw = await file.read()
    if len(raw) > 1_000_000:
        raise HTTPException(status_code=413, detail="CSV file is too large. The limit is 1 MB.")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="CSV file must be UTF-8 encoded.") from None
    try:
        record = import_supplier_csv(
            db,
            organization_id=org.id,
            supplier_id=supplier.id,
            user_id=membership.user_id,
            import_type=import_type,
            file_name=file.filename,
            text=text,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    write_audit(
        db,
        action="supplier_csv_imported",
        resource_type="supplier",
        resource_id=str(supplier.id),
        result="success",
        organization_id=org.id,
        user_id=membership.user_id,
        ip_address=client_ip(request),
        details={
            "import_type": import_type,
            "rows_succeeded": record.rows_succeeded,
            "rows_failed": record.rows_failed,
        },
    )
    db.commit()
    return {"data": CsvImportOut.model_validate(record).model_dump(mode="json")}


@router.post("/{supplier_id}/map", status_code=201)
def map_supplier_product(
    supplier_id: uuid.UUID,
    payload: SupplierMappingIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    supplier = _get_supplier(supplier_id, org, db)
    product = db.query(Product).filter_by(id=payload.product_id, organization_id=org.id, deleted_at=None).first()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    supplier_product = (
        db.query(SupplierProduct)
        .filter_by(supplier_id=supplier.id, supplier_product_id=payload.supplier_product_id)
        .first()
    )
    if supplier_product is None:
        raise HTTPException(status_code=404, detail="Supplier product not found.")
    if payload.match_type not in ("gtin", "sku", "title", "image", "text", "manual"):
        raise HTTPException(status_code=400, detail="Match type is not valid.")
    match = match_supplier_product(
        product_gtin=product.gtin,
        product_sku=product.sku,
        product_name=product.name,
        supplier_gtin=supplier_product.gtin,
        supplier_sku=supplier_product.sku,
        supplier_name=supplier_product.name,
    )
    confidence = match[1] if match else 0.5
    if payload.match_type == "manual":
        confidence = 1.0
    existing = (
        db.query(ProductSupplierMapping)
        .filter_by(product_id=product.id, supplier_id=supplier.id, supplier_product_id=payload.supplier_product_id)
        .first()
    )
    if existing is not None:
        existing.match_type = payload.match_type
        existing.match_confidence = confidence
        db.commit()
        return {
            "data": {
                "product_id": str(product.id),
                "supplier_product_id": payload.supplier_product_id,
                "match_type": payload.match_type,
                "match_confidence": confidence,
            }
        }
    mapping = ProductSupplierMapping(
        organization_id=org.id,
        product_id=product.id,
        supplier_id=supplier.id,
        supplier_product_id=payload.supplier_product_id,
        match_type=payload.match_type,
        match_confidence=confidence,
    )
    db.add(mapping)
    db.commit()
    return {
        "data": {
            "product_id": str(product.id),
            "supplier_product_id": payload.supplier_product_id,
            "match_type": payload.match_type,
            "match_confidence": confidence,
        }
    }
