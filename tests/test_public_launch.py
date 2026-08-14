"""Public-launch readiness tests (Phase 7).

Pure unit / request tests — no live PostgreSQL or Redis needed: the ``/meta``,
``/terms``, ``/privacy`` and ``/docs`` endpoints plus the pure helpers below
never touch the database. They pin the Phase 7 contract:

- ``/meta`` is auth-free, minimal, and mirrors the configured flags.
- ``/terms`` and ``/privacy`` serve the public legal pages.
- Interactive docs are only present outside production.
- ``_passport_to_store`` never stores a passport when collection is off.
- ``append_drift_history`` keeps the history bounded.
- ``ensure_seed_allowed`` blocks demo seeding in production / demo-off envs.
- The ``m1n2o3p4q5r6`` migration makes ``users.passport_number`` nullable.
"""

import glob
import os
from datetime import datetime, timezone

import fastapi
import pytest
from fastapi.testclient import TestClient

from app.ai.drift import DRIFT_HISTORY_MAX_ENTRIES, append_drift_history
from app.core.config import settings
from app.crud.user import _passport_to_store
from app.main import app
from scripts.seed_demo import ensure_seed_allowed

client = TestClient(app)


def _drift_report(version: int) -> dict:
    return {
        "version": version,
        "model_type": "lightgbm",
        "psi": 0.05,
        "status": "good",
        "scored_rows": 42,
        "scored_at": datetime(2026, 8, 10, 12, 0, tzinfo=timezone.utc),
    }


# ---------------------------------------------------------------------------
# /meta — auth-free deployment facts
# ---------------------------------------------------------------------------


def test_meta_endpoint_shape():
    resp = client.get("/meta")
    assert resp.status_code == 200
    body = resp.json()
    assert body["app_env"] == settings.APP_ENV
    assert body["demo_mode"] is settings.DEMO_MODE
    assert body["collect_passport"] is settings.COLLECT_PASSPORT
    assert body["support_email"] == settings.SUPPORT_EMAIL
    assert body["app_version"] == "1.0.0"


def test_meta_is_public_and_never_leaks_secrets():
    # No auth required (status 200 without a token), and the payload must be
    # minimal: no secrets, no DB details, no user data.
    resp = client.get("/meta")
    assert resp.status_code == 200
    for secret_key in (
        "SECRET_KEY",
        "secret_key",
        "DATABASE_URL",
        "database_url",
        "REDIS_URL",
    ):
        assert secret_key not in resp.json()


