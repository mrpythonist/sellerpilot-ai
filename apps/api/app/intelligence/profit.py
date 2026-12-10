"""Deterministic profit calculation (v0.8).

Formula version 1, settled in docs/decisions/0005-profit-formula.md.
Money is integer minor units, rates are integer basis points
(1 percent = 100 bps). This module is the only place the arithmetic
lives: the API, the scenario simulator, and supplier comparison all
call calculate_profit. No language model is involved.

Gross profit G = P - C - M - Y - S - F - K
Net contribution N = G - T - A - R
Margin = N / P, ROI = N / C, both in basis points.
Break-even price solves N = 0 for P when the marketplace and payment
fees are a percentage of P plus a flat amount.
"""

import math
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

FORMULA_VERSION = "1"


@dataclass
class ProfitInputs:
    selling_price_minor: int
    currency_code: str = "USD"
    product_cost_minor: int = 0
    marketplace_fee_minor: int | None = None
    marketplace_fee_percent_bps: int | None = None
    marketplace_fee_flat_minor: int | None = None
    payment_fee_minor: int | None = None
    payment_fee_percent_bps: int | None = None
    payment_fee_flat_minor: int | None = None
    shipping_minor: int = 0
    fulfilment_minor: int = 0
    packaging_minor: int = 0
    tax_minor: int | None = None
    tax_rate_bps: int | None = None
    advertising_minor: int = 0
    return_allowance_minor: int = 0


@dataclass
class ProfitResult:
    selling_price_minor: int
    currency_code: str
    product_cost_minor: int
    marketplace_fee_minor: int
    payment_fee_minor: int
    shipping_minor: int
    fulfilment_minor: int
    packaging_minor: int
    tax_minor: int
    advertising_minor: int
    return_allowance_minor: int
    gross_profit_minor: int
    net_contribution_minor: int
    total_cost_minor: int
    margin_bps: int | None
    roi_bps: int | None
    break_even_price_minor: int | None
    minimum_selling_price_minor: int | None
    assumptions: list[str] = field(default_factory=list)
    formula_version: str = FORMULA_VERSION

    @property
    def margin_percent(self) -> float | None:
        return self.margin_bps / 100.0 if self.margin_bps is not None else None

    @property
    def roi_percent(self) -> float | None:
        return self.roi_bps / 100.0 if self.roi_bps is not None else None

    def to_dict(self) -> dict:
        return {
            "selling_price_minor": self.selling_price_minor,
            "currency_code": self.currency_code,
            "product_cost_minor": self.product_cost_minor,
            "marketplace_fee_minor": self.marketplace_fee_minor,
            "payment_fee_minor": self.payment_fee_minor,
            "shipping_minor": self.shipping_minor,
            "fulfilment_minor": self.fulfilment_minor,
            "packaging_minor": self.packaging_minor,
            "tax_minor": self.tax_minor,
            "advertising_minor": self.advertising_minor,
            "return_allowance_minor": self.return_allowance_minor,
            "gross_profit_minor": self.gross_profit_minor,
            "net_contribution_minor": self.net_contribution_minor,
            "total_cost_minor": self.total_cost_minor,
            "margin_bps": self.margin_bps,
            "margin_percent": self.margin_percent,
            "roi_bps": self.roi_bps,
            "roi_percent": self.roi_percent,
            "break_even_price_minor": self.break_even_price_minor,
            "minimum_selling_price_minor": self.minimum_selling_price_minor,
            "assumptions": self.assumptions,
            "formula_version": self.formula_version,
        }


