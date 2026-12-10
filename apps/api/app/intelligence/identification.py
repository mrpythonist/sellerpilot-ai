"""Product identification (v0.7).

GTINs are validated with the check digit. SKUs are normalized by
trimming and uppercasing. UPC and EAN are stored trimmed and are
treated as GTIN forms for matching. Nothing here guesses an
identifier that is not present.
"""


def normalize_sku(sku: str | None) -> str | None:
    if sku is None:
        return None
    value = sku.strip().upper()
    return value or None


def normalize_gtin(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = "".join(ch for ch in value.strip() if ch.isdigit())
    return cleaned or None


def gtin_check_digit_ok(gtin: str | None) -> bool:
    """Return True when the GTIN has a valid check digit.

    GTIN-8, GTIN-12, GTIN-13 and GTIN-14 are accepted. The check
    digit is computed over the digits before it, weighting 3 and 1
    alternately from the right.
    """
    cleaned = normalize_gtin(gtin)
    if cleaned is None or len(cleaned) not in (8, 12, 13, 14):
        return False
    digits = [int(ch) for ch in cleaned]
    check = digits[-1]
    total = 0
    for position, digit in enumerate(reversed(digits[:-1])):
        weight = 3 if position % 2 == 0 else 1
        total += digit * weight
    expected = (10 - (total % 10)) % 10
    return expected == check


def identifiers_for_product(gtin: str | None, upc: str | None, ean: str | None) -> set[str]:
    """All normalized identifier values a product is known by."""
    values = set()
    for value in (gtin, upc, ean):
        cleaned = normalize_gtin(value)
        if cleaned:
            values.add(cleaned)
    return values
