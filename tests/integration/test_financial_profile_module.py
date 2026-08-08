"""End-to-end tests for the /financial-profile endpoint (require live PostgreSQL).

Covers authentication, the consolidated snapshot shape for a fresh user, the
shape for a user with three months of transactions (income basis becomes
"observed"), the language switch, and the fact that money fields arrive as
numeric strings (pydantic v2 serializes Decimal as strings app-wide — the
frontend's fmtMoney coerces them with Number()).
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

PROFILE_KEYS = (
    "lang",
    "income",
    "expenses",
    "debt",
    "savings",
    "net_worth",
    "payment_discipline",
    "data_depth",
    "islamic_factors",
    "score",
)

INCOME_BASIS = ("observed", "declared", "none")
DTI_STATUSES = ("comfortable", "tight", "limited", "no_income")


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
    return f"profile.{uuid.uuid4().hex[:12]}@test.io"


def _register(client, email=None):
    email = email or _unique_email()
    payload = {
        "first_name": "Profile",
        "last_name": "Owner",
        "email": email,
        "phone": "+998901234567",
        "birth_date": "1995-05-10",
        "passport_number": f"PF{uuid.uuid4().hex[:8].upper()}",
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
    resp = client.get("/financial-profile")
    assert resp.status_code in (401, 403)


def test_shape_for_fresh_user(client):
    email = _register(client)
    token = _login(client, email)
    resp = client.get("/financial-profile", headers=_headers(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    for key in PROFILE_KEYS:
        assert key in body, key
    assert body["lang"] == "uz"
    assert body["income"]["basis"] in INCOME_BASIS
    assert body["debt"]["dti_status"] in DTI_STATUSES
    assert body["debt"]["dti_status_label"] != ""
    assert body["data_depth"]["enough_data"] is False
    assert body["score"]["score"] is None
    assert body["islamic_factors"]["riba_exposure"] is False
    assert body["islamic_factors"]["riba_note"] != ""


def test_shape_with_transactions(client):
    email = _register(client)
    token = _login(client, email)
    # Three months of solid income with disciplined spending.
    for months_back in (2, 1, 0):
        when = _months_back(months_back)
        _add_transaction(client, token, 5_000_000, "income", when)
        _add_transaction(client, token, 2_000_000, "expense", when)

    resp = client.get("/financial-profile", headers=_headers(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    # Income is observed from transactions now.
    assert body["income"]["basis"] == "observed"
    # Money arrives as a numeric string; coerce like the frontend does.
    assert float(body["income"]["observed_monthly"]) > 0
    assert float(body["expenses"]["monthly_avg"]) > 0
    assert body["net_worth"]["net_worth"] is not None
    assert body["payment_discipline"]["total_months"] >= 0
    # 3 months / 6 txns is not yet "enough data" (>= 6 months, >= 30 txns).
    assert body["data_depth"]["enough_data"] is False
    assert body["data_depth"]["txn_count"] == 6


def test_language_switch(client):
    email = _register(client)
    token = _login(client, email)
    uz = client.get(
        "/financial-profile", headers=_headers(token), params={"lang": "uz"}
    ).json()
    ru = client.get(
        "/financial-profile", headers=_headers(token), params={"lang": "ru"}
    ).json()
    assert uz["lang"] == "uz"
    assert ru["lang"] == "ru"
    assert uz["debt"]["dti_status_label"] != ""
    assert ru["debt"]["dti_status_label"] != ""


def test_is_ownership_scoped(client):
    email_a = _register(client)
    token_a = _login(client, email_a)
    for months_back in (2, 1, 0):
        _add_transaction(client, token_a, 5_000_000, "income", _months_back(months_back))

    email_b = _register(client)
    token_b = _login(client, email_b)
    body = client.get("/financial-profile", headers=_headers(token_b)).json()
    assert body["income"]["basis"] == "declared"
    assert float(body["income"]["observed_monthly"]) == 0

