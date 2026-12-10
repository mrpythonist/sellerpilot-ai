"""Append-only product change history (v0.7)."""

from sqlalchemy.orm import Session

from ..models import ProductHistory


def record_change(
    db: Session,
    *,
    organization_id,
    product_id,
    field_name: str,
    old_value,
    new_value,
    source: str = "api",
    reference_id: str | None = None,
) -> None:
    old_text = None if old_value is None else str(old_value)
    new_text = None if new_value is None else str(new_value)
    if old_text == new_text:
        return
    db.add(
        ProductHistory(
            organization_id=organization_id,
            product_id=product_id,
            field_name=field_name,
            old_value=old_text,
            new_value=new_text,
            source=source,
            reference_id=reference_id,
        )
    )
