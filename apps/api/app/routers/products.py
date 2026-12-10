"""Minimal read endpoints for synced data (v0.5, v0.6).

These are the read path for data written by store syncs: products,
listings, and orders, all scoped to the organization. Full product
search, filters, and management are v0.7 work and are not claimed
here.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_organization
from ..models import Listing, Order, Organization, Product
from ..schemas import ListingOut, OrderOut, ProductOut

router = APIRouter(prefix="/api/v1", tags=["products"])


@router.get("/products")
def list_products(
    organization_id: uuid.UUID,
    store_id: uuid.UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=200),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    query = db.query(Product).filter_by(organization_id=org.id, deleted_at=None)
    if search:
        query = query.filter(Product.name.ilike(f"%{search}%"))
    if store_id:
        from ..models import ProductMarketplaceMapping

        query = query.join(ProductMarketplaceMapping, ProductMarketplaceMapping.product_id == Product.id).filter(
            ProductMarketplaceMapping.store_id == store_id
        )
    products = query.order_by(Product.created_at).limit(100).all()
    return {"data": [ProductOut.model_validate(product).model_dump(mode="json") for product in products]}


@router.get("/products/{product_id}")
def get_product(
    product_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    product = db.query(Product).filter_by(id=product_id, organization_id=org.id, deleted_at=None).first()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    return {"data": ProductOut.model_validate(product).model_dump(mode="json")}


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
