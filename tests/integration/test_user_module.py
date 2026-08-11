"""End-to-end tests for the Step 3 user module (require a live PostgreSQL).

These tests exercise profile management (/users/me), password change, account
deactivation, avatar upload, preferences and notifications, plus the admin-only
protection added to the /users CRUD. They use an in-memory rate-limit store so
they are hermetic with respect to Redis, and the whole module is skipped when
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

# A tiny valid 1x1 transparent PNG used as avatar payload.
PNG_1PX = bytes.fromhex(
    "89504e470d0a1a0a0000000d494844520000000100000001080600000"
    "01f15c4890000000d49444154789c6360000000020001e221bc330000"
    "000049454e44ae426082"
)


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
    return f"user.{uuid.uuid4().hex[:12]}@test.io"


def _user_payload(email: str) -> dict:
    return {
        "first_name": "User",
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
    return email


def _login(client, email: str, password: str = PASSWORD) -> dict:
    resp = client.post("/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _new_user(client, email=None):
    """Register + login; returns (email, auth headers)."""
    email = _register(client, email)
    access = _login(client, email)["access_token"]
    return email, _auth_headers(access)


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------


def test_me_requires_auth(client):
    assert client.get("/users/me").status_code == 401
    assert client.patch("/users/me", json={}).status_code == 401


def test_get_my_profile(client):
    email, headers = _new_user(client)
    resp = client.get("/users/me", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["email"] == email
    assert body["role"] == "user"
    assert body["is_active"] is True
    assert body["avatar_url"] is None
    assert body["id"] > 0


def test_update_my_profile(client):
    _, headers = _new_user(client)
    resp = client.patch(
        "/users/me",
        headers=headers,
        json={"first_name": "Updated", "monthly_income": 8_000_000},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["first_name"] == "Updated"
    assert body["monthly_income"] == 8_000_000


def test_update_my_profile_duplicate_email_returns_400(client):
    _, headers = _new_user(client)
    other_email, _ = _new_user(client)

    resp = client.patch(
        "/users/me", headers=headers, json={"email": other_email}
    )
    assert resp.status_code == 400


def test_change_password_flow(client):
    email, headers = _new_user(client)

    # Wrong current password is rejected.
    bad = client.post(
        "/users/me/change-password",
        headers=headers,
        json={"current_password": "WrongPass123!", "new_password": "NewPass456!"},
    )
    assert bad.status_code == 400

    # Correct current password succeeds.
    ok = client.post(
        "/users/me/change-password",
        headers=headers,
        json={"current_password": PASSWORD, "new_password": "NewPass456!"},
    )
    assert ok.status_code == 200, ok.text

    # Old password stops working, new one works.
    assert (
        client.post("/auth/login", json={"email": email, "password": PASSWORD}).status_code
        == 401
    )
    assert (
        client.post(
            "/auth/login", json={"email": email, "password": "NewPass456!"}
        ).status_code
        == 200
    )


def test_deactivate_account(client):
    email, headers = _new_user(client)

    resp = client.delete("/users/me", headers=headers)
    assert resp.status_code == 200, resp.text

    # The account is inactive: the (still valid) access token no longer works.
    assert client.get("/auth/me", headers=headers).status_code == 401
    # And login is refused.
    assert (
        client.post("/auth/login", json={"email": email, "password": PASSWORD}).status_code
        == 401
    )


# ---------------------------------------------------------------------------
# Avatar
# ---------------------------------------------------------------------------


def test_avatar_upload_and_delete(client):
    _, headers = _new_user(client)

    upload = client.post(
        "/users/me/avatar",
        headers=headers,
        files={"file": ("avatar.png", PNG_1PX, "image/png")},
    )
    assert upload.status_code == 200, upload.text
    avatar_url = upload.json()["avatar_url"]
    assert avatar_url.startswith("/uploads/avatars/")

    # The file is served by the static mount.
    assert client.get(avatar_url).status_code == 200

    # The profile reflects the new avatar.
    me = client.get("/users/me", headers=headers).json()
    assert me["avatar_url"] == avatar_url

    delete = client.delete("/users/me/avatar", headers=headers)
    assert delete.status_code == 200
    me = client.get("/users/me", headers=headers).json()
    assert me["avatar_url"] is None


def test_avatar_upload_rejects_bad_content_type(client):
    _, headers = _new_user(client)
    resp = client.post(
        "/users/me/avatar",
        headers=headers,
        files={"file": ("avatar.txt", b"not an image", "text/plain")},
    )
    assert resp.status_code == 415


def test_avatar_upload_rejects_oversized(client):
    from app.core.config import settings

    _, headers = _new_user(client)
    original = settings.MAX_UPLOAD_SIZE_MB
    try:
        settings.MAX_UPLOAD_SIZE_MB = 0
        resp = client.post(
            "/users/me/avatar",
            headers=headers,
            files={"file": ("avatar.png", PNG_1PX, "image/png")},
        )
        assert resp.status_code == 413
    finally:
        settings.MAX_UPLOAD_SIZE_MB = original


# ---------------------------------------------------------------------------
# Preferences
# ---------------------------------------------------------------------------


def test_preferences_defaults_and_update(client):
    _, headers = _new_user(client)

    resp = client.get("/users/me/preferences", headers=headers)
    assert resp.status_code == 200, resp.text
    prefs = resp.json()
    assert prefs["currency"] == "UZS"
    assert prefs["theme"] == "system"
    assert prefs["email_notifications"] is True

    update = client.put(
        "/users/me/preferences", headers=headers, json={"theme": "dark"}
    )
    assert update.status_code == 200, update.text
    assert update.json()["theme"] == "dark"
    assert update.json()["currency"] == "UZS"  # untouched fields keep values

    assert (
        client.get("/users/me/preferences", headers=headers).json()["theme"] == "dark"
    )



# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


def _seed_notifications(email: str) -> list[int]:
    """Create two notifications for the user; returns their ids (newest last)."""
    from app.models.user import User
    from app.services.notification_service import create_notification

    with SessionLocal() as session:
        user = session.query(User).filter(User.email == email).first()
        first = create_notification(
            session,
            user_id=user.id,
            type="score",
            title="Score ready",
            body="Your credit score is ready.",
        )
        second = create_notification(
            session,
            user_id=user.id,
            type="info",
            title="Welcome",
            body="Welcome to TMLScore!",
        )
        return [first.id, second.id]


def test_notifications_full_flow(client):
    email, headers = _new_user(client)
    n1, n2 = _seed_notifications(email)

    # List: newest first, all unread.
    listing = client.get("/users/me/notifications", headers=headers).json()
    assert listing["total"] == 2
    assert listing["unread_count"] == 2
    assert [item["id"] for item in listing["items"]] == [n2, n1]

    assert (
        client.get("/users/me/notifications/unread-count", headers=headers).json()[
            "unread_count"
        ]
        == 2
    )

    # Mark one as read.
    read = client.patch(f"/users/me/notifications/{n1}/read", headers=headers)
    assert read.status_code == 200, read.text
    assert read.json()["is_read"] is True
    assert (
        client.get("/users/me/notifications/unread-count", headers=headers).json()[
            "unread_count"
        ]
        == 1
    )

    # unread_only filter.
    only_unread = client.get(
        "/users/me/notifications", headers=headers, params={"unread_only": True}
    ).json()
    assert only_unread["total"] == 1
    assert only_unread["items"][0]["id"] == n2

    # Mark all read.
    marked = client.patch("/users/me/notifications/read-all", headers=headers)
    assert marked.status_code == 200
    assert (
        client.get("/users/me/notifications/unread-count", headers=headers).json()[
            "unread_count"
        ]
        == 0
    )

    # Delete one, then clear the rest.
    deleted = client.delete(f"/users/me/notifications/{n1}", headers=headers)
    assert deleted.status_code == 200
    cleared = client.delete("/users/me/notifications", headers=headers)
    assert cleared.status_code == 200
    assert (
        client.get("/users/me/notifications", headers=headers).json()["total"] == 0
    )


def test_notification_access_control(client):
    owner_email, owner_headers = _new_user(client)
    n1, _ = _seed_notifications(owner_email)

    # A different user must not see the owner's notification.
    _, other_headers = _new_user(client)
    assert (
        client.get(f"/users/me/notifications/{n1}", headers=other_headers).status_code
        == 404
    )
    assert (
        client.patch(f"/users/me/notifications/{n1}/read", headers=other_headers).status_code
        == 404
    )

    # The owner can read it.
    resp = client.get(f"/users/me/notifications/{n1}", headers=owner_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["id"] == n1


# ---------------------------------------------------------------------------
# Admin-only /users CRUD
# ---------------------------------------------------------------------------


def test_users_crud_requires_admin(client):
    from app.models.user import User

    email, headers = _new_user(client)

    # A regular user is forbidden from the management endpoints.
    assert client.get("/users/", headers=headers).status_code == 403
    assert client.get("/users/1", headers=headers).status_code == 403
    assert client.post("/users/", headers=headers, json={}).status_code == 403

    # Promote to admin (role is read from the DB, not the token).
    with SessionLocal() as session:
        user = session.query(User).filter(User.email == email).first()
        user.role = "admin"
        session.commit()

    resp = client.get("/users/", headers=headers)
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)

    # Verify admin read access by id (the list endpoint is paginated, so a
    # fresh user may sit beyond the default limit).
    user_id = client.get("/users/me", headers=headers).json()["id"]
    fetched = client.get(f"/users/{user_id}", headers=headers)
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["email"] == email

    me = client.get("/users/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["role"] == "admin"


# ---------------------------------------------------------------------------
# Phase 7 — COLLECT_PASSPORT public-launch policy
# ---------------------------------------------------------------------------


def test_register_drops_passport_when_collection_disabled(client, monkeypatch):
    # Phase 7 public-launch PII policy: with COLLECT_PASSPORT=false the API
    # never stores a passport number even when the client sends one.
    from app.core.config import settings

    monkeypatch.setattr(settings, "COLLECT_PASSPORT", False)
    email = _unique_email()
    resp = client.post("/auth/register", json=_user_payload(email))
    assert resp.status_code == 201, resp.text
    assert resp.json()["user"]["passport_number"] is None

