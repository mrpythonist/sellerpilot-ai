"""Product endpoints (v0.5 read path, v0.7 full features).

Products are the unified catalog across marketplaces and suppliers.
Every endpoint is scoped to the organization. Product data comes
from store syncs and CSV imports; nothing here invents a product.
"""

import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from sqlalchemy.orm import Session

from ..audit import write_audit
from ..billing.service import PlanLimitExceeded, enforce_limit, record_usage
from ..database import get_db
from ..deps import client_ip, get_organization, require_min_role
from ..integrations.csv_import import import_product_csv
from ..intelligence.history import record_change
from ..intelligence.identification import gtin_check_digit_ok, normalize_sku
from ..intelligence.similarity import (
    TEXT_DUPLICATE_THRESHOLD,
    average_hash,
    content_hash,
    image_similarity,
    text_similarity,
)
from ..models import (
    InventoryLevel,
    InventoryMovement,
    Listing,
    Order,
    Organization,
    OrganizationMembership,
    Product,
    ProductHistory,
    ProductImage,
    ProductMarketplaceMapping,
    ProductReview,
    ProductSupplierMapping,
    ProductVariant,
    ProductWatchlist,
    SupplierProduct,
)
from ..schemas import (
    ListingOut,
    OrderOut,
    ProductImageIn,
    ProductIn,
    ProductMergeIn,
    ProductOut,
    ProductUpdateIn,
    ProductVariantIn,
)

router = APIRouter(prefix="/api/v1", tags=["products"])

PRODUCT_STATUSES = ("active", "inactive", "archived")


def _product_out(product: Product) -> dict:
    return ProductOut.model_validate(product).model_dump(mode="json")


def _get_product(product_id: uuid.UUID, org: Organization, db: Session) -> Product:
    product = db.query(Product).filter_by(id=product_id, organization_id=org.id, deleted_at=None).first()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    return product


def _check_gtin(payload) -> None:
    for field_name in ("gtin", "upc", "ean"):
        value = getattr(payload, field_name, None)
        if value and not gtin_check_digit_ok(value):
            raise HTTPException(status_code=400, detail=f"{field_name} has an invalid check digit.")


def _check_sku_unique(db: Session, org: Organization, sku: str | None, exclude_product_id=None) -> None:
    if not sku:
        return
    query = db.query(Product).filter_by(organization_id=org.id, sku=sku, deleted_at=None)
    if exclude_product_id is not None:
        query = query.filter(Product.id != exclude_product_id)
    if query.first() is not None:
        raise HTTPException(status_code=409, detail="Another product already uses this SKU.")
    variant = db.query(ProductVariant).filter_by(organization_id=org.id, sku=sku).first()
    if variant is not None and (exclude_product_id is None or variant.product_id != exclude_product_id):
        raise HTTPException(status_code=409, detail="A product variant already uses this SKU.")


def find_duplicates(db: Session, org: Organization, product: Product) -> list[dict]:
    """Duplicate candidates for a product, with reason and score."""
    candidates: dict[str, dict] = {}
    others = (
        db.query(Product)
        .filter(Product.organization_id == org.id, Product.id != product.id, Product.deleted_at.is_(None))
        .all()
    )
    for other in others:
        reason = None
        score = 0.0
        if product.gtin and other.gtin and product.gtin.strip() == other.gtin.strip():
            reason = "same_gtin"
            score = 1.0
        elif product.sku and other.sku and normalize_sku(product.sku) == normalize_sku(other.sku):
            reason = "same_sku"
            score = 0.95
        else:
            similarity = text_similarity(product.name, other.name)
            same_group = (product.brand and product.brand == other.brand) or (
                product.category and product.category == other.category
            )
            if similarity >= TEXT_DUPLICATE_THRESHOLD and same_group:
                reason = "similar_title"
                score = round(similarity, 4)
        if reason is not None:
            candidates[str(other.id)] = {
                "product_id": str(other.id),
                "name": other.name,
                "sku": other.sku,
                "gtin": other.gtin,
                "reason": reason,
                "score": score,
            }
    return sorted(candidates.values(), key=lambda row: row["score"], reverse=True)


