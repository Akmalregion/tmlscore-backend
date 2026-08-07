"""End-to-end tests for the Step 8 recommendation module (require live PostgreSQL).

These tests exercise /recommendations: regeneration of personalized advice
with score forecasts, listing (with filters and applied-archiving), reading and
updating one recommendation, in-app notifications, authentication and ownership
isolation. They use an in-memory rate-limit store and skip when PostgreSQL is
not reachable.
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.rate_limit import MemoryRateLimitStore, rate_limiter
from app.db.database import SessionLocal
from app.main import app

PASSWORD = "SecurePass123!"
TYPES = {"savings", "spending", "debt", "income", "data"}
PRIORITIES = {"high", "medium", "low"}
RISK_LEVELS = {"low", "medium", "high", "very_high"}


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
    return f"rec.{uuid.uuid4().hex[:12]}@test.io"


def _user_payload(email: str) -> dict:
    return {
        "first_name": "Rec",
        "last_name": "Engine",
        "email": email,
        "phone": "+998901234567",
        "birth_date": "1995-05-10",
        "passport_number": f"RC{uuid.uuid4().hex[:8].upper()}",
        "monthly_income": 5_000_000,
        "employment_status": "employed",
        "password": PASSWORD,
    }


def _register(client, email=None):
    email = email or _unique_email()
    resp = client.post("/auth/register", json=_user_payload(email))
    assert resp.status_code == 201, resp.text
    return email, resp.json()


def _login(client, email: str) -> str:
    resp = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _generate(client, headers) -> dict:
    resp = client.post("/recommendations/generate", headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# Generate & notifications
# ---------------------------------------------------------------------------


def test_generate_creates_recommendations_and_notifications(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    data = _generate(client, headers)
    assert 300 <= data["score"] <= 850
    assert data["risk_level"] in RISK_LEVELS
    assert data["total"] >= 1
    for item in data["items"]:
        assert item["title"]
        assert item["description"]
        assert item["recommendation_type"] in TYPES
        assert item["priority"] in PRIORITIES
        assert item["estimated_score_improvement"] >= 0
        assert item["is_read"] is False
        assert item["is_applied"] is False

    notifications = client.get("/users/me/notifications", headers=headers).json()
    assert notifications["total"] >= data["total"]
    assert all(n["type"] == "recommendation" for n in notifications["items"])


def test_generate_replaces_open_recommendations(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    first = _generate(client, headers)
    second = _generate(client, headers)
    assert second["total"] >= 1

    listing = client.get("/recommendations", headers=headers).json()
    assert listing["total"] == second["total"]
    # The list contains only rows from the second generation (fresh ids).
    second_ids = {item["id"] for item in second["items"]}
    assert {item["id"] for item in listing["items"]} == second_ids
    assert all(item["id"] not in second_ids for item in first["items"])

def test_applied_recommendations_are_archived(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    items = _generate(client, headers)["items"]
    rec_id = items[0]["id"]

    patched = client.patch(
        f"/recommendations/{rec_id}", headers=headers, json={"is_applied": True}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["is_applied"] is True

    # Default listing excludes applied items.
    listing = client.get("/recommendations", headers=headers).json()
    assert all(item["id"] != rec_id for item in listing["items"])

    # include_applied brings it back.
    all_items = client.get(
        "/recommendations", headers=headers, params={"include_applied": True}
    ).json()
    assert any(item["id"] == rec_id for item in all_items["items"])


def test_read_one_and_mark_read(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    rec_id = _generate(client, headers)["items"][0]["id"]

    one = client.get(f"/recommendations/{rec_id}", headers=headers)
    assert one.status_code == 200, one.text
    assert one.json()["id"] == rec_id

    marked = client.patch(
        f"/recommendations/{rec_id}", headers=headers, json={"is_read": True}
    )
    assert marked.status_code == 200, marked.text
    assert marked.json()["is_read"] is True

    refreshed = client.get(f"/recommendations/{rec_id}", headers=headers).json()
    assert refreshed["is_read"] is True


def test_list_filters_by_type_and_priority(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)
    _generate(client, headers)

    only_income = client.get(
        "/recommendations", headers=headers, params={"recommendation_type": "income"}
    ).json()
    assert only_income["items"]
    assert all(
        item["recommendation_type"] == "income" for item in only_income["items"]
    )

    only_high = client.get(
        "/recommendations", headers=headers, params={"priority": "high"}
    ).json()
    assert all(item["priority"] == "high" for item in only_high["items"])


def test_score_forecast_endpoint(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    resp = client.get("/recommendations/score-forecast", headers=headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert 300 <= data["current_score"] <= 850
    assert 300 <= data["forecast_score"] <= 850
    assert data["forecast_score"] >= data["current_score"]
    assert data["estimated_improvement"] >= 0
    assert data["current_risk_level"] in RISK_LEVELS
    assert data["forecast_risk_level"] in RISK_LEVELS
    for gain in data["factor_gains"]:
        assert gain["factor"]
        assert gain["current_subscore"] >= 0
        assert gain["potential_subscore"] >= gain["current_subscore"]
        assert gain["points_gain"] >= 0


# ---------------------------------------------------------------------------
# Auth & ownership
# ---------------------------------------------------------------------------


def test_recommendations_require_auth(client):
    assert client.post("/recommendations/generate").status_code == 401
    assert client.get("/recommendations").status_code == 401
    assert client.get("/recommendations/score-forecast").status_code == 401
    assert client.get("/recommendations/1").status_code == 401
    assert client.patch("/recommendations/1", json={"is_read": True}).status_code == 401


def test_recommendations_are_ownership_scoped(client):
    email1, _ = _register(client)
    token1 = _login(client, email1)
    headers1 = _headers(token1)
    rec_id = _generate(client, headers1)["items"][0]["id"]

    email2, _ = _register(client)
    token2 = _login(client, email2)
    headers2 = _headers(token2)

    listing = client.get("/recommendations", headers=headers2).json()
    assert listing["total"] == 0
    assert listing["items"] == []

    assert client.get(f"/recommendations/{rec_id}", headers=headers2).status_code == 404
    assert (
        client.patch(
            f"/recommendations/{rec_id}", headers=headers2, json={"is_read": True}
        ).status_code
        == 404
    )

    # The owner can still see it.
    assert client.get(f"/recommendations/{rec_id}", headers=headers1).status_code == 200

