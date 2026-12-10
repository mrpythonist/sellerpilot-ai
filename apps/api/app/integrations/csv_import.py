"""CSV import framework (v0.4, v0.6).

CSV import is the fallback where an API does not support an operation.
Every row is validated on its own. A failed row is recorded with its
row number and reason and does not block the rest of the file. A
successful import records the file name, row counts, and the user who
imported it in csv_imports. Imports are capped at 5,000 rows and the
request body is capped at 1 MB by the security middleware.

Money in CSV files is in major units (for example 19.99) and is
converted to integer minor units on import. Prices must be zero or
positive. Quantities must be zero or positive integers.
"""

import csv
import io
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models import CsvImport, SupplierAvailability, SupplierPrice, SupplierProduct
from .base import money_to_minor

MAX_ROWS = 5000

# Required and optional columns per import type.
SCHEMAS: dict[str, dict[str, list[str]]] = {
    "supplier_catalog": {
        "required": ["supplier_product_id", "name"],
        "optional": ["sku", "gtin", "price", "currency_code", "stock_quantity", "shipping_estimate_days"],
    },
    "supplier_prices": {
        "required": ["supplier_product_id", "price"],
        "optional": ["currency_code"],
    },
    "supplier_availability": {
        "required": ["supplier_product_id", "in_stock"],
        "optional": ["quantity"],
    },
    "products": {
        "required": ["name"],
        "optional": ["sku", "description", "brand", "gtin", "upc", "ean", "category", "image_url"],
    },
    "inventory": {
        "required": ["sku", "quantity_on_hand"],
        "optional": [],
    },
}


def _parse_int(value: str | None, field: str) -> int:
    if value is None or str(value).strip() == "":
        raise ValueError(f"{field} is required.")
    try:
        number = int(str(value).strip())
    except ValueError:
        raise ValueError(f"{field} must be a whole number.") from None
    if number < 0:
        raise ValueError(f"{field} must be zero or positive.")
    return number


def _parse_bool(value: str | None, field: str) -> bool:
    text = (value or "").strip().lower()
    if text in ("true", "1", "yes", "y"):
        return True
    if text in ("false", "0", "no", "n"):
        return False
    raise ValueError(f"{field} must be true or false.")


def parse_csv_text(text: str) -> list[dict[str, str]]:
    """Parse CSV text into rows. Raises ValueError on bad CSV."""
    try:
        reader = csv.DictReader(io.StringIO(text))
        if reader.fieldnames is None:
            raise ValueError("The CSV file has no header row.")
        rows = []
        for row in reader:
            if row is None:
                continue
            if all(value is None or str(value).strip() == "" for value in row.values()):
                continue
            rows.append({(key or "").strip(): (value or "").strip() for key, value in row.items() if key})
        return rows
    except csv.Error as exc:
        raise ValueError(f"The CSV file could not be read: {exc}") from exc


def validate_rows(import_type: str, rows: list[dict[str, str]]) -> list[str]:
    """Return one error string per invalid row, in row order."""
    schema = SCHEMAS[import_type]
    errors: list[str] = []
    for index, row in enumerate(rows, start=2):
        missing = [field for field in schema["required"] if not row.get(field)]
        if missing:
            errors.append(f"Row {index}: missing {', '.join(missing)}.")
            continue
        try:
            if import_type in ("supplier_catalog", "supplier_prices"):
                price_minor, _currency = money_to_minor(row.get("price"), row.get("currency_code") or "USD")
                if price_minor is None:
                    raise ValueError("price must be a number.")
                if price_minor < 0:
                    raise ValueError("price must be zero or positive.")
            if import_type == "supplier_catalog":
                if row.get("stock_quantity"):
                    _parse_int(row.get("stock_quantity"), "stock_quantity")
                if row.get("shipping_estimate_days"):
                    _parse_int(row.get("shipping_estimate_days"), "shipping_estimate_days")
            if import_type == "supplier_availability":
                _parse_bool(row.get("in_stock"), "in_stock")
                if row.get("quantity"):
                    _parse_int(row.get("quantity"), "quantity")
            if import_type == "inventory":
                _parse_int(row.get("quantity_on_hand"), "quantity_on_hand")
        except ValueError as exc:
            errors.append(f"Row {index}: {exc}")
    return errors


