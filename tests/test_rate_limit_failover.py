"""Rate-limit store error behaviour: fail-open in dev, fail-closed in production."""

import pytest
from fastapi import HTTPException
from fastapi import Request

from app.core import rate_limit as rate_limit_mod
from app.core.config import settings
from app.core.rate_limit import MemoryRateLimitStore, RateLimiter


class _BrokenStore:
    def incr_and_get(self, key: str, ttl: int) -> tuple[int, int]:
        raise RuntimeError("redis down")


def _fake_request() -> Request:
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/",
        "raw_path": b"/",
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 12345),
        "server": ("test", 80),
    }
    return Request(scope)


def test_fail_open_outside_production(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "development")
    limiter = RateLimiter(store=_BrokenStore())
    # Must not raise — request is allowed.
    limiter.check(_fake_request(), "login_ip", limit=1, window=60)


def test_fail_closed_in_production(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    limiter = RateLimiter(store=_BrokenStore())
    with pytest.raises(HTTPException) as exc_info:
        limiter.check(_fake_request(), "login_ip", limit=1, window=60)
    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == "Service temporarily unavailable"


def test_memory_store_still_enforces_429(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "development")
    limiter = RateLimiter(store=MemoryRateLimitStore())
    req = _fake_request()
    limiter.check(req, "unit", limit=2, window=60)
    limiter.check(req, "unit", limit=2, window=60)
    with pytest.raises(HTTPException) as exc_info:
        limiter.check(req, "unit", limit=2, window=60)
    assert exc_info.value.status_code == 429


def test_module_singleton_store_can_be_swapped(monkeypatch):
    """Existing integration tests replace rate_limiter.store — keep that contract."""
    monkeypatch.setattr(settings, "APP_ENV", "development")
    original = rate_limit_mod.rate_limiter.store
    try:
        rate_limit_mod.rate_limiter.store = _BrokenStore()
        rate_limit_mod.rate_limiter.check(_fake_request(), "swap", 1, 60)
    finally:
        rate_limit_mod.rate_limiter.store = original