@router.get("/products")
def list_products(
    organization_id: uuid.UUID,
    store_id: uuid.UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=200),
    brand: str | None = Query(default=None, max_length=200),
    status: str | None = Query(default=None, max_length=30),
    gtin: str | None = Query(default=None, max_length=50),
    supplier_id: uuid.UUID | None = Query(default=None),
    watchlisted: bool | None = Query(default=None),
    sort: str = Query(default="created_at", max_length=30),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    query = db.query(Product).filter_by(organization_id=org.id, deleted_at=None)
    if search:
        like = f"%{search}%"
        query = query.filter(
            (Product.name.ilike(like))
            | (Product.description.ilike(like))
            | (Product.sku.ilike(like))
            | (Product.brand.ilike(like))
        )
    if category:
        query = query.filter_by(category=category)
    if brand:
        query = query.filter_by(brand=brand)
    if status:
        if status not in PRODUCT_STATUSES:
            raise HTTPException(status_code=400, detail="Product status is not valid.")
        query = query.filter_by(status=status)
    if gtin:
        query = query.filter((Product.gtin == gtin) | (Product.upc == gtin) | (Product.ean == gtin))
    if store_id:
        query = query.join(ProductMarketplaceMapping, ProductMarketplaceMapping.product_id == Product.id).filter(
            ProductMarketplaceMapping.store_id == store_id
        )
    if supplier_id:
        query = query.join(ProductSupplierMapping, ProductSupplierMapping.product_id == Product.id).filter(
            ProductSupplierMapping.supplier_id == supplier_id
        )
    if watchlisted:
        query = query.join(ProductWatchlist, ProductWatchlist.product_id == Product.id).filter(
            ProductWatchlist.organization_id == org.id
        )
    total = query.count()
    if sort == "name":
        query = query.order_by(Product.name)
    elif sort == "updated_at":
        query = query.order_by(Product.updated_at.desc())
    else:
        query = query.order_by(Product.created_at)
    products = query.offset(offset).limit(limit).all()
    return {"data": [_product_out(product) for product in products], "total": total, "limit": limit, "offset": offset}


