"""Profit Intelligence endpoints (v0.8).

All calculations are deterministic and go through
app.intelligence.profit.calculate_profit. Every calculation is
stored append-only with its inputs, assumptions, and formula
version. No language model is involved in any figure.
"""

import uuid
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_organization, require_min_role
from ..intelligence.profit import FORMULA_VERSION, ProfitInputs, calculate_profit, convert_currency
from ..models import (
    CurrencyRate,
    FeeRule,
    Organization,
    OrganizationMembership,
    Product,
    ProfitCalculation,
    ProfitScenario,
    Supplier,
    SupplierProduct,
    TaxConfig,
)
from ..schemas import CurrencyRateIn, FeeRuleIn, ProfitCalculateIn, ProfitSimulateIn, TaxConfigIn

router = APIRouter(prefix="/api/v1/profit", tags=["profit"])


def _calc_out(calc: ProfitCalculation) -> dict:
    return {
        "id": str(calc.id),
        "product_id": str(calc.product_id),
        "store_id": str(calc.store_id) if calc.store_id else None,
        "supplier_id": str(calc.supplier_id) if calc.supplier_id else None,
        "selling_price_minor": calc.selling_price_minor,
        "currency_code": calc.currency_code,
        "inputs": calc.inputs_json,
        "assumptions": calc.assumptions_json.get("items", []),
        "formula_version": calc.formula_version,
        "gross_profit_minor": calc.gross_profit_minor,
        "net_contribution_minor": calc.net_contribution_minor,
        "total_cost_minor": calc.total_cost_minor,
        "margin_bps": calc.margin_bps,
        "margin_percent": calc.margin_bps / 100.0 if calc.margin_bps is not None else None,
        "roi_bps": calc.roi_bps,
        "roi_percent": calc.roi_bps / 100.0 if calc.roi_bps is not None else None,
        "break_even_price_minor": calc.break_even_price_minor,
        "minimum_selling_price_minor": calc.minimum_selling_price_minor,
        "calculated_by": calc.calculated_by,
        "calculated_at": calc.calculated_at.isoformat(),
    }


def _resolve_fees(db: Session, org: Organization, payload: ProfitCalculateIn) -> tuple[ProfitInputs, list[str]]:
    """Build ProfitInputs, applying stored fee rules and tax config."""
    inputs = ProfitInputs(
        selling_price_minor=payload.selling_price_minor,
        currency_code=payload.currency_code,
        product_cost_minor=payload.product_cost_minor,
        marketplace_fee_minor=payload.marketplace_fee_minor,
        payment_fee_minor=payload.payment_fee_minor,
        shipping_minor=payload.shipping_minor,
        fulfilment_minor=payload.fulfilment_minor,
        packaging_minor=payload.packaging_minor,
        tax_minor=payload.tax_minor,
        advertising_minor=payload.advertising_minor,
        return_allowance_minor=payload.return_allowance_minor,
    )
    notes: list[str] = []
    if payload.provider:
        for fee_type, field in (("marketplace", "marketplace"), ("payment", "payment")):
            explicit = payload.marketplace_fee_minor if fee_type == "marketplace" else payload.payment_fee_minor
            if explicit is not None:
                continue
            rule = (
                db.query(FeeRule)
                .filter_by(organization_id=org.id, provider=payload.provider, fee_type=fee_type, active=True)
                .order_by(FeeRule.created_at.desc())
                .first()
            )
            if rule is not None:
                if fee_type == "marketplace":
                    inputs.marketplace_fee_percent_bps = rule.percent_bps
                    inputs.marketplace_fee_flat_minor = rule.flat_minor
                else:
                    inputs.payment_fee_percent_bps = rule.percent_bps
                    inputs.payment_fee_flat_minor = rule.flat_minor
                notes.append(
                    f"{fee_type} fee rule '{rule.name}' applied: "
                    f"{rule.percent_bps} bps plus {rule.flat_minor} minor units."
                )
    if payload.tax_minor is None:
        tax_config = db.query(TaxConfig).filter_by(organization_id=org.id).first()
        if tax_config is not None and tax_config.rate_bps:
            inputs.tax_rate_bps = tax_config.rate_bps
            notes.append(
                f"Tax rate {tax_config.rate_bps} basis points applied from the organization tax configuration."
            )
    return inputs, notes


