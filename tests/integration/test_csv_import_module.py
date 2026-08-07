"""End-to-end tests for the Step 5 CSV import module (require a live PostgreSQL).

These tests exercise the /imports endpoints: valid imports, header aliases,
per-row validation errors, de-duplication (re-uploads and against manual
transactions), automatic category creation, template download, import history
and ownership isolation. They use an in-memory rate-limit store so they are
hermetic with respect to Redis, and the whole module is skipped when
PostgreSQL is not reachable.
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
    return f"csv.{uuid.uuid4().hex[:12]}@test.io"


def _user_payload(email: str) -> dict:
    return {
        "first_name": "Csv",
        "last_name": "Import",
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


def _upload(client, token: str, csv_text: str, filename: str = "transactions.csv"):
    """POST a CSV file to /imports/csv and return the response."""
    return client.post(
        "/imports/csv",
        headers=_headers(token),
        files={"file": (filename, csv_text.encode("utf-8"), "text/csv")},
    )

# ---------------------------------------------------------------------------
# CSV import
# ---------------------------------------------------------------------------


def test_import_csv_creates_transactions(client):
    email, _ = _register(client)
    token = _login(client, email)

    csv_text = (
        "date,amount,type,merchant,category,description\n"
        "2026-01-05,250000,income,Acme Corp,Salary,January salary\n"
        "2026-01-06,45000,expense,Korzinka,Food,groceries\n"
        "2026-01-07,12000,expense,Metro,,bus fare\n"
    )
    resp = _upload(client, token, csv_text)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "completed"
    assert body["total_rows"] == 3
    assert body["imported_rows"] == 3
    assert body["duplicate_rows"] == 0
    assert body["error_rows"] == 0
    assert body["errors"] == []

    txns = client.get(
        "/transactions?sort_by=transaction_date&order=asc", headers=_headers(token)
    ).json()
    assert txns["total"] == 3
    items = txns["items"]
    assert all(item["source"] == "csv" for item in items)
    assert Decimal(str(items[0]["amount"])) == Decimal("250000")
    assert items[0]["merchant_name"] == "Acme Corp"
    assert items[0]["category"] == "Salary"
    assert items[2]["category"] is None  # empty category cell


def test_import_csv_supports_header_aliases(client):
    email, _ = _register(client)
    token = _login(client, email)

    csv_text = (
        "sana,summa,tur,payee,kategoriya\n"
        "15.01.2026,50000,debit,Korzinka,Oziq-ovqat\n"
    )
    resp = _upload(client, token, csv_text)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["imported_rows"] == 1
    assert body["total_rows"] == 1
    assert body["error_rows"] == 0

    txns = client.get("/transactions", headers=_headers(token)).json()
    item = txns["items"][0]
    assert item["transaction_type"] == "expense"  # "debit" maps to expense
    assert item["amount"] == "50000.00"
    assert item["merchant_name"] == "Korzinka"
    assert item["category"] == "Oziq-ovqat"


def test_import_csv_partial_errors(client):
    email, _ = _register(client)
    token = _login(client, email)

    csv_text = (
        "date,amount,type,merchant\n"
        "2026-01-05,250000,income,Acme Corp\n"
        "2026-01-06,45000,expense,Korzinka\n"
        "2026-01-07,not-a-number,expense,Metro\n"
        "2026-01-08,12000,unknown,Cafe\n"
    )
    resp = _upload(client, token, csv_text)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["total_rows"] == 4
    assert body["imported_rows"] == 2
    assert body["error_rows"] == 2
    assert body["duplicate_rows"] == 0
    # Errors report 1-indexed CSV file lines (line 1 is the header).
    assert [error["row"] for error in body["errors"]] == [4, 5]
    assert all("amount" in error["message"] or "type" in error["message"]
               for error in body["errors"])


def test_import_csv_skips_duplicates_on_reupload(client):
    email, _ = _register(client)
    token = _login(client, email)

    csv_text = (
        "date,amount,type,merchant\n"
        "2026-02-01,300000,income,Acme Corp\n"
        "2026-02-02,15000,expense,Korzinka\n"
    )
    first = _upload(client, token, csv_text)
    assert first.status_code == 201, first.text
    assert first.json()["imported_rows"] == 2

    second = _upload(client, token, csv_text)
    assert second.status_code == 201, second.text
    body = second.json()
    assert body["imported_rows"] == 0
    assert body["duplicate_rows"] == 2

    txns = client.get("/transactions", headers=_headers(token)).json()
    assert txns["total"] == 2


def test_import_dedupes_against_manual_transaction(client):
    email, _ = _register(client)
    token = _login(client, email)

    created = client.post(
        "/transactions",
        headers=_headers(token),
        json={
            "amount": 100000,
            "transaction_type": "expense",
            "transaction_date": "2026-02-10",
            "merchant_name": "Cafe",
        },
    )
    assert created.status_code == 201, created.text

    csv_text = (
        "date,amount,type,merchant\n"
        "2026-02-10,100000,expense,Cafe\n"
        "2026-02-11,100000,expense,Cafe\n"
    )
    resp = _upload(client, token, csv_text)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["imported_rows"] == 1
    assert body["duplicate_rows"] == 1

    txns = client.get("/transactions", headers=_headers(token)).json()
    assert txns["total"] == 2


def test_import_csv_auto_creates_category(client):
    email, _ = _register(client)
    token = _login(client, email)

    csv_text = (
        "date,amount,type,category\n"
        "2026-03-01,700000,income,Freelance\n"
    )
    resp = _upload(client, token, csv_text)
    assert resp.status_code == 201, resp.text
    assert resp.json()["imported_rows"] == 1

    categories = client.get("/categories", headers=_headers(token)).json()
    matches = [
        item
        for item in categories["items"]
        if item["name"].lower() == "freelance"
    ]
    assert len(matches) == 1
    assert matches[0]["is_system"] is False

    txns = client.get("/transactions", headers=_headers(token)).json()
    assert txns["items"][0]["category"] == "Freelance"
    assert txns["items"][0]["category_id"] == matches[0]["id"]


def test_import_csv_rejects_non_csv(client):
    email, _ = _register(client)
    token = _login(client, email)
    resp = _upload(client, token, "not really a csv", filename="data.txt")
    assert resp.status_code == 400, resp.text
    assert "Only .csv files" in resp.json()["detail"]


def test_import_csv_missing_columns(client):
    email, _ = _register(client)
    token = _login(client, email)
    resp = _upload(client, token, "foo,bar\n1,2\n")
    assert resp.status_code == 400, resp.text
    assert "Missing required columns" in resp.json()["detail"]

    history = client.get("/imports", headers=_headers(token)).json()
    assert history["total"] == 1
    assert history["items"][0]["status"] == "failed"


def test_import_csv_empty_file(client):
    email, _ = _register(client)
    token = _login(client, email)
    resp = _upload(client, token, "")
    assert resp.status_code == 400, resp.text


def test_import_csv_requires_auth(client):
    resp = client.post(
        "/imports/csv",
        files={"file": ("transactions.csv", b"date,amount,type\n", "text/csv")},
    )
    assert resp.status_code == 401


def test_import_template(client):
    resp = client.get("/imports/template")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert b"date,amount,type" in resp.content


def test_import_history_and_ownership(client):
    email_a, _ = _register(client)
    token_a = _login(client, email_a)
    email_b, _ = _register(client)
    token_b = _login(client, email_b)

    resp = _upload(
        client,
        token_a,
        "date,amount,type\n2026-04-01,100000,income\n",
    )
    assert resp.status_code == 201, resp.text
    file_id = resp.json()["file_id"]

    history_a = client.get("/imports", headers=_headers(token_a)).json()
    assert history_a["total"] == 1
    assert history_a["items"][0]["id"] == file_id
    assert history_a["items"][0]["original_filename"] == "transactions.csv"
    assert history_a["items"][0]["imported_rows"] == 1

    one_a = client.get(f"/imports/{file_id}", headers=_headers(token_a))
    assert one_a.status_code == 200
    assert one_a.json()["id"] == file_id

    # User B cannot see user A's import records at all.
    assert client.get("/imports", headers=_headers(token_b)).json()["total"] == 0
    other = client.get(f"/imports/{file_id}", headers=_headers(token_b))
    assert other.status_code == 404

