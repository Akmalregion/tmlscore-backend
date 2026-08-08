"""Unit tests for the budget module's pure helpers.

``budget_status`` and ``budget_display_name`` are deterministic and free of
database access, so they are tested directly like the credit-score engine.
"""

from datetime import datetime
from decimal import Decimal

from app.models.budget import Budget
from app.services.budget_service import (
    budget_display_name,
    budget_status,
    month_start,
)

D = Decimal


def test_budget_status_below_threshold_is_ok():
    assert budget_status(D("50"), 80) == "ok"
    assert budget_status(D("79"), 80) == "ok"


def test_budget_status_at_threshold_is_approaching():
    assert budget_status(D("80"), 80) == "approaching"
    assert budget_status(D("99"), 80) == "approaching"


def test_budget_status_over_limit_is_exceeded():
    assert budget_status(D("100"), 80) == "exceeded"
    assert budget_status(D("250"), 80) == "exceeded"


def test_budget_status_respects_custom_threshold():
    # A 60% utilisation is "approaching" when the threshold is 50%.
    assert budget_status(D("60"), 50) == "approaching"
    assert budget_status(D("60"), 70) == "ok"


def test_month_start_is_first_day_midnight():
    start = month_start(datetime(2026, 8, 15, 14, 30, 5))
    assert start.year == 2026
    assert start.month == 8
    assert start.day == 1
    assert (start.hour, start.minute, start.second) == (0, 0, 0)


def _budget(name=None, category_name=None):
    budget = Budget(name=name, monthly_limit=Decimal("1000000"))
    return budget_display_name(budget, category_name)


def test_display_name_prefers_explicit_name():
    assert _budget(name="Oziq-ovqat", category_name="Food") == "Oziq-ovqat"


def test_display_name_falls_back_to_category():
    assert _budget(name=None, category_name="Food") == "Food"


def test_display_name_overall_budget_default():
    assert _budget(name=None, category_name=None) == "Umumiy byudjet"