def _store_calculation(
    db: Session, org: Organization, payload: ProfitCalculateIn, result, calculated_by: str
) -> ProfitCalculation:
    inputs_json = {
        "selling_price_minor": payload.selling_price_minor,
        "currency_code": payload.currency_code,
        "product_cost_minor": payload.product_cost_minor,
        "marketplace_fee_minor": payload.marketplace_fee_minor,
        "payment_fee_minor": payload.payment_fee_minor,
        "provider": payload.provider,
        "shipping_minor": payload.shipping_minor,
        "fulfilment_minor": payload.fulfilment_minor,
        "packaging_minor": payload.packaging_minor,
        "tax_minor": payload.tax_minor,
        "advertising_minor": payload.advertising_minor,
        "return_allowance_minor": payload.return_allowance_minor,
    }
    calc = ProfitCalculation(
        organization_id=org.id,
        product_id=payload.product_id,
        store_id=payload.store_id,
        supplier_id=payload.supplier_id,
        selling_price_minor=payload.selling_price_minor,
        currency_code=payload.currency_code,
        inputs_json=inputs_json,
        assumptions_json={"items": list(result.assumptions)},
        formula_version=FORMULA_VERSION,
        gross_profit_minor=result.gross_profit_minor,
        net_contribution_minor=result.net_contribution_minor,
        total_cost_minor=result.total_cost_minor,
        margin_bps=result.margin_bps,
        roi_bps=result.roi_bps,
        break_even_price_minor=result.break_even_price_minor,
        minimum_selling_price_minor=result.minimum_selling_price_minor,
        calculated_by=calculated_by,
    )
    db.add(calc)
    db.flush()
    return calc


