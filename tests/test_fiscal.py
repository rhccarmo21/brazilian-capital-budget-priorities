from decimal import Decimal

import pytest

from brazilian_capital_budget_priorities.fiscal import (
    classify_account,
    money,
    per_capita,
    percentage,
    reconcile,
)


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        (
            "Despesas Exceto Intraorçamentárias",
            ("external_total", None, None),
        ),
        (
            "Despesas Intraorçamentárias",
            ("internal_total", None, None),
        ),
        ("12 - Educação", ("function", "12", None)),
        ("10 - Saúde", ("function", "10", None)),
        (
            "12.361 - Ensino Fundamental",
            ("subfunction", "12", "361"),
        ),
        (
            "01.031 - Ação Legislativa",
            ("subfunction", "01", "031"),
        ),
        (
            "FU12 - Demais Subfunções",
            ("other_subfunctions", "12", None),
        ),
        ("Unknown account", ("unknown", None, None)),
    ],
)
def test_classification(label, expected):
    assert classify_account(label) == expected


@pytest.mark.parametrize(
    "value",
    ["NaN", "Infinity", "invalid", "1.001", None, True, 1.2],
)
def test_invalid_money(value):
    with pytest.raises(ValueError):
        money(value)


def test_exact_money():
    assert money("123456789.12") == Decimal("123456789.12")
    assert money(100) == Decimal("100.00")


def test_negative_money_preserved():
    assert money("-10.50") == Decimal("-10.50")


def test_reconciliation():
    result = reconcile(
        money("100.00"),
        [money("30.00"), money("70.00")],
    )

    assert result["exact_match"]
    assert result["difference"] == 0


def test_reconciliation_mismatch():
    result = reconcile(
        money("100.00"),
        [money("99.99")],
    )

    assert not result["exact_match"]
    assert result["difference"] == Decimal("-0.01")


def test_per_capita():
    assert per_capita(money("1000"), 3) == Decimal("333.33")


@pytest.mark.parametrize("population", [0, -1, 1.5, True])
def test_invalid_population(population):
    with pytest.raises(ValueError):
        per_capita(money("1000"), population)


def test_percentage():
    assert percentage(money("25"), money("100")) == Decimal("25.0000")


def test_invalid_percentage():
    with pytest.raises(ValueError):
        percentage(money("25"), money("0"))
