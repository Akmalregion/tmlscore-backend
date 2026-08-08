"""End-to-end tests for the /exports endpoints."""

import uuid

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
    return f"export.{uuid.uuid4().hex[:12]}@test.io"


def _register(client, email=None):
    email = email or _unique_email()
    resp = client.post(
        "/auth/register",
        json={
            "first_name": "Eksport",
            "last_name": "Test",
            "email": email,
            "phone": "+998901234567",
            "birth_date": "1995-05-10",
            "passport_number": f"EX{uuid.uuid4().hex[:8].upper()}",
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


def test_exports_require_auth(client):
    assert client.get("/exports/transactions.csv").status_code == 401
    assert client.get("/exports/score-history.csv").status_code == 401
    assert client.get("/exports/report.html").status_code == 401


def test_transactions_csv_download(client):
    email = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    categories = client.get("/categories", headers=headers).json()["items"]
    category_id = next(
        (c["id"] for c in categories if c["category_type"] == "expense")
    )
    created = client.post(
        "/transactions",
        headers=headers,
        json={
            "amount": 25000,
            "transaction_type": "expense",
            "currency": "UZS",
            "merchant_name": "Bozor, Nodir",
            "category_id": category_id,
            "source": "manual",
        },
    )
    assert created.status_code == 201, created.text

    resp = client.get("/exports/transactions.csv", headers=headers)
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]
    assert "attachment" in resp.headers["content-disposition"]
    assert resp.text.startswith("\ufeff")
    assert "Bozor, Nodir" in resp.text
    assert "kategoriya" in resp.text


def test_score_history_csv_download(client):
    email = _register(client)
    token = _login(client, email)
    headers = _headers(token)
    recalc = client.post("/credit-scores/recalculate", headers=headers)
    assert recalc.status_code == 201, recalc.text

    resp = client.get("/exports/score-history.csv", headers=headers)
    assert resp.status_code == 200
    assert resp.text.startswith("\ufeff")
    assert "ball" in resp.text
    assert str(recalc.json()["score"]) in resp.text


def test_report_html_renders(client):
    email = _register(client)
    token = _login(client, email)
    headers = _headers(token)
    recalc = client.post("/credit-scores/recalculate", headers=headers)
    assert recalc.status_code == 201, recalc.text

    resp = client.get("/exports/report.html", headers=headers)
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert "TMLScore" in resp.text
    assert "Kredit hisoboti" in resp.text
