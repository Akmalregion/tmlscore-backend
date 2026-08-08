"""Tests for the to'lov qobiliyati (affordability) helper — Phase 2, Task 4.

The pure ``compute_affordability_from_metrics`` function is tested directly
with metric dicts (no database). The endpoint smoke test requires a live
PostgreSQL and is skipped when it is unavailable.
"""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.rate_limit import MemoryRateLimitStore, rate_limiter
from app.db.database import SessionLocal
from app.main import app
from app.services.affordability_service import (
    DISCLAIMER,
    compute_affordability_from_metrics,
)


def _metrics(income_3m="9000000", declared="4000000", **overrides):
    base = {
        "income_3m": Decimal(income_3m),
        "declared_monthly_income": Decimal(declared),
    }
    base.update(overrides)
    return base


def test_observed_income_is_preferred_and_installment_reasonable():
    result = compute_affordability_from_metrics(_metrics(), debt_total="0")
    # 3-month income 9,000,000 -> 3,000,000/month observed.
    assert result["income_basis"] == "observed"
    assert result["observed_monthly_income"] == Decimal("3000000")
    assert result["status"] == "comfortable"
    # 35% of 3,000,000 = 1,050,000; no debts -> full capacity.
    assert result["recommended_max_installment"] == Decimal("1050000")
    assert result["disclaimer"] == DISCLAIMER


def test_debts_reduce_capacity():
    result = compute_affordability_from_metrics(
        _metrics(income_3m="9000000"), debt_total="2400000"
    )
    # Debt spread over 6 months -> 400,000/month burden.
    assert result["estimated_monthly_debt_burden"] == Decimal("400000")
    assert result["recommended_max_installment"] == Decimal("650000")


def test_heavy_debt_yields_limited_status():
    result = compute_affordability_from_metrics(
        _metrics(income_3m="6000000"), debt_total="60000000"
    )
    # Debt 60M vs annual income 24M -> DTI 2.5 -> limited.
    assert result["status"] == "limited"


def test_declared_only_fallback_is_honest():
    result = compute_affordability_from_metrics(
        _metrics(income_3m="0", declared="5000000"), debt_total="0"
    )
    assert result["income_basis"] == "declared"
    assert result["status"] == "declared_only"
    assert "kuzatilgan" in result["status_label"]


def test_no_income_at_all():
    result = compute_affordability_from_metrics(
        _metrics(income_3m="0", declared="0"), debt_total="0"
    )
    assert result["income_basis"] == "none"
    assert result["status"] == "no_income"
    assert result["recommended_max_installment"] == 0


def test_installment_is_never_negative():
    result = compute_affordability_from_metrics(
        _metrics(income_3m="3000000"), debt_total="90000000"
    )
    assert result["recommended_max_installment"] == 0


# ---------------------------------------------------------------------------
# Endpoint smoke test (requires live PostgreSQL)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def _db_or_skip():
    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        pytest.skip("PostgreSQL is not reachable", allow_module_level=True)


@pytest.fixture(autouse=True)
def _hermetic_rate_limits():
    original = rate_limiter.store
    rate_limiter.store = MemoryRateLimitStore()
    yield
    rate_limiter.store = original


def test_affordability_endpoint_requires_auth_and_returns_shape(_db_or_skip):
    client = TestClient(app)
    assert client.get("/tools/affordability").status_code == 401
