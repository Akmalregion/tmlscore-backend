"""End-to-end tests for the /financial-health report (require live PostgreSQL).

Covers authentication, the empty-user shape, an honest "improves once data
arrives" transition and the lang parameter validation.
"""

import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.rate_limit import MemoryRateLimitStore, rate_limiter
from app.db.database import SessionLocal
from app.main import app

PASSWORD = "SecurePass123!"


@pytest.fixture(scope="session", autouse=True)
def _require_db():
    """Skip the whole module when PostgreSQL is unavailable."""
    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - the point is to detect DB absence
        pytest.skip("PostgreSQL is not reachable", allow_module_level=True)


@pytest.fixture(autouse=True)
def _hermetic_rate_limits():
    """Fresh in-memory rate-limit store for every test (no Redis needed)."""
    original = rate_limiter.store
    rate_limiter.store = MemoryRateLimitStore()
    yield
    rate_limiter.store = original


@pytest.fixture()
def client():
    return TestClient(app)


def _unique_email() -> str:
    return f"health.{uuid.uuid4().hex[:12]}@test.io"


def _user_payload(email: str) -> dict:
    return {
        "first_name": "Health",
        "last_name": "Check",
        "email": email,
        "phone": "+998901234567",
        "birth_date": "1995-05-10",
        "passport_number": f"FH{uuid.uuid4().hex[:8].upper()}",
        "monthly_income": 5_000_000,
        "employment_status": "employed",
        "password": PASSWORD,
    }


def _register(client) -> dict:
    email = _unique_email()
    resp = client.post("/auth/register", json=_user_payload(email))
    assert resp.status_code == 201, resp.text
    login = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _months_back(months: int) -> datetime:
    """Return a datetime on the 15th of the month ``months`` months ago.

    The current month (``months == 0``) is capped at today so the integration
    tests never write future-dated transactions into the live database — those
    would sort above newly added transactions and scramble the "recent
    transactions" list in the UI.
    """
    now = datetime.now()
    index = now.month - 1 - months
    year = now.year + index // 12
    month = index % 12 + 1
    day = min(now.day, 15) if months == 0 else 15
    return now.replace(
        year=year, month=month, day=day, hour=12, minute=0, second=0, microsecond=0
    )


def _add_transaction(client, headers, amount, transaction_type, when):
    payload = {
        "amount": amount,
        "transaction_type": transaction_type,
        "transaction_date": when.isoformat(),
    }
    resp = client.post("/transactions", headers=headers, json=payload)
    assert resp.status_code == 201, resp.text


def test_requires_auth(client):
    resp = client.get("/financial-health")
    assert resp.status_code == 401


def test_empty_user_report_shape(client):
    headers = _register(client)
    resp = client.get("/financial-health", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["lang"] == "uz"
    assert data["overall"]["status"] in ("good", "attention", "weak")
    assert 0 <= data["overall"]["score"] <= 100
    assert data["overall"]["summary"]
    assert {p["key"] for p in data["pillars"]} == {
        "liquidity",
        "leverage",
        "savings_discipline",
        "score_standing",
        "data_quality",
    }
    assert all(p["tip"] and p["link"] for p in data["pillars"])


def test_health_improves_after_transactions(client):
    headers = _register(client)
    before = client.get("/financial-health", headers=headers).json()
    before_liquidity = next(p for p in before["pillars"] if p["key"] == "liquidity")
    assert before_liquidity["status"] in ("attention", "weak")

    # Three months of solid income with disciplined spending.
    for months_back in (2, 1, 0):
        when = _months_back(months_back)
        _add_transaction(client, headers, 10_000_000, "income", when)
        _add_transaction(client, headers, 4_000_000, "expense", when)

    after = client.get("/financial-health", headers=headers).json()
    after_liquidity = next(p for p in after["pillars"] if p["key"] == "liquidity")
    assert after_liquidity["status"] == "good"
    after_data = next(p for p in after["pillars"] if p["key"] == "data_quality")
    assert after_data["status"] in ("good", "attention")
    assert after["overall"]["score"] > before["overall"]["score"]


def test_lang_validation(client):
    headers = _register(client)
    bad = client.get("/financial-health", headers=headers, params={"lang": "fr"})
    assert bad.status_code == 422
    ru = client.get("/financial-health", headers=headers, params={"lang": "ru"})
    assert ru.status_code == 200
    assert ru.json()["lang"] == "ru"