@router.post("/products", status_code=201)
def create_product(
    payload: ProductIn,
    request: Request,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    if payload.status not in PRODUCT_STATUSES:
        raise HTTPException(status_code=400, detail="Product status is not valid.")
    _check_gtin(payload)
    sku = normalize_sku(payload.sku)
    _check_sku_unique(db, org, sku)
    try:
        enforce_limit(db, org, "products_monitored")
    except PlanLimitExceeded as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    product = Product(
        organization_id=org.id,
        sku=sku,
        name=payload.name,
        description=payload.description,
        brand=payload.brand,
        gtin=payload.gtin.strip() if payload.gtin else None,
        upc=payload.upc.strip() if payload.upc else None,
        ean=payload.ean.strip() if payload.ean else None,
        category=payload.category,
        image_url=payload.image_url,
        status=payload.status,
    )
    db.add(product)
    db.flush()
    record_usage(db, org, "products_monitored", 1)
    record_change(
        db,
        organization_id=org.id,
        product_id=product.id,
        field_name="created",
        old_value=None,
        new_value=product.name,
        source="api",
    )
    write_audit(
        db,
        action="product_created",
        resource_type="product",
        resource_id=str(product.id),
        result="success",
        organization_id=org.id,
        user_id=membership.user_id,
        ip_address=client_ip(request),
    )
    db.commit()
    return {"data": _product_out(product), "duplicates": find_duplicates(db, org, product)}


@router.get("/products/{product_id}")
def get_product(
    product_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    product = _get_product(product_id, org, db)
    variants = db.query(ProductVariant).filter_by(organization_id=org.id, product_id=product.id).all()
    images = (
        db.query(ProductImage)
        .filter_by(organization_id=org.id, product_id=product.id)
        .order_by(ProductImage.position)
        .all()
    )
    mappings = db.query(ProductMarketplaceMapping).filter_by(organization_id=org.id, product_id=product.id).all()
    supplier_mappings = db.query(ProductSupplierMapping).filter_by(organization_id=org.id, product_id=product.id).all()
    history = (
        db.query(ProductHistory)
        .filter_by(organization_id=org.id, product_id=product.id)
        .order_by(ProductHistory.created_at.desc())
        .limit(50)
        .all()
    )
    levels = db.query(InventoryLevel).filter_by(organization_id=org.id, product_id=product.id).all()
    data = _product_out(product)
    data["variants"] = [
        {
            "id": str(variant.id),
            "sku": variant.sku,
            "name": variant.name,
            "gtin": variant.gtin,
            "attributes": variant.attributes_json,
            "price_minor": variant.price_minor,
            "currency_code": variant.currency_code,
            "status": variant.status,
        }
        for variant in variants
    ]
    data["images"] = [
        {
            "id": str(image.id),
            "url": image.url,
            "file_name": image.file_name,
            "average_hash": image.average_hash,
            "source": image.source,
            "position": image.position,
            "is_primary": image.is_primary,
        }
        for image in images
    ]
    data["marketplace_mappings"] = [
        {"store_id": str(mapping.store_id), "provider_product_id": mapping.provider_product_id} for mapping in mappings
    ]
    data["supplier_mappings"] = [
        {
            "supplier_id": str(mapping.supplier_id),
            "supplier_product_id": mapping.supplier_product_id,
            "match_type": mapping.match_type,
            "match_confidence": mapping.match_confidence,
        }
        for mapping in supplier_mappings
    ]
    data["history"] = [
        {
            "field_name": row.field_name,
            "old_value": row.old_value,
            "new_value": row.new_value,
            "source": row.source,
            "created_at": row.created_at.isoformat(),
        }
        for row in history
    ]
    data["inventory"] = [
        {
            "store_id": str(level.store_id),
            "quantity_on_hand": level.quantity_on_hand,
            "quantity_reserved": level.quantity_reserved,
            "quantity_available": level.quantity_available,
            "last_synced_at": level.last_synced_at.isoformat() if level.last_synced_at else None,
        }
        for level in levels
    ]
    return {"data": data}


@router.patch("/products/{product_id}")
def update_product(
    product_id: uuid.UUID,
    payload: ProductUpdateIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    product = _get_product(product_id, org, db)
    _check_gtin(payload)
    if payload.status is not None and payload.status not in PRODUCT_STATUSES:
        raise HTTPException(status_code=400, detail="Product status is not valid.")
    if payload.sku is not None:
        sku = normalize_sku(payload.sku)
        _check_sku_unique(db, org, sku, exclude_product_id=product.id)
    changes = payload.model_dump(exclude_unset=True)
    for field_name, value in changes.items():
        if field_name == "sku":
            value = normalize_sku(value)
        old_value = getattr(product, field_name)
        if old_value != value:
            record_change(
                db,
                organization_id=org.id,
                product_id=product.id,
                field_name=field_name,
                old_value=old_value,
                new_value=value,
                source="api",
            )
            setattr(product, field_name, value)
    db.commit()
    return {"data": _product_out(product), "duplicates": find_duplicates(db, org, product)}


@router.delete("/products/{product_id}")
def delete_product(
    product_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    db: Session = Depends(get_db),
):
    product = _get_product(product_id, org, db)
    from datetime import datetime, timezone

    product.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"data": {"deleted": True}}


@router.get("/products/{product_id}/duplicates")
def list_duplicates(
    product_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    product = _get_product(product_id, org, db)
    return {"data": find_duplicates(db, org, product)}


@router.post("/products/{product_id}/merge")
def merge_product(
    product_id: uuid.UUID,
    payload: ProductMergeIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    from datetime import datetime, timezone

    canonical = _get_product(product_id, org, db)
    duplicate = _get_product(payload.duplicate_product_id, org, db)
    if canonical.id == duplicate.id:
        raise HTTPException(status_code=400, detail="A product cannot be merged into itself.")
    # Re-point marketplace mappings, skipping ones that would collide.
    for mapping in db.query(ProductMarketplaceMapping).filter_by(product_id=duplicate.id).all():
        existing = (
            db.query(ProductMarketplaceMapping)
            .filter_by(store_id=mapping.store_id, provider_product_id=mapping.provider_product_id)
            .first()
        )
        if existing is None:
            mapping.product_id = canonical.id
        else:
            db.delete(mapping)
    for mapping in db.query(ProductSupplierMapping).filter_by(product_id=duplicate.id).all():
        existing = (
            db.query(ProductSupplierMapping)
            .filter_by(
                product_id=canonical.id,
                supplier_id=mapping.supplier_id,
                supplier_product_id=mapping.supplier_product_id,
            )
            .first()
        )
        if existing is None:
            mapping.product_id = canonical.id
        else:
            db.delete(mapping)
    for listing in db.query(Listing).filter_by(product_id=duplicate.id).all():
        listing.product_id = canonical.id
    for level in db.query(InventoryLevel).filter_by(product_id=duplicate.id).all():
        existing = (
            db.query(InventoryLevel)
            .filter_by(store_id=level.store_id, product_id=canonical.id, variant_id=level.variant_id)
            .first()
        )
        if existing is None:
            level.product_id = canonical.id
        else:
            existing.quantity_on_hand += level.quantity_on_hand
            existing.quantity_reserved += level.quantity_reserved
            existing.quantity_available += level.quantity_available
            db.delete(level)
    for movement in db.query(InventoryMovement).filter_by(product_id=duplicate.id).all():
        movement.product_id = canonical.id
    for review in db.query(ProductReview).filter_by(product_id=duplicate.id).all():
        review.product_id = canonical.id
    for variant in db.query(ProductVariant).filter_by(product_id=duplicate.id).all():
        variant.product_id = canonical.id
    duplicate.deleted_at = datetime.now(timezone.utc)
    record_change(
        db,
        organization_id=org.id,
        product_id=canonical.id,
        field_name="merged_duplicate",
        old_value=str(duplicate.id),
        new_value=duplicate.name,
        source="api",
    )
    db.commit()
    return {
        "data": {"merged": True, "canonical_product_id": str(canonical.id), "duplicate_product_id": str(duplicate.id)}
    }


@router.post("/products/{product_id}/variants", status_code=201)
def create_variant(
    product_id: uuid.UUID,
    payload: ProductVariantIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    product = _get_product(product_id, org, db)
    _check_gtin(payload)
    sku = normalize_sku(payload.sku)
    if sku:
        _check_sku_unique(db, org, sku, exclude_product_id=product.id)
        existing = db.query(ProductVariant).filter_by(product_id=product.id, sku=sku).first()
        if existing is not None:
            raise HTTPException(status_code=409, detail="A variant already uses this SKU.")
    variant = ProductVariant(
        organization_id=org.id,
        product_id=product.id,
        sku=sku,
        name=payload.name,
        gtin=payload.gtin.strip() if payload.gtin else None,
        upc=payload.upc.strip() if payload.upc else None,
        ean=payload.ean.strip() if payload.ean else None,
        attributes_json=payload.attributes or {},
        price_minor=payload.price_minor,
        currency_code=payload.currency_code,
        image_url=payload.image_url,
        status=payload.status,
    )
    db.add(variant)
    db.commit()
    return {
        "data": {
            "id": str(variant.id),
            "sku": variant.sku,
            "name": variant.name,
            "attributes": variant.attributes_json,
            "price_minor": variant.price_minor,
            "currency_code": variant.currency_code,
            "status": variant.status,
        }
    }


@router.post("/products/{product_id}/images", status_code=201)
def add_image(
    product_id: uuid.UUID,
    payload: ProductImageIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    product = _get_product(product_id, org, db)
    if not payload.url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="Image URL must start with http:// or https://.")
    if payload.is_primary:
        db.query(ProductImage).filter_by(product_id=product.id, is_primary=True).update({"is_primary": False})
    image = ProductImage(
        organization_id=org.id,
        product_id=product.id,
        variant_id=payload.variant_id,
        url=payload.url,
        source="url",
        position=payload.position,
        is_primary=payload.is_primary,
    )
    db.add(image)
    db.commit()
    return {"data": {"id": str(image.id), "url": image.url, "average_hash": None, "source": "url"}}


@router.post("/products/{product_id}/images/upload", status_code=201)
async def upload_image(
    product_id: uuid.UUID,
    organization_id: uuid.UUID,
    file: UploadFile = File(...),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    product = _get_product(product_id, org, db)
    if not file.filename or not file.filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        raise HTTPException(status_code=400, detail="Upload a PNG, JPG, or WebP image.")
    raw = await file.read()
    if len(raw) > 5_000_000:
        raise HTTPException(status_code=413, detail="Image is too large. The limit is 5 MB.")
    image_hash = average_hash(raw)
    image = ProductImage(
        organization_id=org.id,
        product_id=product.id,
        url=None,
        file_name=file.filename,
        average_hash=image_hash,
        content_hash=content_hash(raw),
        source="upload",
        position=0,
    )
    db.add(image)
    db.commit()
    return {
        "data": {
            "id": str(image.id),
            "file_name": image.file_name,
            "average_hash": image.average_hash,
            "content_hash": image.content_hash,
            "hashable": image_hash is not None,
        }
    }


@router.get("/products/{product_id}/images/similar")
def similar_images(
    product_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    product = _get_product(product_id, org, db)
    own_images = (
        db.query(ProductImage)
        .filter(
            ProductImage.organization_id == org.id,
            ProductImage.product_id == product.id,
            ProductImage.average_hash.isnot(None),
        )
        .all()
    )
    if not own_images:
        return {"data": [], "note": "This product has no hashed images, so image similarity is unavailable."}
    others = (
        db.query(ProductImage)
        .filter(
            ProductImage.organization_id == org.id,
            ProductImage.product_id != product.id,
            ProductImage.average_hash.isnot(None),
        )
        .all()
    )
    results = []
    for own in own_images:
        for other in others:
            similarity = image_similarity(own.average_hash, other.average_hash)
            if similarity is not None and similarity > 0:
                results.append(
                    {
                        "product_id": str(other.product_id),
                        "image_id": str(other.id),
                        "similarity": similarity,
                        "method": "average_hash",
                    }
                )
    results.sort(key=lambda row: row["similarity"], reverse=True)
    return {"data": results[:20]}


@router.get("/products/{product_id}/supplier-matches")
def supplier_matches(
    product_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    from ..integrations.suppliers import match_supplier_product

    product = _get_product(product_id, org, db)
    mappings = db.query(ProductSupplierMapping).filter_by(organization_id=org.id, product_id=product.id).all()
    rows = []
    for mapping in mappings:
        supplier_product = (
            db.query(SupplierProduct)
            .filter_by(supplier_id=mapping.supplier_id, supplier_product_id=mapping.supplier_product_id)
            .first()
        )
        if supplier_product is None:
            continue
        rows.append(
            {
                "supplier_id": str(mapping.supplier_id),
                "supplier_product_id": mapping.supplier_product_id,
                "supplier_product_name": supplier_product.name,
                "match_type": mapping.match_type,
                "match_confidence": mapping.match_confidence,
                "price_minor": supplier_product.price_minor,
                "currency_code": supplier_product.currency_code,
                "stock_quantity": supplier_product.stock_quantity,
                "shipping_estimate_days": supplier_product.shipping_estimate_days,
                "source": "stored_mapping",
            }
        )
    # Unmapped supplier products are matched deterministically by
    # GTIN, SKU, or normalized title, and by text similarity.
    mapped_keys = {(row["supplier_id"], row["supplier_product_id"]) for row in rows}
    supplier_products = db.query(SupplierProduct).filter_by(organization_id=org.id).all()
    for supplier_product in supplier_products:
        key = (str(supplier_product.supplier_id), supplier_product.supplier_product_id)
        if key in mapped_keys:
            continue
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
                    "supplier_product_name": supplier_product.name,
                    "match_type": match[0],
                    "match_confidence": match[1],
                    "price_minor": supplier_product.price_minor,
                    "currency_code": supplier_product.currency_code,
                    "stock_quantity": supplier_product.stock_quantity,
                    "shipping_estimate_days": supplier_product.shipping_estimate_days,
                    "source": "deterministic_match",
                }
            )
            continue
        similarity = text_similarity(product.name, supplier_product.name)
        if similarity >= 0.6:
            rows.append(
                {
                    "supplier_id": str(supplier_product.supplier_id),
                    "supplier_product_id": supplier_product.supplier_product_id,
                    "supplier_product_name": supplier_product.name,
                    "match_type": "text",
                    "match_confidence": round(similarity, 4),
                    "price_minor": supplier_product.price_minor,
                    "currency_code": supplier_product.currency_code,
                    "stock_quantity": supplier_product.stock_quantity,
                    "shipping_estimate_days": supplier_product.shipping_estimate_days,
                    "source": "text_similarity",
                }
            )
    rows.sort(key=lambda row: row["match_confidence"], reverse=True)
    return {"data": rows}


@router.post("/products/{product_id}/watchlist", status_code=201)
def add_watchlist(
    product_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    product = _get_product(product_id, org, db)
    existing = db.query(ProductWatchlist).filter_by(organization_id=org.id, product_id=product.id).first()
    if existing is not None:
        return {"data": {"product_id": str(product.id), "watchlisted": True}}
    db.add(ProductWatchlist(organization_id=org.id, product_id=product.id))
    db.commit()
    return {"data": {"product_id": str(product.id), "watchlisted": True}}


@router.delete("/products/{product_id}/watchlist")
def remove_watchlist(
    product_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    product = _get_product(product_id, org, db)
    db.query(ProductWatchlist).filter_by(organization_id=org.id, product_id=product.id).delete()
    db.commit()
    return {"data": {"product_id": str(product.id), "watchlisted": False}}


@router.post("/products/import", status_code=201)
async def import_products_file(
    request: Request,
    organization_id: uuid.UUID,
    import_type: str = Form(...),
    store_id: uuid.UUID | None = Form(default=None),
    file: UploadFile = File(...),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    if import_type not in ("products", "inventory", "reviews"):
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
        record = import_product_csv(
            db,
            organization_id=org.id,
            user_id=membership.user_id,
            import_type=import_type,
            file_name=file.filename,
            text=text,
            store_id=store_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    write_audit(
        db,
        action="product_csv_imported",
        resource_type="csv_import",
        resource_id=str(record.id),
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
    return {
        "data": {
            "id": str(record.id),
            "import_type": record.import_type,
            "file_name": record.file_name,
            "rows_total": record.rows_total,
            "rows_succeeded": record.rows_succeeded,
            "rows_failed": record.rows_failed,
            "status": record.status,
            "error_summary_json": record.error_summary_json,
        }
    }


@router.get("/listings")
def list_listings(
    organization_id: uuid.UUID,
    store_id: uuid.UUID | None = Query(default=None),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    query = db.query(Listing).filter_by(organization_id=org.id)
    if store_id:
        query = query.filter_by(store_id=store_id)
    listings = query.order_by(Listing.created_at).limit(100).all()
    return {"data": [ListingOut.model_validate(listing).model_dump(mode="json") for listing in listings]}


@router.get("/orders")
def list_orders(
    organization_id: uuid.UUID,
    store_id: uuid.UUID | None = Query(default=None),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    query = db.query(Order).filter_by(organization_id=org.id)
    if store_id:
        query = query.filter_by(store_id=store_id)
    orders = query.order_by(Order.created_at).limit(100).all()
    return {"data": [OrderOut.model_validate(order).model_dump(mode="json") for order in orders]}
