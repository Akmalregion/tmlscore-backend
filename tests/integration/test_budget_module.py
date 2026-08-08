"""End-to-end tests for the /budgets module (require live PostgreSQL).

Exercises budget CRUD, the one-overall / one-per-category uniqueness rules,
live monthly progress and the deduplicated alert pass. Uses an in-memory
rate-limit store and skips when PostgreSQL is not reachable.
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
    except Exception:  # noqa: BLE001 - detect DB absence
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
    return f"budget.{uuid.uuid4().hex[:12]}@test.io"


def _register(client, email=None):
    email = email or _unique_email()
    resp = client.post(
        "/auth/register",
        json={
            "first_name": "Byudjet",
            "last_name": "Test",
            "email": email,
            "phone": "+998901234567",
            "birth_date": "1995-05-10",
            "passport_number": f"BU{uuid.uuid4().hex[:8].upper()}",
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


def _expense_category(client, headers) -> int:
    """Return the id of the first expense system category."""
    resp = client.get("/categories", headers=headers)
    assert resp.status_code == 200, resp.text
    for item in resp.json()["items"]:
        if item["category_type"] == "expense":
            return item["id"]
    raise AssertionError("no expense category found")


def _create_expense(client, headers, category_id, amount):
    resp = client.post(
        "/transactions",
        headers=headers,
        json={
            "amount": amount,
            "transaction_type": "expense",
            "currency": "UZS",
            "merchant_name": "Test shop",
            "category_id": category_id,
            "source": "manual",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


def test_budgets_require_auth(client):
    assert client.get("/budgets").status_code == 401
    assert client.post("/budgets", json={"monthly_limit": 1000}).status_code == 401


def test_create_overall_and_category_budget(client):
    email = _register(client)
    token = _login(client, email)
    headers = _headers(token)
    category_id = _expense_category(client, headers)

    overall = client.post(
        "/budgets",
        headers=headers,
        json={"name": "Umumiy", "monthly_limit": 5_000_000, "alert_threshold_pct": 80},
    )
    assert overall.status_code == 201, overall.text
    assert overall.json()["category_id"] is None
    assert overall.json()["is_active"] is True

    per_category = client.post(
        "/budgets",
        headers=headers,
        json={"category_id": category_id, "monthly_limit": 1_000_000},
    )
    assert per_category.status_code == 201, per_category.text
    assert per_category.json()["category_id"] == category_id
    assert per_category.json()["category_name"] is not None


def test_duplicate_overall_budget_rejected(client):
    email = _register(client)
    token = _login(client, email)
    headers = _headers(token)
    payload = {"monthly_limit": 3_000_000}
    assert client.post("/budgets", headers=headers, json=payload).status_code == 201
    resp = client.post("/budgets", headers=headers, json=payload)
    assert resp.status_code == 400
    assert "allaqachon mavjud" in resp.json()["detail"]


def test_duplicate_category_budget_rejected(client):
    email = _register(client)
    token = _login(client, email)
    headers = _headers(token)
    category_id = _expense_category(client, headers)
    payload = {"category_id": category_id, "monthly_limit": 500_000}
    assert client.post("/budgets", headers=headers, json=payload).status_code == 201
    assert client.post("/budgets", headers=headers, json=payload).status_code == 400


def test_update_and_delete_budget(client):
    email = _register(client)
    token = _login(client, email)
    headers = _headers(token)
    created = client.post(
        "/budgets", headers=headers, json={"monthly_limit": 2_000_000}
    ).json()
    budget_id = created["id"]

    updated = client.patch(
        f"/budgets/{budget_id}",
        headers=headers,
        json={"monthly_limit": 2_500_000, "is_active": False},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["monthly_limit"] == "2500000.00"
    assert updated.json()["is_active"] is False

    deleted = client.delete(f"/budgets/{budget_id}", headers=headers)
    assert deleted.status_code == 200, deleted.text
    assert client.get(f"/budgets/{budget_id}", headers=headers).status_code == 404


def test_budget_ownership_isolation(client):
    email_a = _register(client)
    token_a = _login(client, email_a)
    created = client.post(
        "/budgets", headers=_headers(token_a), json={"monthly_limit": 1_000_000}
    ).json()

    email_b = _register(client)
    token_b = _login(client, email_b)
    resp = client.get(f"/budgets/{created['id']}", headers=_headers(token_b))
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Progress & alerts
# ---------------------------------------------------------------------------


def test_budget_progress_reflects_month_spending(client):
    email = _register(client)
    token = _login(client, email)
    headers = _headers(token)
    category_id = _expense_category(client, headers)

    created = client.post(
        "/budgets",
        headers=headers,
        json={"category_id": category_id, "monthly_limit": 1_000_000},
    ).json()
    _create_expense(client, headers, category_id, 400_000)
    _create_expense(client, headers, category_id, 100_000)

    resp = client.get(f"/budgets/{created['id']}", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert Decimal(body["spent"]) == Decimal("500000")
    assert Decimal(body["utilisation_pct"]) == Decimal("50")
    assert body["status"] == "ok"
    assert Decimal(body["remaining"]) == Decimal("500000")


def test_check_alerts_sends_and_deduplicates(client):
    email = _register(client)
    token = _login(client, email)
    headers = _headers(token)
    category_id = _expense_category(client, headers)

    created = client.post(
        "/budgets",
        headers=headers,
        json={"category_id": category_id, "monthly_limit": 100_000},
    ).json()
    _create_expense(client, headers, category_id, 150_000)

    first = client.post("/budgets/check-alerts", headers=headers)
    assert first.status_code == 200, first.text
    assert first.json()["sent"] == 1
    assert first.json()["alerts"][0]["status"] == "exceeded"

    # Second pass within the same month is quiet (deduplicated).
    second = client.post("/budgets/check-alerts", headers=headers)
    assert second.json()["sent"] == 0

    notifications = client.get("/users/me/notifications", headers=headers).json()
    budget_alerts = [n for n in notifications["items"] if n["type"] == "budget"]
    assert len(budget_alerts) == 1
    assert "limiti oshdi" in budget_alerts[0]["title"]


def test_budget_summary_aggregates(client):
    email = _register(client)
    token = _login(client, email)
    headers = _headers(token)
    category_id = _expense_category(client, headers)

    client.post("/budgets", headers=headers, json={"monthly_limit": 5_000_000})
    client.post(
        "/budgets",
        headers=headers,
        json={"category_id": category_id, "monthly_limit": 100_000},
    )
    _create_expense(client, headers, category_id, 60_000)

    resp = client.get("/budgets/summary", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total_budgets"] == 2
    assert body["active_budgets"] == 2
    # The 60k expense is counted by both the overall budget and the
    # category budget, so the per-budget spent sum is 120k.
    assert Decimal(body["total_spent"]) == Decimal("120000")
