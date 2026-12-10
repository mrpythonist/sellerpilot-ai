"""Analytics dashboard endpoint (v1.2.2).

Every figure comes from stored rows only. A section with no data is
returned unavailable with a reason, never with invented numbers.
"""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..analytics import build_analytics
from ..database import get_db
from ..deps import get_organization
from ..models import Organization

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])


@router.get("/overview")
def get_analytics_overview(
    organization_id: uuid.UUID,
    days: int = Query(default=30, ge=1, le=365),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    return {"data": build_analytics(db, org, days=days)}
