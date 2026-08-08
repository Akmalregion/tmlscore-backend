"""End-to-end tests for the Security Center (Phase 2, Task 3).

Exercises the ownership-scoped session listing, per-session revocation (which
also revokes the linked refresh token), the cross-account isolation rule, and
the user-facing audit trail. Requires a live PostgreSQL like the other
integration tests; the whole module is skipped when the DB is unreachable.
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
    return f"sec.{uuid.uuid4().hex[:12]}@test.io"


def _user_payload(email: str) -> dict:
    return {
        "first_name": "Security",
        "last_name": "Center",
        "email": email,
        "phone": "+998901234567",
        "birth_date": "1992-03-15",
        "passport_number": f"AB{uuid.uuid4().hex[:8].upper()}",
        "monthly_income": 4_000_000,
        "employment_status": "employed",
        "password": PASSWORD,
    }


def _new_user(client, email=None):
    """Register + login; returns (email, auth headers)."""
    email = email or _unique_email()
    resp = client.post("/auth/register", json=_user_payload(email))
    assert resp.status_code == 201, resp.text
    login = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200, login.text
    return email, {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_security_endpoints_require_auth(client):
    assert client.get("/users/me/sessions").status_code == 401
    assert client.get("/users/me/audit").status_code == 401


def test_sessions_list_is_ownership_scoped(client):
    email_a, headers_a = _new_user(client)
    _, headers_b = _new_user(client)

    # User A logs in a second time, so they own two sessions.
    second = client.post("/auth/login", json={"email": email_a, "password": PASSWORD})
    assert second.status_code == 200

    items_a = client.get("/users/me/sessions", headers=headers_a).json()["items"]
    assert len(items_a) >= 2
    assert all(item["is_active"] for item in items_a)

    items_b = client.get("/users/me/sessions", headers=headers_b).json()["items"]
    ids_a = {item["id"] for item in items_a}
    ids_b = {item["id"] for item in items_b}
    assert not (ids_a & ids_b), "users must never see each other's sessions"


def test_revoke_own_session_also_revokes_refresh_token(client):
    email, headers = _new_user(client)
    login = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    tokens = login.json()

    sessions = client.get("/users/me/sessions", headers=headers).json()["items"]
    target = sessions[0]["id"]  # newest first -> the second login

    resp = client.post(f"/users/me/sessions/{target}/revoke", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["message"] == "Session revoked"

    revoked = next(
        s
        for s in client.get("/users/me/sessions", headers=headers).json()["items"]
        if s["id"] == target
    )
    assert revoked["is_active"] is False
    assert revoked["revoked_at"] is not None

    # The refresh token that the revoked session was built on no longer works.
    refresh = client.post(
        "/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refresh.status_code == 401


def test_cannot_revoke_another_users_session(client):
    _, headers_a = _new_user(client)
    _, headers_b = _new_user(client)

    session_a = client.get("/users/me/sessions", headers=headers_a).json()["items"][0]
    resp = client.post(
        f"/users/me/sessions/{session_a['id']}/revoke", headers=headers_b
    )
    assert resp.status_code == 404

    still_active = client.get("/users/me/sessions", headers=headers_a).json()["items"]
    assert next(s for s in still_active if s["id"] == session_a["id"])["is_active"] is True


def test_audit_log_is_ownership_scoped(client):
    email_a, headers_a = _new_user(client)
    _, headers_b = _new_user(client)

    change = client.post(
        "/users/me/change-password",
        json={"current_password": PASSWORD, "new_password": "NewPass456!"},
        headers=headers_a,
    )
    assert change.status_code == 200

    # Login again with the new password so A has a working token afterwards.
    login = client.post(
        "/auth/login", json={"email": email_a, "password": "NewPass456!"}
    )
    headers_a = {"Authorization": f"Bearer {login.json()['access_token']}"}

    audit_a = client.get("/users/me/audit", headers=headers_a).json()
    actions_a = [item["action"] for item in audit_a["items"]]
    assert "login" in actions_a
    assert "password_changed" in actions_a
    assert audit_a["total"] >= 2

    # User B never sees A's events.
    actions_b = {
        item["action"]
        for item in client.get("/users/me/audit", headers=headers_b).json()["items"]
    }
    assert "password_changed" not in actions_b