@router.post("/calculate", status_code=201)
def calculate(
    payload: ProfitCalculateIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    product = db.query(Product).filter_by(id=payload.product_id, organization_id=org.id, deleted_at=None).first()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    if payload.supplier_id is not None:
        supplier = db.query(Supplier).filter_by(id=payload.supplier_id, organization_id=org.id, deleted_at=None).first()
        if supplier is None:
            raise HTTPException(status_code=404, detail="Supplier not found.")
    inputs, _notes = _resolve_fees(db, org, payload)
    try:
        result = calculate_profit(inputs)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    calc = _store_calculation(db, org, payload, result, calculated_by="user")
    db.commit()
    return {"data": _calc_out(calc)}


@router.get("/calculations/{calculation_id}")
def get_calculation(
    calculation_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    calc = db.query(ProfitCalculation).filter_by(id=calculation_id, organization_id=org.id).first()
    if calc is None:
        raise HTTPException(status_code=404, detail="Calculation not found.")
    return {"data": _calc_out(calc)}


@router.post("/simulate", status_code=201)
def simulate(
    payload: ProfitSimulateIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    product = db.query(Product).filter_by(id=payload.base.product_id, organization_id=org.id, deleted_at=None).first()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    if not payload.scenarios:
        raise HTTPException(status_code=400, detail="At least one scenario is required.")
    base_inputs, _notes = _resolve_fees(db, org, payload.base)
    try:
        base_result = calculate_profit(base_inputs)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    base_calc = _store_calculation(db, org, payload.base, base_result, calculated_by="user")
    rows = []
    for scenario in payload.scenarios:
        name = str(scenario.get("name", "scenario"))
        overrides = {key: value for key, value in scenario.items() if key != "name"}
        merged = payload.base.model_dump()
        merged.update(overrides)
        try:
            scenario_payload = ProfitCalculateIn(**merged)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Scenario '{name}' has invalid inputs: {exc}") from exc
        scenario_inputs, _notes = _resolve_fees(db, org, scenario_payload)
        try:
            scenario_result = calculate_profit(scenario_inputs)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Scenario '{name}': {exc}") from exc
        record = ProfitScenario(
            organization_id=org.id,
            profit_calculation_id=base_calc.id,
            product_id=product.id,
            name=name,
            inputs_json=scenario_payload.model_dump(mode="json"),
            result_json=scenario_result.to_dict(),
        )
        db.add(record)
        db.flush()
        rows.append({"id": str(record.id), "name": name, "result": scenario_result.to_dict()})
    db.commit()
    return {"data": {"base_calculation": _calc_out(base_calc), "scenarios": rows}}


@router.get("/compare")
def compare_suppliers_profit(
    product_id: uuid.UUID,
    organization_id: uuid.UUID,
    selling_price_minor: int = Query(ge=0),
    currency_code: str = Query(default="USD", max_length=3),
    shipping_minor: int = Query(default=0, ge=0),
    fulfilment_minor: int = Query(default=0, ge=0),
    packaging_minor: int = Query(default=0, ge=0),
    tax_minor: int | None = Query(default=None, ge=0),
    advertising_minor: int = Query(default=0, ge=0),
    return_allowance_minor: int = Query(default=0, ge=0),
    provider: str | None = Query(default=None, max_length=30),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    from ..models import ProductSupplierMapping

    product = db.query(Product).filter_by(id=product_id, organization_id=org.id, deleted_at=None).first()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    mappings = db.query(ProductSupplierMapping).filter_by(organization_id=org.id, product_id=product.id).all()
    rows = []
    for mapping in mappings:
        supplier_product = (
            db.query(SupplierProduct)
            .filter_by(supplier_id=mapping.supplier_id, supplier_product_id=mapping.supplier_product_id)
            .first()
        )
        if supplier_product is None or supplier_product.price_minor is None:
            continue
        if supplier_product.currency_code != currency_code:
            continue
        payload = ProfitCalculateIn(
            product_id=product.id,
            supplier_id=mapping.supplier_id,
            selling_price_minor=selling_price_minor,
            currency_code=currency_code,
            product_cost_minor=supplier_product.price_minor,
            provider=provider,
            shipping_minor=shipping_minor,
            fulfilment_minor=fulfilment_minor,
            packaging_minor=packaging_minor,
            tax_minor=tax_minor,
            advertising_minor=advertising_minor,
            return_allowance_minor=return_allowance_minor,
        )
        inputs, _notes = _resolve_fees(db, org, payload)
        result = calculate_profit(inputs)
        rows.append(
            {
                "supplier_id": str(mapping.supplier_id),
                "supplier_product_id": mapping.supplier_product_id,
                "match_type": mapping.match_type,
                "match_confidence": mapping.match_confidence,
                "product_cost_minor": supplier_product.price_minor,
                "shipping_estimate_days": supplier_product.shipping_estimate_days,
                "stock_quantity": supplier_product.stock_quantity,
                "result": result.to_dict(),
            }
        )
    rows.sort(key=lambda row: row["result"]["net_contribution_minor"], reverse=True)
    return {"data": rows, "note": "Supplier costs are the stored supplier prices. No live supplier price was fetched."}


@router.get("/history")
def profit_history(
    organization_id: uuid.UUID,
    product_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    query = db.query(ProfitCalculation).filter_by(organization_id=org.id)
    if product_id:
        query = query.filter_by(product_id=product_id)
    total = query.count()
    rows = query.order_by(ProfitCalculation.created_at.desc()).offset(offset).limit(limit).all()
    return {"data": [_calc_out(row) for row in rows], "total": total}


@router.get("/fee-rules")
def list_fee_rules(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    rules = db.query(FeeRule).filter_by(organization_id=org.id).order_by(FeeRule.created_at).all()
    return {
        "data": [
            {
                "id": str(rule.id),
                "provider": rule.provider,
                "fee_type": rule.fee_type,
                "name": rule.name,
                "percent_bps": rule.percent_bps,
                "flat_minor": rule.flat_minor,
                "currency_code": rule.currency_code,
                "category": rule.category,
                "active": rule.active,
            }
            for rule in rules
        ]
    }


@router.post("/fee-rules", status_code=201)
def create_fee_rule(
    payload: FeeRuleIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    if payload.fee_type not in ("marketplace", "payment"):
        raise HTTPException(status_code=400, detail="Fee type is not valid.")
    rule = FeeRule(
        organization_id=org.id,
        provider=payload.provider,
        fee_type=payload.fee_type,
        name=payload.name,
        percent_bps=payload.percent_bps,
        flat_minor=payload.flat_minor,
        currency_code=payload.currency_code,
        category=payload.category,
        active=payload.active,
    )
    db.add(rule)
    db.commit()
    return {
        "data": {
            "id": str(rule.id),
            "provider": rule.provider,
            "fee_type": rule.fee_type,
            "name": rule.name,
            "percent_bps": rule.percent_bps,
            "flat_minor": rule.flat_minor,
        }
    }


@router.get("/tax-config")
def get_tax_config(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    config = db.query(TaxConfig).filter_by(organization_id=org.id).first()
    if config is None:
        return {"data": {"rate_bps": 0, "applies_to": "selling_price", "configured": False}}
    return {"data": {"rate_bps": config.rate_bps, "applies_to": config.applies_to, "configured": True}}


@router.put("/tax-config")
def set_tax_config(
    payload: TaxConfigIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    config = db.query(TaxConfig).filter_by(organization_id=org.id).first()
    if config is None:
        config = TaxConfig(organization_id=org.id, rate_bps=payload.rate_bps, applies_to=payload.applies_to)
        db.add(config)
    else:
        config.rate_bps = payload.rate_bps
        config.applies_to = payload.applies_to
    db.commit()
    return {"data": {"rate_bps": config.rate_bps, "applies_to": config.applies_to, "configured": True}}


@router.get("/currency-rates")
def list_currency_rates(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    rates = db.query(CurrencyRate).filter_by(organization_id=org.id).order_by(CurrencyRate.created_at).all()
    return {
        "data": [
            {
                "id": str(rate.id),
                "from_currency": rate.from_currency,
                "to_currency": rate.to_currency,
                "rate": rate.rate,
                "source": rate.source,
                "effective_at": rate.effective_at.isoformat(),
            }
            for rate in rates
        ]
    }


@router.post("/currency-rates", status_code=201)
def create_currency_rate(
    payload: CurrencyRateIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    try:
        rate_value = Decimal(payload.rate)
    except InvalidOperation:
        raise HTTPException(status_code=400, detail="Rate must be a number.") from None
    if rate_value <= 0:
        raise HTTPException(status_code=400, detail="Rate must be positive.")
    if payload.from_currency == payload.to_currency:
        raise HTTPException(status_code=400, detail="From and to currency must differ.")
    existing = (
        db.query(CurrencyRate)
        .filter_by(organization_id=org.id, from_currency=payload.from_currency, to_currency=payload.to_currency)
        .first()
    )
    if existing is not None:
        existing.rate = str(rate_value)
        existing.source = payload.source
        db.commit()
        return {"data": {"id": str(existing.id), "rate": existing.rate}}
    rate = CurrencyRate(
        organization_id=org.id,
        from_currency=payload.from_currency,
        to_currency=payload.to_currency,
        rate=str(rate_value),
        source=payload.source,
    )
    db.add(rate)
    db.commit()
    return {"data": {"id": str(rate.id), "rate": rate.rate}}


@router.post("/convert")
def convert_amount(
    organization_id: uuid.UUID,
    amount_minor: int = Query(ge=0),
    from_currency: str = Query(max_length=3),
    to_currency: str = Query(max_length=3),
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    if from_currency == to_currency:
        return {"data": {"amount_minor": amount_minor, "currency_code": to_currency, "rate": "1"}}
    rate = (
        db.query(CurrencyRate)
        .filter_by(organization_id=org.id, from_currency=from_currency, to_currency=to_currency)
        .order_by(CurrencyRate.effective_at.desc())
        .first()
    )
    if rate is None:
        raise HTTPException(
            status_code=404,
            detail="No stored exchange rate for this currency pair. Conversion is unavailable, not estimated.",
        )
    converted = convert_currency(amount_minor, Decimal(rate.rate))
    return {"data": {"amount_minor": converted, "currency_code": to_currency, "rate": rate.rate, "source": rate.source}}
