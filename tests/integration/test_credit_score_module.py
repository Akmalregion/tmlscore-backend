"""End-to-end tests for the Step 7 credit score module (require live PostgreSQL).

These tests exercise /credit-scores: recalculation of a 300-850 score snapshot
with risk level and explanation, latest-snapshot lookup, paginated history,
authentication and ownership isolation. They use an in-memory rate-limit store
and skip when PostgreSQL is not reachable.
"""

import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.rate_limit import MemoryRateLimitStore, rate_limiter
from app.db.database import SessionLocal
from app.main import app
from app.services.credit_score_service import FACTOR_ORDER

PASSWORD = "SecurePass123!"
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
    return f"score.{uuid.uuid4().hex[:12]}@test.io"


def _user_payload(email: str) -> dict:
    return {
        "first_name": "Score",
        "last_name": "Engine",
        "email": email,
        "phone": "+998901234567",
        "birth_date": "1995-05-10",
        "passport_number": f"SC{uuid.uuid4().hex[:8].upper()}",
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

# ---------------------------------------------------------------------------
# Recalculate & latest snapshot
# ---------------------------------------------------------------------------


def test_recalculate_creates_score_snapshot(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    _add_transaction(client, token, 5_000_000, "income")
    _add_transaction(client, token, 4_500_000, "income")
    _add_transaction(client, token, 1_000_000, "expense")

    resp = client.post("/credit-scores/recalculate", headers=headers)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert 300 <= body["score"] <= 850
    assert body["risk_level"] in RISK_LEVELS
    assert body["model_version"] == "rule-v1"
    assert body["score_date"] == datetime.now().date().isoformat()
    assert body["calculated_at"] is not None
    assert isinstance(body["explanation_points"], list)
    assert body["explanation_points"]
    assert body["explanation"]
    assert body["id"] > 0


def test_get_me_404_before_any_recalculation(client):
    email, _ = _register(client)
    token = _login(client, email)
    resp = client.get("/credit-scores/me", headers=_headers(token))
    assert resp.status_code == 404
    assert "recalculate" in resp.json()["detail"]


def test_recalculate_appends_history_and_latest_wins(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    first = client.post("/credit-scores/recalculate", headers=headers).json()
    second = client.post("/credit-scores/recalculate", headers=headers).json()
    assert second["id"] > first["id"]

    me = client.get("/credit-scores/me", headers=headers).json()
    assert me["id"] == second["id"]
    assert me["score"] == second["score"]


def test_history_pagination_newest_first(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    ids = []
    for _ in range(3):
        ids.append(
            client.post("/credit-scores/recalculate", headers=headers).json()["id"]
        )

    page = client.get(
        "/credit-scores/history", headers=headers, params={"limit": 2, "skip": 1}
    ).json()
    assert page["total"] == 3
    items = page["items"]
    assert len(items) == 2
    assert [item["id"] for item in items] == [ids[1], ids[0]]


def test_score_improves_with_transaction_history(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    base_score = client.post(
        "/credit-scores/recalculate", headers=headers
    ).json()["score"]

    # Three months of solid income with disciplined spending.
    for months_back in (2, 1, 0):
        when = _months_back(months_back)
        _add_transaction(client, token, 5_000_000, "income", when)
        _add_transaction(client, token, 2_000_000, "expense", when)

    improved = client.post(
        "/credit-scores/recalculate", headers=headers
    ).json()
    assert improved["score"] > base_score
    assert improved["risk_level"] in RISK_LEVELS


# ---------------------------------------------------------------------------
# Score factors & what-if simulator
# ---------------------------------------------------------------------------


def test_score_factors_endpoint(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    for months_back in (2, 1, 0):
        when = _months_back(months_back)
        _add_transaction(client, token, 5_000_000, "income", when)
        _add_transaction(client, token, 2_000_000, "expense", when)

    score = client.post(
        "/credit-scores/recalculate", headers=headers
    ).json()["score"]

    resp = client.get("/credit-scores/factors", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["score"] == score
    assert body["risk_level"] in RISK_LEVELS
    assert len(body["factors"]) == len(FACTOR_ORDER)
    assert [f["key"] for f in body["factors"]] == list(FACTOR_ORDER)
    for f in body["factors"]:
        assert f["label"]
        assert f["description"]
        assert f["tip"]
        assert 0 <= f["subscore"] <= 100
        assert f["status"] in {"ideal", "good", "fair", "poor"}
        assert 0 <= f["target_subscore"] <= 100
        # Real score gain if this factor reaches its target: non-negative
        # and never bigger than the whole 300-850 spread.
        assert 0 <= f["improvement_potential"] <= 100
        assert f["points_contribution"] >= 0

    # Factor contributions reconstruct the current score (like the unit
    # tests for build_factor_breakdown do end-to-end through the API).
    total_contribution = sum(
        f["points_contribution"] for f in body["factors"]
    )
    assert abs(total_contribution - (body["score"] - 300)) <= 6


def test_simulate_endpoint_improves_overspending(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    # Two months of overspending.
    for months_back in (1, 0):
        when = _months_back(months_back)
        _add_transaction(client, token, 5_000_000, "income", when)
        _add_transaction(client, token, 7_000_000, "expense", when)

    client.post("/credit-scores/recalculate", headers=headers)

    baseline = client.get("/credit-scores/simulate", headers=headers).json()
    assert baseline["current_score"] == baseline["simulated_score"]
    assert baseline["estimated_change"] == 0

    improved = client.get(
        "/credit-scores/simulate",
        headers=headers,
        params={"expense_change_pct": -30, "history_months": 3},
    ).json()
    assert improved["simulated_score"] > improved["current_score"]
    assert improved["estimated_change"] == (
        improved["simulated_score"] - improved["current_score"]
    )
    assert len(improved["factors"]) == len(FACTOR_ORDER)
    payment = next(
        f for f in improved["factors"] if f["key"] == "payment_discipline"
    )
    assert payment["delta"] > 0
    assert payment["label"]


# ---------------------------------------------------------------------------
# Auth & ownership
# ---------------------------------------------------------------------------


def test_credit_scores_require_auth(client):
    resp = client.post("/credit-scores/recalculate")
    assert resp.status_code == 401
    resp = client.get("/credit-scores/me")
    assert resp.status_code == 401
    resp = client.get("/credit-scores/history")
    assert resp.status_code == 401
    resp = client.get("/credit-scores/factors")
    assert resp.status_code == 401
    resp = client.get("/credit-scores/simulate")
    assert resp.status_code == 401


def test_credit_scores_are_ownership_scoped(client):
    email1, _ = _register(client)
    token1 = _login(client, email1)
    client.post("/credit-scores/recalculate", headers=_headers(token1))

    email2, _ = _register(client)
    token2 = _login(client, email2)

    me = client.get("/credit-scores/me", headers=_headers(token2))
    assert me.status_code == 404

    history = client.get("/credit-scores/history", headers=_headers(token2)).json()
    assert history["total"] == 0
    assert history["items"] == []


def _add_transaction(client, token, amount, transaction_type, transaction_date=None):
    payload = {"amount": amount, "transaction_type": transaction_type}
    if transaction_date is not None:
        payload["transaction_date"] = transaction_date.isoformat()
    resp = client.post("/transactions", headers=_headers(token), json=payload)
    assert resp.status_code == 201, resp.text


# ---------------------------------------------------------------------------
# Score-change alerts (P0 #4)
# ---------------------------------------------------------------------------


def test_recalculate_unchanged_data_fires_no_alert(client):
    """A recalc without a meaningful change stays quiet (no noise alerts)."""
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    first = client.post("/credit-scores/recalculate", headers=headers)
    assert first.status_code == 201, first.text
    second = client.post("/credit-scores/recalculate", headers=headers)
    assert second.status_code == 201, second.text
    assert second.json()["score"] == first.json()["score"]

    notifications = client.get("/users/me/notifications", headers=headers).json()
    score_alerts = [n for n in notifications["items"] if n["type"] == "score"]
    assert score_alerts == []


def test_recalculate_after_data_change_can_fire_alert(client):
    """Adding transactions changes the score; a big enough move raises an
    alert via the notification stream (respecting preferences)."""
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    before = client.post("/credit-scores/recalculate", headers=headers).json()["score"]
    # Create several months of history to move the score meaningfully.
    for months in range(4, -1, -1):
        _add_transaction(client, token, 2_000_000, "income", _months_back(months))
        _add_transaction(client, token, 800_000, "expense", _months_back(months))
    after = client.post("/credit-scores/recalculate", headers=headers).json()["score"]

    if abs(after - before) < 5:
        pytest.skip("score did not move enough to trigger an alert")

    notifications = client.get("/users/me/notifications", headers=headers).json()
    score_alerts = [n for n in notifications["items"] if n["type"] == "score"]
    assert len(score_alerts) == 1
    body = score_alerts[0]["body"]
    assert str(before) in body and str(after) in body
