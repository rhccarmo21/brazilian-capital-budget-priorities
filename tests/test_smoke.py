"""Basic package import test."""

from importlib import import_module


def test_package_import():
    """Verify that the project package can be imported."""
    module = import_module("brazilian_capital_budget_priorities")
    assert module.__name__ == "brazilian_capital_budget_priorities"
