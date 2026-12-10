"""Business Context Engine (v1.0).

One shared context per organization. Agents read this context
instead of keeping their own copy of business facts. Context is
retrieved by organization id and, where given, store id. Only
counts and stored facts are included; buyer PII is not copied
into context, and no marketplace call is made here.
"""

from sqlalchemy.orm import Session

from ..models import (
    AgentRun,
    Approval,
    InventoryAlert,
    Listing,
    Order,
    OrderException,
    Organization,
    Product,
    Store,
    Supplier,
    SupplierAlert,
)


def build_business_context(db: Session, org: Organization, store_id=None) -> dict:
    """Build the shared business context for an organization."""
    store_filter = {"organization_id": org.id}
    if store_id is not None:
        store_filter["store_id"] = store_id
    stores = db.query(Store).filter_by(organization_id=org.id).all()
    products = db.query(Product).filter_by(organization_id=org.id, deleted_at=None).count()
    listings = (
        db.query(Listing).filter_by(**store_filter).count()
        if store_id is not None
        else db.query(Listing).filter_by(organization_id=org.id).count()
    )
    orders = (
        db.query(Order).filter_by(**store_filter).count()
        if store_id is not None
        else db.query(Order).filter_by(organization_id=org.id).count()
    )
    open_inventory_alerts = db.query(InventoryAlert).filter_by(organization_id=org.id, status="open").count()
    open_supplier_alerts = db.query(SupplierAlert).filter_by(organization_id=org.id, status="open").count()
    open_order_exceptions = db.query(OrderException).filter_by(organization_id=org.id, status="open").count()
    pending_approvals = db.query(Approval).filter_by(organization_id=org.id, status="pending").count()
    suppliers = db.query(Supplier).filter_by(organization_id=org.id).count()
    recent_runs = (
        db.query(AgentRun).filter_by(organization_id=org.id).order_by(AgentRun.created_at.desc()).limit(10).all()
    )
    return {
        "organization": {
            "id": str(org.id),
            "name": org.name,
            "slug": org.slug,
            "currency_code": org.currency_code,
            "timezone": org.timezone,
        },
        "stores": [
            {
                "id": str(store.id),
                "provider": store.provider,
                "name": store.name,
                "status": store.status,
                "last_synced_at": store.last_synced_at.isoformat() if store.last_synced_at else None,
            }
            for store in stores
        ],
        "counts": {
            "products": products,
            "listings": listings,
            "orders": orders,
            "suppliers": suppliers,
            "open_inventory_alerts": open_inventory_alerts,
            "open_supplier_alerts": open_supplier_alerts,
            "open_order_exceptions": open_order_exceptions,
            "pending_approvals": pending_approvals,
        },
        "recent_agent_runs": [
            {"agent_id": run.agent_id, "status": run.status, "trigger": run.trigger} for run in recent_runs
        ],
        "data_note": (
            "Counts come from stored records only. No live marketplace "
            "data is included, and no exact seven day sold data is claimed."
        ),
    }
