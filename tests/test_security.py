"""Security hardening tests: production SECRET_KEY rejection and response headers."""

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.auth.security import hash_password, verify_password
from app.core.config import Settings
from app.main import app

client = TestClient(app)


def test_hash_password_returns_long_hash():
    hashed = hash_password("SuperSecret123!")
    assert isinstance(hashed, str)
    assert len(hashed) > 30


def test_verify_password_correct():
    hashed = hash_password("SuperSecret123!")
    assert verify_password("SuperSecret123!", hashed) is True


def test_verify_password_wrong():
    hashed = hash_password("SuperSecret123!")
    assert verify_password("WrongPassword", hashed) is False


# --- Production SECRET_KEY guard (Phase 1) ---


def test_production_rejects_placeholder_secret():
    with pytest.raises(ValidationError):
        Settings(
            APP_ENV="production",
            SECRET_KEY="change_this_to_a_long_random_secret_key",
        )


def test_production_rejects_short_secret():
    with pytest.raises(ValidationError):
        Settings(APP_ENV="production", SECRET_KEY="too-short")


def test_production_accepts_long_random_secret():
    pii_key = Fernet.generate_key().decode()
    settings = Settings(
        APP_ENV="production",
        SECRET_KEY="x" * 64,
        PII_ENCRYPTION_KEY=pii_key,
    )
    assert settings.SECRET_KEY == "x" * 64
    assert settings.PII_ENCRYPTION_KEY == pii_key


def test_development_allows_default_secret():
    settings = Settings(
        APP_ENV="development",
        SECRET_KEY="change_this_to_a_long_random_secret_key",
    )
    assert settings.APP_ENV == "development"


# --- Baseline security headers (Phase 1) ---


def test_security_headers_present_on_every_response():
    resp = client.get("/")
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["referrer-policy"] == "strict-origin-when-cross-origin"


def test_security_headers_present_on_api_responses():
    resp = client.get("/health")
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"


def test_hsts_sent_in_production(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "APP_ENV", "production")
    resp = client.get("/")
    assert (
        resp.headers["strict-transport-security"]
        == "max-age=31536000; includeSubDomains"
    )



# --- Production must not leak service tokens in JSON ---


def test_forgot_password_detail_omitted_shape_in_production(monkeypatch):
    """Mirror forgot-password response shaping without hitting the database."""
    from app.auth.router import _service_token_for_response
    from app.core.config import settings
    from app.schemas.auth import MessageResponse

    monkeypatch.setattr(settings, "APP_ENV", "production")
    exposed = _service_token_for_response("reset-secret-token")
    body = MessageResponse(
        message="If this email is registered, a reset link has been sent",
        detail={"reset_token": exposed} if exposed else None,
    )
    dumped = body.model_dump()
    assert dumped["detail"] is None
    assert "reset_token" not in (dumped.get("detail") or {})


def test_forgot_password_detail_present_in_development(monkeypatch):
    from app.auth.router import _service_token_for_response
    from app.core.config import settings
    from app.schemas.auth import MessageResponse

    monkeypatch.setattr(settings, "APP_ENV", "development")
    exposed = _service_token_for_response("reset-secret-token")
    body = MessageResponse(
        message="If this email is registered, a reset link has been sent",
        detail={"reset_token": exposed} if exposed else None,
    )
    assert body.detail == {"reset_token": "reset-secret-token"}
