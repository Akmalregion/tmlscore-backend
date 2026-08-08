"""End-to-end tests for the Step 6 dashboard module (require a live PostgreSQL).

These tests exercise the /dashboard endpoints: summary totals with a savings
rate, zero-filled monthly series, category breakdowns with percentage shares,
date-range filtering, authentication and ownership isolation. They use an
in-memory rate-limit store and skip when PostgreSQL is not reachable.
"""

import uuid
from datetime import datetime, timedelta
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
    return f"dash.{uuid.uuid4().hex[:12]}@test.io"


def _user_payload(email: str) -> dict:
    return {
        "first_name": "Dash",
        "last_name": "Board",
        "email": email,
        "phone": "+998901234567",
        "birth_date": "1995-05-10",
        "passport_number": f"AB{uuid.uuid4().hex[:8].upper()}",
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


def _amount(value) -> Decimal:
    """Normalize a response amount (JSON number or string) to Decimal."""
    return Decimal(str(value))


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
# Summary
# ---------------------------------------------------------------------------


def test_dashboard_summary_totals_and_savings_rate(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    client.post(
        "/transactions",
        headers=headers,
        json={"amount": 1000000, "transaction_type": "income"},
    )
    client.post(
        "/transactions",
        headers=headers,
        json={"amount": 200000, "transaction_type": "expense"},
    )
    client.post(
        "/transactions",
        headers=headers,
        json={"amount": 50000, "transaction_type": "expense"},
    )

    resp = client.get("/dashboard/summary", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert _amount(body["total_income"]) == Decimal("1000000")
    assert _amount(body["total_expense"]) == Decimal("250000")
    assert _amount(body["net"]) == Decimal("750000")
    assert body["count"] == 3
    assert _amount(body["savings_rate"]) == Decimal("75.0")


def test_dashboard_summary_savings_rate_null_without_income(client):
    email, _ = _register(client)
    token = _login(client, email)
    client.post(
        "/transactions",
        headers=_headers(token),
        json={"amount": 50000, "transaction_type": "expense"},
    )

    body = client.get("/dashboard/summary", headers=_headers(token)).json()
    assert body["savings_rate"] is None
    assert _amount(body["net"]) == Decimal("-50000")


def test_dashboard_summary_date_range_filter(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    old = datetime.now() - timedelta(days=90)
    client.post(
        "/transactions",
        headers=headers,
        json={
            "amount": 999999,
            "transaction_type": "income",
            "transaction_date": old.isoformat(),
        },
    )
    client.post(
        "/transactions",
        headers=headers,
        json={"amount": 1000, "transaction_type": "income"},
    )

    date_from = (datetime.now() - timedelta(days=30)).date().isoformat()
    date_to = (datetime.now() + timedelta(days=1)).date().isoformat()
    resp = client.get(
        "/dashboard/summary",
        headers=headers,
        params={"date_from": date_from, "date_to": date_to},
    )
    body = resp.json()
    assert _amount(body["total_income"]) == Decimal("1000")
    assert body["count"] == 1


# ---------------------------------------------------------------------------
# Monthly series
# ---------------------------------------------------------------------------


def test_dashboard_monthly_zero_filled_series(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    old = _months_back(3)
    client.post(
        "/transactions",
        headers=headers,
        json={
            "amount": 10000,
            "transaction_type": "expense",
            "transaction_date": old.isoformat(),
        },
    )
    client.post(
        "/transactions",
        headers=headers,
        json={
            "amount": 50000,
            "transaction_type": "income",
            "transaction_date": datetime.now().isoformat(),
        },
    )

    date_from = old.replace(day=1).date().isoformat()
    date_to = (datetime.now() + timedelta(days=1)).date().isoformat()
    resp = client.get(
        "/dashboard/monthly",
        headers=headers,
        params={"date_from": date_from, "date_to": date_to},
    )
    assert resp.status_code == 200, resp.text
    points = resp.json()["points"]

    # 4 consecutive months (3 months ago .. current month), none missing.
    assert len(points) == 4
    assert points[0]["month"] == old.strftime("%Y-%m")
    assert _amount(points[0]["expense"]) == Decimal("10000")
    assert _amount(points[0]["income"]) == Decimal("0")
    assert _amount(points[0]["net"]) == Decimal("-10000")
    assert points[0]["count"] == 1

    # Gap months are zero-filled.
    for point in points[1:-1]:
        assert _amount(point["income"]) == Decimal("0")
        assert _amount(point["expense"]) == Decimal("0")
        assert point["count"] == 0

    assert points[-1]["month"] == datetime.now().strftime("%Y-%m")
    assert _amount(points[-1]["income"]) == Decimal("50000")
    assert _amount(points[-1]["net"]) == Decimal("50000")
    assert points[-1]["count"] == 1


def test_dashboard_monthly_defaults_to_last_12_months(client):
    email, _ = _register(client)
    token = _login(client, email)
    client.post(
        "/transactions",
        headers=_headers(token),
        json={"amount": 123456, "transaction_type": "income"},
    )

    points = client.get("/dashboard/monthly", headers=_headers(token)).json()["points"]
    assert len(points) == 12
    assert points[-1]["month"] == datetime.now().strftime("%Y-%m")
    assert _amount(points[-1]["income"]) == Decimal("123456")
    assert _amount(points[0]["income"]) == Decimal("0")


# ---------------------------------------------------------------------------
# Category breakdown
# ---------------------------------------------------------------------------


def test_dashboard_categories_expense_breakdown(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    categories = client.get("/categories", headers=headers).json()["items"]
    food_id = next(item["id"] for item in categories if item["name"] == "Food")

    client.post(
        "/transactions",
        headers=headers,
        json={"amount": 10000, "transaction_type": "expense", "category_id": food_id},
    )
    client.post(
        "/transactions",
        headers=headers,
        json={"amount": 20000, "transaction_type": "expense", "category": "Taxi"},
    )
    client.post(
        "/transactions",
        headers=headers,
        json={"amount": 30000, "transaction_type": "expense"},
    )

    resp = client.get(
        "/dashboard/categories",
        headers=headers,
        params={"transaction_type": "expense"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["transaction_type"] == "expense"
    assert _amount(body["total_amount"]) == Decimal("60000")
    assert len(body["items"]) == 3

    # Sorted by amount desc.
    assert [item["category_name"] for item in body["items"]] == [
        "Uncategorized",
        "Taxi",
        "Food",
    ]
    assert body["items"][0]["category_id"] is None
    assert body["items"][2]["category_id"] == food_id

    by_name = {item["category_name"]: item for item in body["items"]}
    assert _amount(by_name["Uncategorized"]["percentage"]) == Decimal("50.0")
    assert _amount(by_name["Taxi"]["percentage"]) == Decimal("33.3")
    assert _amount(by_name["Food"]["percentage"]) == Decimal("16.7")
    assert by_name["Uncategorized"]["count"] == 1


def test_dashboard_categories_income_type(client):
    email, _ = _register(client)
    token = _login(client, email)
    client.post(
        "/transactions",
        headers=_headers(token),
        json={"amount": 1000000, "transaction_type": "income", "category": "Salary"},
    )

    body = client.get(
        "/dashboard/categories",
        headers=_headers(token),
        params={"transaction_type": "income"},
    ).json()
    assert _amount(body["total_amount"]) == Decimal("1000000")
    assert len(body["items"]) == 1
    item = body["items"][0]
    assert item["category_name"] == "Salary"
    assert _amount(item["percentage"]) == Decimal("100.0")


def test_dashboard_categories_invalid_type_is_rejected(client):
    email, _ = _register(client)
    token = _login(client, email)
    resp = client.get(
        "/dashboard/categories",
        headers=_headers(token),
        params={"transaction_type": "shopping"},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Auth & ownership
# ---------------------------------------------------------------------------


def test_dashboard_requires_auth(client):
    for path in ("/dashboard/summary", "/dashboard/monthly", "/dashboard/categories"):
        resp = client.get(path)
        assert resp.status_code == 401, resp.text


def test_dashboard_is_ownership_scoped(client):
    email1, _ = _register(client)
    token1 = _login(client, email1)
    client.post(
        "/transactions",
        headers=_headers(token1),
        json={"amount": 1000000, "transaction_type": "income"},
    )

    email2, _ = _register(client)
    token2 = _login(client, email2)
    client.post(
        "/transactions",
        headers=_headers(token2),
        json={"amount": 5000, "transaction_type": "expense"},
    )

    body = client.get("/dashboard/summary", headers=_headers(token2)).json()
    assert _amount(body["total_income"]) == Decimal("0")
    assert _amount(body["total_expense"]) == Decimal("5000")
    assert _amount(body["net"]) == Decimal("-5000")
    assert body["count"] == 1

    # The second user's category breakdown only sees their own expense.
    cats = client.get(
        "/dashboard/categories",
        headers=_headers(token2),
        params={"transaction_type": "expense"},
    ).json()
    assert _amount(cats["total_amount"]) == Decimal("5000")
    assert len(cats["items"]) == 1
    assert cats["items"][0]["category_name"] == "Uncategorized"


