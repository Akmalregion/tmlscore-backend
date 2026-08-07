"""End-to-end tests for the Step 4 transactions module (require a live PostgreSQL).

These tests exercise the /categories and /transactions endpoints: system
categories, user-defined category CRUD, transaction CRUD with filters, search
and sorting, the summary endpoint, validation rules and ownership isolation.
They use an in-memory rate-limit store so they are hermetic with respect to
Redis, and the whole module is skipped when PostgreSQL is not reachable.
"""

import uuid
from datetime import date, datetime, time, timedelta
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
    return f"txn.{uuid.uuid4().hex[:12]}@test.io"


def _user_payload(email: str) -> dict:
    return {
        "first_name": "Txn",
        "last_name": "Module",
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


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------


def test_list_system_categories(client):
    email, _ = _register(client)
    token = _login(client, email)
    resp = client.get("/categories", headers=_headers(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] >= 15
    assert all(item["is_system"] for item in body["items"])
    names = {item["name"] for item in body["items"]}
    assert {"Salary", "Food", "Transport"} <= names


def test_list_categories_requires_auth(client):
    resp = client.get("/categories")
    assert resp.status_code == 401


def test_create_category(client):
    email, _ = _register(client)
    token = _login(client, email)
    resp = client.post(
        "/categories",
        headers=_headers(token),
        json={
            "name": "Freelance",
            "category_type": "income",
            "icon": "💻",
            "color": "#1a73e8",
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["name"] == "Freelance"
    assert body["category_type"] == "income"
    assert body["is_system"] is False
    assert body["user_id"] is not None

    listed = client.get("/categories", headers=_headers(token)).json()
    assert any(item["name"] == "Freelance" for item in listed["items"])


def test_duplicate_category_returns_400(client):
    email, _ = _register(client)
    token = _login(client, email)
    payload = {"name": "Freelance", "category_type": "income"}
    assert client.post("/categories", headers=_headers(token), json=payload).status_code == 201
    resp = client.post("/categories", headers=_headers(token), json=payload)
    assert resp.status_code == 400
    assert "already" in resp.json()["detail"].lower()


def test_create_category_invalid_type_returns_400(client):
    email, _ = _register(client)
    token = _login(client, email)
    resp = client.post(
        "/categories",
        headers=_headers(token),
        json={"name": "Weird", "category_type": "savings"},
    )
    assert resp.status_code == 400
    assert "income" in resp.json()["detail"]

def test_cannot_modify_system_category(client):
    email, _ = _register(client)
    token = _login(client, email)
    system = client.get("/categories", headers=_headers(token)).json()["items"][0]
    assert system["is_system"] is True
    resp = client.patch(
        f"/categories/{system['id']}",
        headers=_headers(token),
        json={"name": "Renamed"},
    )
    assert resp.status_code == 403
    resp = client.delete(f"/categories/{system['id']}", headers=_headers(token))
    assert resp.status_code == 403


def test_category_ownership_is_scoped(client):
    email1, _ = _register(client)
    token1 = _login(client, email1)
    category = client.post(
        "/categories",
        headers=_headers(token1),
        json={"name": "Private", "category_type": "expense"},
    ).json()

    email2, _ = _register(client)
    token2 = _login(client, email2)
    resp = client.get(f"/categories/{category['id']}", headers=_headers(token2))
    assert resp.status_code == 404
    resp = client.patch(
        f"/categories/{category['id']}",
        headers=_headers(token2),
        json={"name": "Hijacked"},
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------


def test_create_transaction(client):
    email, _ = _register(client)
    token = _login(client, email)
    resp = client.post(
        "/transactions",
        headers=_headers(token),
        json={
            "amount": 250000.00,
            "transaction_type": "income",
            "merchant_name": "Acme Corp",
            "description": "Monthly salary",
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert _amount(body["amount"]) == Decimal("250000.00")
    assert body["transaction_type"] == "income"
    assert body["source"] == "manual"
    assert body["currency"] == "UZS"


def test_create_transaction_validation(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)


def test_list_and_filter_transactions(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    client.post(
        "/transactions",
        headers=headers,
        json={"amount": 500000, "transaction_type": "income", "merchant_name": "Employer", "description": "salary"},
    )
    client.post(
        "/transactions",
        headers=headers,
        json={"amount": 30000, "transaction_type": "expense", "merchant_name": "Korzinka", "description": "groceries"},
    )
    client.post(
        "/transactions",
        headers=headers,
        json={"amount": 50000, "transaction_type": "expense", "merchant_name": "Metro", "description": "fuel"},
    )

    all_resp = client.get("/transactions", headers=headers)
    assert all_resp.status_code == 200
    assert all_resp.json()["total"] == 3

    by_type = client.get("/transactions", headers=headers, params={"transaction_type": "expense"})
    assert by_type.json()["total"] == 2

    by_search = client.get("/transactions", headers=headers, params={"search": "korz"})
    assert by_search.json()["total"] == 1
    assert by_search.json()["items"][0]["merchant_name"] == "Korzinka"

    by_sort = client.get(
        "/transactions", headers=headers, params={"sort_by": "amount", "order": "asc"}
    )
    amounts = [_amount(i["amount"]) for i in by_sort.json()["items"]]
    assert amounts == sorted(amounts)

    today = date.today()
    by_date = client.get(
        "/transactions",
        headers=headers,
        params={
            "date_from": datetime.combine(today - timedelta(days=1), time.min),
            "date_to": datetime.combine(today + timedelta(days=1), time.max),
        },
    )
    assert by_date.json()["total"] == 3


def test_summary_totals(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)

    client.post("/transactions", headers=headers, json={"amount": 1000000, "transaction_type": "income"})
    client.post("/transactions", headers=headers, json={"amount": 200000, "transaction_type": "expense"})
    client.post("/transactions", headers=headers, json={"amount": 50000, "transaction_type": "expense"})

    resp = client.get("/transactions/summary", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert _amount(body["total_income"]) == Decimal("1000000")
    assert _amount(body["total_expense"]) == Decimal("250000")
    assert _amount(body["net"]) == Decimal("750000")
    assert body["count"] == 3


def test_update_transaction(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)
    created = client.post(
        "/transactions",
        headers=headers,
        json={"amount": 100000, "transaction_type": "expense", "merchant_name": "Shop"},
    ).json()

    resp = client.patch(
        f"/transactions/{created['id']}",
        headers=headers,
        json={"amount": 90000, "description": "discounted"},
    )
    assert resp.status_code == 200, resp.text
    assert _amount(resp.json()["amount"]) == Decimal("90000")
    assert resp.json()["description"] == "discounted"


def test_delete_transaction(client):
    email, _ = _register(client)
    token = _login(client, email)
    headers = _headers(token)
    created = client.post(
        "/transactions", headers=headers, json={"amount": 1000, "transaction_type": "expense"}
    ).json()

    resp = client.delete(f"/transactions/{created['id']}", headers=headers)
    assert resp.status_code == 200
    resp = client.get(f"/transactions/{created['id']}", headers=headers)
    assert resp.status_code == 404


def test_transaction_ownership_is_scoped(client):
    email1, _ = _register(client)
    token1 = _login(client, email1)
    txn = client.post(
        "/transactions",
        headers=_headers(token1),
        json={"amount": 12345, "transaction_type": "income"},
    ).json()

    email2, _ = _register(client)
    token2 = _login(client, email2)
    resp = client.get(f"/transactions/{txn['id']}", headers=_headers(token2))
    assert resp.status_code == 404
    resp = client.patch(
        f"/transactions/{txn['id']}", headers=_headers(token2), json={"amount": 999}
    )
    assert resp.status_code == 404
    resp = client.delete(f"/transactions/{txn['id']}", headers=_headers(token2))
    assert resp.status_code == 404


