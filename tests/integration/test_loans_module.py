"""End-to-end tests for the /loans/eligibility (Approval Odds) endpoint."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.rate_limit import MemoryRateLimitStore, rate_limiter
from app.db.database import SessionLocal
from app.main import app

PASSWORD = "SecurePass123!"
GRADES = {"high", "medium", "low"}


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
    return f"loan.{uuid.uuid4().hex[:12]}@test.io"


def _register(client, email=None):
    email = email or _unique_email()
    resp = client.post(
        "/auth/register",
        json={
            "first_name": "Kredit",
            "last_name": "Test",
            "email": email,
            "phone": "+998901234567",
            "birth_date": "1995-05-10",
            "passport_number": f"LN{uuid.uuid4().hex[:8].upper()}",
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


def test_eligibility_requires_auth(client):
    assert client.get("/loans/eligibility").status_code == 401


def test_eligibility_for_fresh_user(client):
    email = _register(client)
    token = _login(client, email)
    resp = client.get("/loans/eligibility", headers=_headers(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["score"] is None
    assert isinstance(body["probability"], int)
    assert 0 <= body["probability"] <= 100
    assert body["grade"] in GRADES
    assert len(body["factors"]) == 4
    keys = {f["key"] for f in body["factors"]}
    assert keys == {"score_level", "debt_to_income", "income_level", "data_depth"}
    assert body["reasons"]
    assert body["next_steps"]


def test_eligibility_uses_latest_score(client):
    email = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    recalc = client.post("/credit-scores/recalculate", headers=headers)
    assert recalc.status_code == 201, recalc.text

    resp = client.get("/loans/eligibility", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert isinstance(body["score"], int)
    assert body["score"] == recalc.json()["score"]
    assert body["risk_level"] in {"low", "medium", "high", "very_high"}
    assert body["monthly_income"] == "5000000"


def test_eligibility_is_deterministic(client):
    email = _register(client)
    token = _login(client, email)
    headers = _headers(token)
    first = client.get("/loans/eligibility", headers=headers).json()
    second = client.get("/loans/eligibility", headers=headers).json()
    assert first["probability"] == second["probability"]
    assert first["factors"] == second["factors"]
