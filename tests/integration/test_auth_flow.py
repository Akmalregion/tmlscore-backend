"""End-to-end tests for the authentication flow (require a live PostgreSQL).

These tests exercise register → verify-email → login → me → refresh rotation →
logout → password reset → RBAC. They use an in-memory rate-limit store so they
are hermetic with respect to Redis, and the whole module is skipped when
PostgreSQL is not reachable.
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
    return f"auth.{uuid.uuid4().hex[:12]}@test.io"


def _user_payload(email: str) -> dict:
    return {
        "first_name": "Auth",
        "last_name": "Flow",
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


def _login(client, email: str) -> dict:
    resp = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_register_returns_verification_token(client):
    email, body = _register(client)
    assert body["user"]["email"] == email
    assert body["user"]["role"] == "user"
    assert body["verification_token"]


def test_duplicate_register_returns_400(client):
    email, _ = _register(client)
    resp = client.post("/auth/register", json=_user_payload(email))
    assert resp.status_code == 400


def test_verify_email_flow(client):
    email, body = _register(client)
    resp = client.get(f"/auth/verify-email?token={body['verification_token']}")
    assert resp.status_code == 200, resp.text

    login = _login(client, email)
    me = client.get(
        "/auth/me", headers={"Authorization": f"Bearer {login['access_token']}"}
    )
    assert me.status_code == 200
    assert me.json()["is_email_verified"] is True


def test_login_wrong_password_returns_401(client):
    email, _ = _register(client)
    resp = client.post(
        "/auth/login", json={"email": email, "password": "WrongPass123!"}
    )
    assert resp.status_code == 401


def test_login_and_me_flow(client):
    email, _ = _register(client)
    body = _login(client, email)
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["expires_in"] > 0

    me = client.get(
        "/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}
    )
    assert me.status_code == 200
    assert me.json()["email"] == email
    assert me.json()["role"] == "user"


def test_me_without_token_returns_401(client):
    assert client.get("/auth/me").status_code == 401


def test_refresh_rotates_and_old_token_is_revoked(client):
    email, _ = _register(client)
    old_refresh = _login(client, email)["refresh_token"]

    resp = client.post("/auth/refresh", json={"refresh_token": old_refresh})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["refresh_token"] != old_refresh
    assert body["access_token"]

    # Reusing the old token must fail because rotation revoked it.
    resp2 = client.post("/auth/refresh", json={"refresh_token": old_refresh})
    assert resp2.status_code == 401


def test_logout_revokes_refresh_token(client):
    email, _ = _register(client)
    refresh = _login(client, email)["refresh_token"]

    resp = client.post("/auth/logout", json={"refresh_token": refresh})
    assert resp.status_code == 200
    assert (
        client.post("/auth/refresh", json={"refresh_token": refresh}).status_code
        == 401
    )


def test_forgot_and_reset_password(client):
    email, _ = _register(client)
    resp = client.post("/auth/forgot-password", json={"email": email})
    assert resp.status_code == 200
    reset_token = resp.json()["detail"]["reset_token"]

    reset = client.post(
        "/auth/reset-password",
        json={"token": reset_token, "new_password": "NewSecurePass456!"},
    )
    assert reset.status_code == 200

    # Old password stops working; new password works.
    assert (
        client.post("/auth/login", json={"email": email, "password": PASSWORD}).status_code
        == 401
    )
    assert (
        client.post(
            "/auth/login", json={"email": email, "password": "NewSecurePass456!"}
        ).status_code
        == 200
    )


def test_admin_endpoint_enforces_rbac(client):
    from app.models.user import User

    email, _ = _register(client)
    access = _login(client, email)["access_token"]
    headers = {"Authorization": f"Bearer {access}"}

    # A regular user is forbidden.
    assert client.get("/auth/admin/users", headers=headers).status_code == 403

    # Promote the user to admin (role is read from the DB, not the token).
    with SessionLocal() as session:
        user = session.query(User).filter(User.email == email).first()
        user.role = "admin"
        session.commit()

    resp = client.get("/auth/admin/users", headers=headers)
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)

    # The role is read from the DB, not the token: the very same token is now
    # accepted by the admin endpoint and /auth/me reports the new role.
    me = client.get("/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["role"] == "admin"


def test_login_rate_limit_exceeded(client):
    """More than the per-email limit of failed logins must produce HTTP 429."""
    email, _ = _register(client)
    responses = [
        client.post(
            "/auth/login", json={"email": email, "password": "WrongPass123!"}
        )
        for _ in range(8)
    ]
    assert any(r.status_code == 429 for r in responses)