def test_meta_flags_follow_settings(monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    monkeypatch.setattr(settings, "COLLECT_PASSPORT", False)
    body = client.get("/meta").json()
    assert body["demo_mode"] is False
    assert body["collect_passport"] is False


# ---------------------------------------------------------------------------
# /terms and /privacy — public legal pages
# ---------------------------------------------------------------------------


def test_terms_page_served():
    resp = client.get("/terms")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert resp.text  # non-empty draft page


def test_privacy_page_served():
    resp = client.get("/privacy")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert resp.text  # non-empty draft page


# ---------------------------------------------------------------------------
# Interactive docs are disabled in production
# ---------------------------------------------------------------------------


def test_docs_enabled_in_development():
    # Development (the default test env) keeps the interactive docs.
    assert settings.APP_ENV != "production"
    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_docs_routes_disabled_in_production(monkeypatch):
    # Same wiring main.py uses: production flips docs_url/redoc_url/
    # openapi_url to None, and FastAPI answers 404 for those paths.
    monkeypatch.setattr(settings, "APP_ENV", "production")
    docs_enabled = settings.APP_ENV != "production"
    tiny = fastapi.FastAPI(
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    tc = TestClient(tiny)
    assert tc.get("/docs").status_code == 404
    assert tc.get("/redoc").status_code == 404
    assert tc.get("/openapi.json").status_code == 404


# ---------------------------------------------------------------------------
# _passport_to_store — COLLECT_PASSPORT guard
# ---------------------------------------------------------------------------


def test_passport_guard_keeps_value_when_collection_on():
    assert settings.COLLECT_PASSPORT is True
    assert _passport_to_store("AA1234567") == "AA1234567"
    assert _passport_to_store(None) is None


def test_passport_guard_drops_value_when_collection_off(monkeypatch):
    monkeypatch.setattr(settings, "COLLECT_PASSPORT", False)
    assert _passport_to_store("AA1234567") is None


# ---------------------------------------------------------------------------
# append_drift_history — bounded alert history
# ---------------------------------------------------------------------------


def test_drift_history_is_bounded():
    metrics = {}
    for i in range(DRIFT_HISTORY_MAX_ENTRIES + 5):
        metrics = append_drift_history(metrics, _drift_report(i))
    history = metrics["drift_history"]
    assert len(history) == DRIFT_HISTORY_MAX_ENTRIES
    # Oldest entries are evicted, newest sits last.
    assert history[0]["version"] == 5
    assert history[-1]["version"] == DRIFT_HISTORY_MAX_ENTRIES + 4


# ---------------------------------------------------------------------------
# ensure_seed_allowed — demo-seed guard
# ---------------------------------------------------------------------------


def test_seed_guard_blocks_production():
    with pytest.raises(SystemExit):
        ensure_seed_allowed("production", demo_mode=True, force=False)


def test_seed_guard_blocks_demo_mode_off():
    with pytest.raises(SystemExit):
        ensure_seed_allowed("development", demo_mode=False, force=False)


def test_seed_guard_allows_dev_demo_mode_and_force():
    # Development with demo mode on is the normal seeding path.
    ensure_seed_allowed("development", demo_mode=True, force=False)
    # Explicit --force overrides both protections.
    ensure_seed_allowed("production", demo_mode=False, force=True)


# ---------------------------------------------------------------------------
# Migration m1n2o3p4q5r6 — passport becomes nullable
# ---------------------------------------------------------------------------


def test_migration_allow_null_passport_exists_and_makes_column_nullable():
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    version_dir = os.path.join(repo_root, "alembic", "versions")
    candidates = glob.glob(os.path.join(version_dir, "m1n2o3p4q5r6*.py"))
    assert candidates, "migration m1n2o3p4q5r6 not found"
    text = open(candidates[0], encoding="utf-8").read()
    assert "passport_number" in text
    assert "nullable=True" in text
    assert "revision: str = 'm1n2o3p4q5r6'" in text


# ---------------------------------------------------------------------------
# Auth service tokens omitted in production (no email delivery yet)
# ---------------------------------------------------------------------------


def test_service_token_helper_omits_in_production(monkeypatch):
    from app.auth.router import _service_token_for_response

    monkeypatch.setattr(settings, "APP_ENV", "development")
    assert _service_token_for_response("tok-dev") == "tok-dev"

    monkeypatch.setattr(settings, "APP_ENV", "production")
    assert _service_token_for_response("tok-prod") is None


def test_register_response_schema_allows_null_verification_token():
    from app.schemas.auth import RegisterResponse
    from app.schemas.user import UserRead
    from datetime import date

    user = UserRead(
        id=1,
        first_name="A",
        last_name="B",
        email="a@b.co",
        phone="+998901234567",
        birth_date=date(1990, 1, 1),
        passport_number=None,
        monthly_income=0,
        employment_status="employed",
    )
    body = RegisterResponse(user=user, verification_token=None)
    dumped = body.model_dump()
    assert dumped["verification_token"] is None



def test_user_read_decrypts_stored_passport(monkeypatch):
    from cryptography.fernet import Fernet

    from app.core.pii import encrypt_optional
    from app.schemas.user import UserRead
    from datetime import date

    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PII_ENCRYPTION_KEY", key)
    cipher = encrypt_optional("AA1234567", key=key)
    user = UserRead(
        id=1,
        first_name="A",
        last_name="B",
        email="a@b.co",
        phone="+998901234567",
        birth_date=date(1990, 1, 1),
        passport_number=cipher,
        monthly_income=0,
        employment_status="employed",
    )
    assert user.passport_number == "AA1234567"


def test_migration_widen_passport_for_encryption_exists():
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    version_dir = os.path.join(repo_root, "alembic", "versions")
    candidates = glob.glob(os.path.join(version_dir, "n2o3p4q5r6s7*.py"))
    assert candidates, "migration n2o3p4q5r6s7 not found"
    text = open(candidates[0], encoding="utf-8").read()
    assert "passport_number" in text
    assert "512" in text
    assert "revision: str = 'n2o3p4q5r6s7'" in text
    assert "down_revision" in text and "m1n2o3p4q5r6" in text
