"""End-to-end tests for the /net-worth endpoint (require a live PostgreSQL).

The net-worth snapshot must be auth-protected, ownership-scoped and reflect
the user's transactions and debts.
"""

import uuid
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.rate_limit import MemoryRateLimitStore, rate_limiter
from app.db.database import SessionLocal
from app.main import app

PASSWORD = "SecurePass123!"


@pytest.fixture(scope="session", autouse=True)
def _require_db():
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


@pytest.fixture()
def client():
    return TestClient(app)


def _unique_email() -> str:
    return f"nw.{uuid.uuid4().hex[:12]}@test.io"


def _register(client, email=None):
    email = email or _unique_email()
    resp = client.post(
        "/auth/register",
        json={
            "first_name": "Net",
            "last_name": "Worth",
            "email": email,
            "phone": "+998901234567",
            "birth_date": "1995-05-10",
            "passport_number": f"NW{uuid.uuid4().hex[:8].upper()}",
            "monthly_income": 5_000_000,
            "employment_status": "employed",
            "password": PASSWORD,
        },
    )
    assert resp.status_code == 201, resp.text
    return email


def _login(client, email) -> str:
    resp = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_net_worth_requires_auth(client):
    assert client.get("/net-worth").status_code == 401


def test_net_worth_fresh_user_is_zero(client):
    email = _register(client)
    token = _login(client, email)
    resp = client.get("/net-worth", headers=_headers(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total_assets"] == "0"
    assert body["total_liabilities"] == "0"
    assert body["net_worth"] == "0"


def test_net_worth_reflects_transactions_and_debts(client):
    email = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    tx = client.post(
        "/transactions",
        headers=headers,
        json={
            "amount": "10000000",
            "transaction_type": "income",
            "merchant_name": "Salary",
        },
    )
    assert tx.status_code == 201, tx.text

    debt = client.post(
        "/debts",
        headers=headers,
        json={
            "direction": "borrowed",
            "counterparty": "Bank",
            "amount": "3000000",
        },
    )
    assert debt.status_code == 201, debt.text

    resp = client.get("/net-worth", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert Decimal(body["total_assets"]) == Decimal("10000000")
    assert Decimal(body["total_liabilities"]) == Decimal("3000000")
    assert Decimal(body["net_worth"]) == Decimal("7000000")