def _bps_of(numerator: int, denominator: int) -> int | None:
    if denominator == 0:
        return None
    value = (Decimal(numerator) * Decimal(10000) / Decimal(denominator)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(value)


def _percent_fee(price_minor: int, percent_bps: int, flat_minor: int) -> int:
    fee = (Decimal(price_minor) * Decimal(percent_bps) / Decimal(10000)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(fee) + flat_minor


def _validate(inputs: ProfitInputs) -> None:
    for name, value in (
        ("selling_price_minor", inputs.selling_price_minor),
        ("product_cost_minor", inputs.product_cost_minor),
        ("shipping_minor", inputs.shipping_minor),
        ("fulfilment_minor", inputs.fulfilment_minor),
        ("packaging_minor", inputs.packaging_minor),
        ("advertising_minor", inputs.advertising_minor),
        ("return_allowance_minor", inputs.return_allowance_minor),
    ):
        if value < 0:
            raise ValueError(f"{name} must be zero or positive.")
    for name, value in (
        ("marketplace_fee_minor", inputs.marketplace_fee_minor),
        ("payment_fee_minor", inputs.payment_fee_minor),
        ("marketplace_fee_flat_minor", inputs.marketplace_fee_flat_minor),
        ("payment_fee_flat_minor", inputs.payment_fee_flat_minor),
        ("tax_minor", inputs.tax_minor),
    ):
        if value is not None and value < 0:
            raise ValueError(f"{name} must be zero or positive.")
    for name, value in (
        ("marketplace_fee_percent_bps", inputs.marketplace_fee_percent_bps),
        ("payment_fee_percent_bps", inputs.payment_fee_percent_bps),
        ("tax_rate_bps", inputs.tax_rate_bps),
    ):
        if value is not None and not 0 <= value <= 10000:
            raise ValueError(f"{name} must be between 0 and 10000 basis points.")


def calculate_profit(inputs: ProfitInputs) -> ProfitResult:
    _validate(inputs)
    assumptions: list[str] = []
    price = inputs.selling_price_minor

    if inputs.marketplace_fee_minor is not None:
        marketplace_fee = inputs.marketplace_fee_minor
    elif inputs.marketplace_fee_percent_bps is not None or inputs.marketplace_fee_flat_minor is not None:
        marketplace_fee = _percent_fee(
            price,
            inputs.marketplace_fee_percent_bps or 0,
            inputs.marketplace_fee_flat_minor or 0,
        )
        assumptions.append("Marketplace fee derived from the configured fee rule.")
    else:
        marketplace_fee = 0
        assumptions.append("No marketplace fee rule configured, fee treated as 0.")

    if inputs.payment_fee_minor is not None:
        payment_fee = inputs.payment_fee_minor
    elif inputs.payment_fee_percent_bps is not None or inputs.payment_fee_flat_minor is not None:
        payment_fee = _percent_fee(
            price,
            inputs.payment_fee_percent_bps or 0,
            inputs.payment_fee_flat_minor or 0,
        )
        assumptions.append("Payment fee derived from the configured fee rule.")
    else:
        payment_fee = 0
        assumptions.append("No payment fee rule configured, fee treated as 0.")

    if inputs.tax_minor is not None:
        tax = inputs.tax_minor
    elif inputs.tax_rate_bps is not None:
        tax = int(
            (Decimal(price) * Decimal(inputs.tax_rate_bps) / Decimal(10000)).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
        )
        assumptions.append(f"Tax derived from the configured tax rate of {inputs.tax_rate_bps} basis points.")
    else:
        tax = 0
        assumptions.append("No tax rate configured, tax treated as 0.")

    gross = (
        price
        - inputs.product_cost_minor
        - marketplace_fee
        - payment_fee
        - inputs.shipping_minor
        - inputs.fulfilment_minor
        - inputs.packaging_minor
    )
    net = gross - tax - inputs.advertising_minor - inputs.return_allowance_minor
    total_cost = (
        inputs.product_cost_minor
        + marketplace_fee
        + payment_fee
        + inputs.shipping_minor
        + inputs.fulfilment_minor
        + inputs.packaging_minor
        + tax
        + inputs.advertising_minor
        + inputs.return_allowance_minor
    )

    break_even = _break_even_price(inputs, marketplace_fee, payment_fee, tax)
    return ProfitResult(
        selling_price_minor=price,
        currency_code=inputs.currency_code,
        product_cost_minor=inputs.product_cost_minor,
        marketplace_fee_minor=marketplace_fee,
        payment_fee_minor=payment_fee,
        shipping_minor=inputs.shipping_minor,
        fulfilment_minor=inputs.fulfilment_minor,
        packaging_minor=inputs.packaging_minor,
        tax_minor=tax,
        advertising_minor=inputs.advertising_minor,
        return_allowance_minor=inputs.return_allowance_minor,
        gross_profit_minor=gross,
        net_contribution_minor=net,
        total_cost_minor=total_cost,
        margin_bps=_bps_of(net, price),
        roi_bps=_bps_of(net, inputs.product_cost_minor),
        break_even_price_minor=break_even,
        minimum_selling_price_minor=break_even,
        assumptions=assumptions,
    )


def _break_even_price(inputs: ProfitInputs, marketplace_fee: int, payment_fee: int, tax: int) -> int | None:
    """Price at which net contribution is zero, rounded up.

    Only the percentage parts of the marketplace and payment fees
    scale with price. When an explicit fee amount was supplied, its
    percentage part is zero and the fee is treated as fixed.
    """
    mkt_pct = inputs.marketplace_fee_percent_bps or 0
    pay_pct = inputs.payment_fee_percent_bps or 0
    if inputs.marketplace_fee_minor is not None:
        mkt_pct = 0
    if inputs.payment_fee_minor is not None:
        pay_pct = 0
    # A tax rate scales with price, so it belongs in the denominator;
    # an explicit tax amount is a fixed cost.
    tax_pct = 0
    tax_fixed = tax
    if inputs.tax_minor is None and inputs.tax_rate_bps is not None:
        tax_pct = inputs.tax_rate_bps
        tax_fixed = 0
    denominator_bps = 10000 - mkt_pct - pay_pct - tax_pct
    if denominator_bps <= 0:
        return None
    fixed = (
        inputs.product_cost_minor
        + inputs.shipping_minor
        + inputs.fulfilment_minor
        + inputs.packaging_minor
        + tax_fixed
        + inputs.advertising_minor
        + inputs.return_allowance_minor
        + (inputs.marketplace_fee_flat_minor or 0 if inputs.marketplace_fee_minor is None else 0)
        + (inputs.payment_fee_flat_minor or 0 if inputs.payment_fee_minor is None else 0)
    )
    # When fees were supplied as explicit amounts, they are fixed
    # costs too and belong in the fixed part.
    if inputs.marketplace_fee_minor is not None:
        fixed += marketplace_fee
    if inputs.payment_fee_minor is not None:
        fixed += payment_fee
    value = (Decimal(fixed) * Decimal(10000) / Decimal(denominator_bps)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    result = int(value)
    # Rounding half up can land one minor unit below break-even when
    # the exact value is fractional, so verify and step up if needed.
    while _net_at_price(inputs, result, mkt_pct, pay_pct) < 0:
        result += 1
    return result


def _net_at_price(inputs: ProfitInputs, price: int, mkt_pct: int, pay_pct: int) -> int:
    mkt_fee = (
        inputs.marketplace_fee_minor
        if inputs.marketplace_fee_minor is not None
        else _percent_fee(price, mkt_pct, inputs.marketplace_fee_flat_minor or 0)
    )
    pay_fee = (
        inputs.payment_fee_minor
        if inputs.payment_fee_minor is not None
        else _percent_fee(price, pay_pct, inputs.payment_fee_flat_minor or 0)
    )
    if inputs.tax_minor is not None:
        tax = inputs.tax_minor
    elif inputs.tax_rate_bps is not None:
        tax = int(
            (Decimal(price) * Decimal(inputs.tax_rate_bps) / Decimal(10000)).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
        )
    else:
        tax = 0
    return (
        price
        - inputs.product_cost_minor
        - mkt_fee
        - pay_fee
        - inputs.shipping_minor
        - inputs.fulfilment_minor
        - inputs.packaging_minor
        - tax
        - inputs.advertising_minor
        - inputs.return_allowance_minor
    )


def convert_currency(amount_minor: int, rate: Decimal) -> int:
    """Convert a minor-unit amount at a stored rate, half up."""
    if rate <= 0:
        raise ValueError("Exchange rate must be positive.")
    return int((Decimal(amount_minor) * rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def round_up_minor(value: Decimal) -> int:
    return int(math.ceil(value))
