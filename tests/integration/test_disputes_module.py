"""End-to-end tests for the /disputes module (require live PostgreSQL).

Covers submission of a new dispute (201 + OPEN status), payload validation
(unknown type -> 422, blank description -> 422), listing the user's own
disputes, status filtering (invalid -> 400) and — most importantly — ownership
isolation: a user can never see another user's disputes.
"""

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
    return f"dispute.{uuid.uuid4().hex[:12]}@test.io"


def _register(client, email=None):
    email = email or _unique_email()
    payload = {
        "first_name": "Dispute",
        "last_name": "Owner",
        "email": email,
        "phone": "+998901234567",
        "birth_date": "1995-05-10",
        "passport_number": f"DP{uuid.uuid4().hex[:8].upper()}",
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


def test_requires_auth(client):
    resp = client.get("/disputes")
    assert resp.status_code in (401, 403)


def test_create_and_list_dispute(client):
    email = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    me = client.get("/users/me", headers=headers)
    assert me.status_code == 200, me.text

    created = client.post(
        "/disputes",
        headers=headers,
        json={
            "type": "incorrect_transaction",
            "description": "Tranzaksiya noto'g'ri: summa ikki marta kiritilgan.",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "OPEN"
    assert body["type"] == "incorrect_transaction"
    assert body["user_id"] == me.json()["id"]

    listing = client.get("/disputes", headers=headers)
    assert listing.status_code == 200, listing.text
    data = listing.json()
    assert data["total"] == 1
    assert data["items"][0]["id"] == body["id"]


def test_invalid_type_rejected(client):
    email = _register(client)
    token = _login(client, email)
    resp = client.post(
        "/disputes",
        headers=_headers(token),
        json={"type": "bogus_type", "description": "nope"},
    )
    assert resp.status_code == 422


def test_blank_description_rejected(client):
    email = _register(client)
    token = _login(client, email)
    resp = client.post(
        "/disputes",
        headers=_headers(token),
        json={"type": "other", "description": ""},
    )
    assert resp.status_code == 422


def test_status_filter_valid_and_invalid(client):
    email = _register(client)
    token = _login(client, email)
    headers = _headers(token)
    client.post(
        "/disputes",
        headers=headers,
        json={"type": "incorrect_debt", "description": "Qarz summasi noto'g'ri."},
    )

    bad = client.get("/disputes", headers=headers, params={"status": "CLOSED"})
    assert bad.status_code == 400

    open_ = client.get("/disputes", headers=headers, params={"status": "OPEN"})
    assert open_.json()["total"] == 1

    resolved = client.get("/disputes", headers=headers, params={"status": "RESOLVED"})
    assert resolved.json()["total"] == 0


def test_ownership_isolation(client):
    email_a = _register(client)
    token_a = _login(client, email_a)
    client.post(
        "/disputes",
        headers=_headers(token_a),
        json={"type": "unauthorized_activity", "description": "Men kirmagan qurilma."},
    )

    email_b = _register(client)
    token_b = _login(client, email_b)
    listing = client.get("/disputes", headers=_headers(token_b))
    assert listing.status_code == 200
    assert listing.json()["total"] == 0
