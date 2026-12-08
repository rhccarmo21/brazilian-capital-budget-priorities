"""Fiscal classification and monetary validation."""

import re
from decimal import Decimal, InvalidOperation

CENT = Decimal("0.01")

EXTERNAL_TOTAL = "Despesas Exceto Intraorçamentárias"
INTERNAL_TOTAL = "Despesas Intraorçamentárias"

STAGES = {
    "Despesas Empenhadas": "committed",
    "Despesas Liquidadas": "liquidated",
    "Despesas Pagas": "paid",
    "Inscrição de Restos a Pagar Não Processados": "unprocessed_payables",
    "Inscrição de Restos a Pagar Processados": "processed_payables",
}


def money(value):
    """Convert exact source values without binary float rounding."""
    if isinstance(value, (bool, float)) or value is None:
        raise ValueError("Invalid monetary representation")

    try:
        amount = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Invalid monetary value") from exc

    if not amount.is_finite():
        raise ValueError("Non-finite monetary value")

    if amount != amount.quantize(CENT):
        raise ValueError("Unexpected monetary precision")

    return amount.quantize(CENT)


def classify_account(label):
    """Classify observed account-label patterns."""

    label = label.strip()

    if label == EXTERNAL_TOTAL:
        return "external_total", None, None

    if label == INTERNAL_TOTAL:
        return "internal_total", None, None

    match = re.fullmatch(r"(\d{2})\.(\d{3})\s*-\s*.+", label)

    if match:
        return "subfunction", match[1], match[2]

    match = re.fullmatch(
        r"FU(\d{2})\s*-\s*Demais Subfunções",
        label,
    )

    if match:
        return "other_subfunctions", match[1], None

    match = re.fullmatch(r"(\d{2})\s*-\s*.+", label)

    if match:
        return "function", match[1], None

    return "unknown", None, None


def reconcile(total, parts):
    """Return exact monetary reconciliation information."""

    subtotal = sum(parts, Decimal("0.00"))
    difference = subtotal - total

    return {
        "reported_total": total,
        "calculated_total": subtotal,
        "difference": difference,
        "exact_match": difference == 0,
    }


def per_capita(amount, population):
    if not isinstance(population, int) or isinstance(population, bool):
        raise ValueError("Population must be an integer")

    if population <= 0:
        raise ValueError("Population must be positive")

    return (amount / Decimal(population)).quantize(CENT)


def percentage(amount, total):
    if total <= 0:
        raise ValueError("Total must be positive")

    return (amount / total * Decimal(100)).quantize(Decimal("0.0001"))