def import_supplier_csv(
    db: Session,
    *,
    organization_id,
    supplier_id,
    user_id,
    import_type: str,
    file_name: str,
    text: str,
) -> CsvImport:
    """Import a supplier CSV file. Returns the CsvImport record.

    Only supplier import types are handled here. Product and inventory
    CSV imports are handled by the product service in v0.7; their
    schema is validated by validate_rows in this module.
    """
    if import_type not in ("supplier_catalog", "supplier_prices", "supplier_availability"):
        raise ValueError(f"Import type {import_type} is not a supplier import.")
    rows = parse_csv_text(text)
    if len(rows) > MAX_ROWS:
        raise ValueError(f"The CSV file has more than {MAX_ROWS} rows.")
    errors = validate_rows(import_type, rows)
    error_by_row = {int(error.split(":")[0].split()[1]): error for error in errors}
    succeeded = 0
    now = datetime.now(timezone.utc)
    for index, row in enumerate(rows, start=2):
        if index in error_by_row:
            continue
        supplier_product_id = row["supplier_product_id"]
        if import_type == "supplier_catalog":
            price_minor, currency = money_to_minor(row.get("price"), row.get("currency_code") or "USD")
            existing = (
                db.query(SupplierProduct)
                .filter_by(supplier_id=supplier_id, supplier_product_id=supplier_product_id)
                .first()
            )
            if existing is None:
                existing = SupplierProduct(
                    organization_id=organization_id,
                    supplier_id=supplier_id,
                    supplier_product_id=supplier_product_id,
                    name=row["name"],
                )
                db.add(existing)
            existing.name = row["name"]
            existing.sku = row.get("sku") or existing.sku
            existing.gtin = row.get("gtin") or existing.gtin
            existing.price_minor = price_minor
            existing.currency_code = currency
            if row.get("stock_quantity"):
                existing.stock_quantity = _parse_int(row.get("stock_quantity"), "stock_quantity")
            if row.get("shipping_estimate_days"):
                existing.shipping_estimate_days = _parse_int(
                    row.get("shipping_estimate_days"), "shipping_estimate_days"
                )
            existing.last_checked_at = now
            db.add(
                SupplierPrice(
                    organization_id=organization_id,
                    supplier_id=supplier_id,
                    supplier_product_id=supplier_product_id,
                    price_minor=price_minor if price_minor is not None else 0,
                    currency_code=currency,
                    recorded_at=now,
                )
            )
            db.add(
                SupplierAvailability(
                    organization_id=organization_id,
                    supplier_id=supplier_id,
                    supplier_product_id=supplier_product_id,
                    in_stock=(existing.stock_quantity or 0) > 0,
                    quantity=existing.stock_quantity,
                    recorded_at=now,
                )
            )
        elif import_type == "supplier_prices":
            price_minor, currency = money_to_minor(row.get("price"), row.get("currency_code") or "USD")
            db.add(
                SupplierPrice(
                    organization_id=organization_id,
                    supplier_id=supplier_id,
                    supplier_product_id=supplier_product_id,
                    price_minor=price_minor if price_minor is not None else 0,
                    currency_code=currency,
                    recorded_at=now,
                )
            )
            product = (
                db.query(SupplierProduct)
                .filter_by(supplier_id=supplier_id, supplier_product_id=supplier_product_id)
                .first()
            )
            if product is not None:
                product.price_minor = price_minor
                product.currency_code = currency
                product.last_checked_at = now
        else:
            in_stock = _parse_bool(row.get("in_stock"), "in_stock")
            quantity = _parse_int(row.get("quantity"), "quantity") if row.get("quantity") else None
            db.add(
                SupplierAvailability(
                    organization_id=organization_id,
                    supplier_id=supplier_id,
                    supplier_product_id=supplier_product_id,
                    in_stock=in_stock,
                    quantity=quantity,
                    recorded_at=now,
                )
            )
            product = (
                db.query(SupplierProduct)
                .filter_by(supplier_id=supplier_id, supplier_product_id=supplier_product_id)
                .first()
            )
            if product is not None:
                product.stock_quantity = quantity
                product.last_checked_at = now
        succeeded += 1
    status = "completed" if not errors else ("partial" if succeeded else "failed")
    record = CsvImport(
        organization_id=organization_id,
        user_id=user_id,
        import_type=import_type,
        file_name=file_name,
        rows_total=len(rows),
        rows_succeeded=succeeded,
        rows_failed=len(errors),
        status=status,
        error_summary_json={"errors": errors[:50], "total_errors": len(errors)},
    )
    db.add(record)
    db.commit()
    return record
