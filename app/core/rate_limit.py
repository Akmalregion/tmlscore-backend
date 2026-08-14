"""Redis-backed fixed-window rate limiting with env-aware store fallback.

Design notes
------------
* The limiter uses a fixed-window counter keyed by ``prefix:client_ip:extra``.
* Redis is the primary store. When Redis is unreachable at check time:
  - **development / test** — FAIL OPEN (log a warning, allow the request) so a
    transient cache outage never locks developers out of the platform.
  - **production** — FAIL CLOSED (HTTP 503 "Service temporarily unavailable")
    so auth endpoints are not left unprotected when Redis is down.
* Tests and local runs without Redis can inject ``MemoryRateLimitStore`` by
  replacing ``rate_limiter.store``.
"""

import logging
import time
from collections.abc import Callable
from typing import Protocol

from fastapi import HTTPException, Request, status

from app.db.redis import get_redis

logger = logging.getLogger(__name__)


class RateLimitStore(Protocol):
    """Backend contract: increment a key and report the current window state."""

    def incr_and_get(self, key: str, ttl: int) -> tuple[int, int]:
        """Return (current count, remaining seconds in the window)."""
        ...


class RedisRateLimitStore:
    """Fixed-window rate limit store backed by Redis (atomic INCR + TTL)."""

    def __init__(self, client) -> None:
        self.client = client

    def incr_and_get(self, key: str, ttl: int) -> tuple[int, int]:
        pipe = self.client.pipeline()
        pipe.incr(key)
        pipe.ttl(key)
        count, remaining = pipe.execute()
        if remaining < 0:
            # New or previously expired key: (re)arm the window.
            self.client.expire(key, ttl)
            remaining = ttl
        return count, remaining


class MemoryRateLimitStore:
    """In-process store used for tests and as a last-resort fallback."""

    def __init__(self) -> None:
        self._counts: dict[str, int] = {}
        self._starts: dict[str, float] = {}

    def incr_and_get(self, key: str, ttl: int) -> tuple[int, int]:
        now = time.monotonic()
        if self._starts.get(key, 0.0) + ttl < now:
            self._counts[key] = 0
            self._starts[key] = now
        self._counts[key] += 1
        remaining = max(1, int(ttl - (now - self._starts[key])))
        return self._counts[key], remaining


class RateLimiter:
    """Fixed-window limiter. Fail-open in dev; fail-closed in production."""

    def __init__(self, store: RateLimitStore | None = None, enabled: bool = True) -> None:
        self.enabled = enabled
        try:
            self.store = store or RedisRateLimitStore(get_redis())
        except Exception:  # noqa: BLE001 - never break startup on Redis issues
            self.store = MemoryRateLimitStore()

    def _client_ip(self, request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def check(
        self,
        request: Request,
        prefix: str,
        limit: int,
        window: int,
        extra: str = "",
    ) -> None:
        """Increment the counter and raise HTTP 429 when the limit is exceeded.

        Store errors: allow the request outside production; raise 503 in
        production so rate-limited endpoints are not left unprotected.
        """
        if not self.enabled:
            return

        key = f"rl:{prefix}:{self._client_ip(request)}:{extra}"
        try:
            count, remaining = self.store.incr_and_get(key, window)
        except Exception:  # noqa: BLE001 - env-aware fail-open / fail-closed
            # Import lazily so unit tests can monkeypatch settings without
            # depending on import order of this module.
            from app.core.config import settings

            if settings.APP_ENV == "production":
                logger.error(
                    "Rate-limit store unavailable in production; rejecting request",
                    exc_info=True,
                )
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Service temporarily unavailable",
                )
            logger.warning(
                "Rate-limit store unavailable; request allowed",
                exc_info=True,
            )
            return

        if count > limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests",
                headers={"Retry-After": str(remaining)},
            )


# Module-level singleton used across the app. Tests may replace `.store`.
rate_limiter = RateLimiter()


def ip_rate_limit(prefix: str, limit: int, window: int) -> Callable:
    """Return a FastAPI dependency that rate-limits by client IP."""

    def dependency(request: Request) -> None:
        rate_limiter.check(request, prefix, limit, window)

    return dependency
