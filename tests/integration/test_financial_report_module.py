"""End-to-end tests for the /financial-report endpoint (require live PostgreSQL).

Covers authentication, the consolidated report shape for a fresh user, the
shape for a user with transactions + a computed score, the language switch,
and ownership scoping (the report only ever reflects the authenticated user's
own data).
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

REPORT_KEYS = (
    "generated_at",
    "lang",
    "disclaimer",
    "profile",
    "cashflow",
    "savings",
    "debt",
    "score",
    "health",
    "recommendations",
    "financing_readiness",
    "ml",
    "data_sources",
)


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
    return f"report.{uuid.uuid4().hex[:12]}@test.io"


def _register(client, email=None):
    email = email or _unique_email()
    payload = {
        "first_name": "Report",
        "last_name": "Owner",
        "email": email,
        "phone": "+998901234567",
        "birth_date": "1995-05-10",
        "passport_number": f"RP{uuid.uuid4().hex[:8].upper()}",
        "monthly_income": 5_000_000,
        "employment_status": "employed",
        "password": PASSWORD,
    }
    resp = client.post("/auth/register", json=payload)
    assert resp.status_code == 201, resp.text
    return email


def _login(client, email: str) -> str:
    resp = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _months_back(months: int) -> datetime:
    """A safe past date (never future) for transaction seeding."""
    now = datetime.now()
    index = now.month - 1 - months
    year = now.year + index // 12
    month = index % 12 + 1
    return now.replace(year=year, month=month, day=min(now.day, 28), hour=12)


def _add_transaction(client, token, amount, transaction_type, when):
    resp = client.post(
        "/transactions",
        headers=_headers(token),
        json={
            "amount": amount,
            "transaction_type": transaction_type,
            "transaction_date": when.isoformat(),
        },
    )
    assert resp.status_code == 201, resp.text


def test_requires_auth(client):
    resp = client.get("/financial-report")
    assert resp.status_code in (401, 403)


def test_report_shape_for_fresh_user(client):
    email = _register(client)
    token = _login(client, email)
    resp = client.get("/financial-report", headers=_headers(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    for key in REPORT_KEYS:
        assert key in body, key
    assert body["score"]["present"] is False
    assert body["ml"]["present"] is False
    assert body["financing_readiness"]["is_estimate"] is True
    assert body["data_sources"]["score"] == "MODEL_DERIVED"
    assert body["data_sources"]["cashflow"] == "CALCULATED"
    assert body["data_sources"]["profile"] == "USER_PROVIDED"


def test_report_with_data_and_score(client):
    email = _register(client)
    token = _login(client, email)
    headers = _headers(token)
    # Three months of solid income with disciplined spending.
    for months_back in (2, 1, 0):
        when = _months_back(months_back)
        _add_transaction(client, token, 5_000_000, "income", when)
        _add_transaction(client, token, 2_000_000, "expense", when)

    recalc = client.post("/credit-scores/recalculate", headers=headers)
    assert recalc.status_code == 201, recalc.text

    resp = client.get("/financial-report", headers=_headers(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["score"]["present"] is True
    assert body["score"]["score"] == recalc.json()["score"]
    assert body["cashflow"]["txn_count"] == 6
    # Money values arrive as numeric strings (pydantic v2 serializes Decimal
    # as strings app-wide; the frontend's fmtMoney coerces with Number()).
    assert float(body["cashflow"]["income_3m"]) > 0
    assert body["health"]["overall"]["score"] >= 0
    assert body["recommendations"]["total"] >= 0
    # change explanation exists as a dict and is honest
    assert "reason_available" in body["score"]["change"]


def test_report_language_switch(client):
    email = _register(client)
    token = _login(client, email)
    uz = client.get(
        "/financial-report", headers=_headers(token), params={"lang": "uz"}
    ).json()
    ru = client.get(
        "/financial-report", headers=_headers(token), params={"lang": "ru"}
    ).json()
    assert uz["lang"] == "uz"
    assert ru["lang"] == "ru"
    # The disclaimer must explicitly negate that this is a bureau report.
    assert "EMAS" in uz["disclaimer"]
    assert "бюро" in ru["disclaimer"]


def test_report_is_ownership_scoped(client):
    email_a = _register(client)
    token_a = _login(client, email_a)
    client.post("/credit-scores/recalculate", headers=_headers(token_a))

    email_b = _register(client)
    token_b = _login(client, email_b)
    body = client.get("/financial-report", headers=_headers(token_b)).json()
    assert body["score"]["present"] is False
    assert body["cashflow"]["txn_count"] == 0
