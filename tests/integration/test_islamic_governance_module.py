"""End-to-end tests for the Phase 5 governance workflow (require live PostgreSQL).

Covers the financing-contract status machine over HTTP: the user journey
(create → submit → cancel), admin review (under_review → approved_sim/rejected),
ownership isolation between users, RBAC (regular user cannot review), the
mandatory rejection note, and the immutable audit trail. Uses an in-memory
rate-limit store so the module is hermetic with respect to Redis, and skips
entirely when PostgreSQL is not reachable.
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
    return f"gov.{uuid.uuid4().hex[:12]}@test.io"


def _user_payload(email: str) -> dict:
    return {
        "first_name": "Governance",
        "last_name": "User",
        "email": email,
        "phone": "+998901234567",
        "birth_date": "1995-05-10",
        "passport_number": f"GV{uuid.uuid4().hex[:8].upper()}",
        "monthly_income": 5_000_000,
        "employment_status": "employed",
        "password": PASSWORD,
    }


def _new_user(client, email=None):
    """Register + login; returns (email, auth headers)."""
    email = email or _unique_email()
    resp = client.post("/auth/register", json=_user_payload(email))
    assert resp.status_code == 201, resp.text
    login = client.post(
        "/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert login.status_code == 200, login.text
    return email, {"Authorization": f"Bearer {login.json()['access_token']}"}


def _promote_to_admin(email: str) -> None:
    """Role is read from the DB, not the token — promoting is enough."""
    from app.models.user import User

    with SessionLocal() as session:
        user = session.query(User).filter(User.email == email).first()
        user.role = "admin"
        session.commit()


def _create_contract(client, headers, name="Noutbuk") -> int:
    resp = client.post(
        "/islamic/contracts",
        headers=headers,
        json={
            "product_type": "murabaha",
            "asset_name": name,
            "asset_value": "10000000",
            "markup_pct": "5",
            "installments": 6,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


# --- Full user journey + admin review ---------------------------------------


def test_full_governance_flow_user_to_admin_approval(client):
    _, user_headers = _new_user(client)
    contract_id = _create_contract(client, user_headers)

    # Draft -> submitted (user owns it).
    submit = client.post(f"/islamic/contracts/{contract_id}/submit", headers=user_headers)
    assert submit.status_code == 200, submit.text
    assert submit.json()["status"] == "submitted"

    # A regular user cannot drive the review (RBAC).
    assert (
        client.post(
            f"/islamic/admin/contracts/{contract_id}/transition",
            headers=user_headers,
            json={"action": "under_review"},
        ).status_code
        == 403
    )
    assert client.get("/islamic/admin/contracts", headers=user_headers).status_code == 403

    # Admin takes the contract to under_review, then approved_sim.
    email, admin_headers = _new_user(client)
    _promote_to_admin(email)

    queue = client.get("/islamic/admin/contracts?status=submitted", headers=admin_headers)
    assert queue.status_code == 200, queue.text
    assert queue.json()["total"] >= 1

    review = client.post(
        f"/islamic/admin/contracts/{contract_id}/transition",
        headers=admin_headers,
        json={"action": "under_review"},
    )
    assert review.status_code == 200, review.text
    assert review.json()["status"] == "under_review"
    assert review.json()["reviewer_id"] is not None

    approve = client.post(
        f"/islamic/admin/contracts/{contract_id}/transition",
        headers=admin_headers,
        json={"action": "approved_sim", "note": "Illustrative approval"},
    )
    assert approve.status_code == 200, approve.text
    assert approve.json()["status"] == "approved_sim"
    assert approve.json()["review_note"] == "Illustrative approval"
    # approved_sim is product-simulated: the disclaimer field must say so.
    assert "moliyalashtirish emas" in approve.json()["disclaimer"]


def test_reject_without_note_fails_and_with_note_succeeds(client):
    _, user_headers = _new_user(client)
    contract_id = _create_contract(client, user_headers)
    client.post(f"/islamic/contracts/{contract_id}/submit", headers=user_headers)

    email, admin_headers = _new_user(client)
    _promote_to_admin(email)
    client.post(
        f"/islamic/admin/contracts/{contract_id}/transition",
        headers=admin_headers,
        json={"action": "under_review"},
    )

    # Missing / blank note -> 400, status unchanged.
    for body in ({"action": "rejected"}, {"action": "rejected", "note": "   "}):
        resp = client.post(
            f"/islamic/admin/contracts/{contract_id}/transition",
            headers=admin_headers,
            json=body,
        )
        assert resp.status_code == 400, resp.text

    rejected = client.post(
        f"/islamic/admin/contracts/{contract_id}/transition",
        headers=admin_headers,
        json={"action": "rejected", "note": "Hujjatlar to'liq emas"},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["review_note"] == "Hujjatlar to'liq emas"


def test_cancelled_contract_is_terminal_for_review(client):
    _, user_headers = _new_user(client)
    contract_id = _create_contract(client, user_headers)

    cancelled = client.post(
        f"/islamic/contracts/{contract_id}/cancel", headers=user_headers
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"

    email, admin_headers = _new_user(client)
    _promote_to_admin(email)
    blocked = client.post(
        f"/islamic/admin/contracts/{contract_id}/transition",
        headers=admin_headers,
        json={"action": "under_review"},
    )
    assert blocked.status_code == 400, blocked.text


# --- Ownership isolation ----------------------------------------------------


def test_contracts_are_ownership_scoped(client):
    _, user_a_headers = _new_user(client)
    contract_id = _create_contract(client, user_a_headers, name="A ning avtomobili")
    client.post(f"/islamic/contracts/{contract_id}/submit", headers=user_a_headers)

    _, user_b_headers = _new_user(client)

    # User B cannot see, submit or cancel A's contract.
    assert client.get(f"/islamic/contracts/{contract_id}", headers=user_b_headers).status_code == 404
    assert client.post(f"/islamic/contracts/{contract_id}/submit", headers=user_b_headers).status_code == 404
    assert client.post(f"/islamic/contracts/{contract_id}/cancel", headers=user_b_headers).status_code == 404
    assert client.get(f"/islamic/contracts/{contract_id}/history", headers=user_b_headers).status_code == 404

    # User B's own list must not contain A's contract.
    mine = client.get("/islamic/contracts", headers=user_b_headers)
    assert mine.status_code == 200, mine.text
    assert mine.json()["total"] == 0


def test_admin_cannot_submit_on_behalf_of_user(client):
    _, user_headers = _new_user(client)
    contract_id = _create_contract(client, user_headers)

    email, admin_headers = _new_user(client)
    _promote_to_admin(email)

    # Admins may view any contract, but the submit/cancel actions stay with the owner.
    view = client.get(f"/islamic/contracts/{contract_id}", headers=admin_headers)
    assert view.status_code == 200, view.text
    assert view.json()["status"] == "draft"
    assert (
        client.post(f"/islamic/contracts/{contract_id}/submit", headers=admin_headers).status_code
        == 403
    )


# --- Audit trail ------------------------------------------------------------


def test_audit_trail_records_every_transition(client):
    _, user_headers = _new_user(client)
    contract_id = _create_contract(client, user_headers)
    client.post(f"/islamic/contracts/{contract_id}/submit", headers=user_headers)

    email, admin_headers = _new_user(client)
    _promote_to_admin(email)
    client.post(
        f"/islamic/admin/contracts/{contract_id}/transition",
        headers=admin_headers,
        json={"action": "under_review"},
    )
    client.post(
        f"/islamic/admin/contracts/{contract_id}/transition",
        headers=admin_headers,
        json={"action": "rejected", "note": "Ma'lumot yetarli emas"},
    )

    history = client.get(
        f"/islamic/contracts/{contract_id}/history", headers=user_headers
    )
    assert history.status_code == 200, history.text
    actions = [e["action"] for e in history.json()["items"]]
    assert actions == ["contract_reject", "contract_under_review", "contract_submit"]

    reject = history.json()["items"][0]
    assert reject["from_status"] == "under_review"
    assert reject["to_status"] == "rejected"
    assert reject["note"] == "Ma'lumot yetarli emas"
