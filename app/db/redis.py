"""Redis client factory and dependency.

Redis is used for rate limiting, caching and background-job coordination.
The client is created lazily on first use; ``Redis.from_url`` does not open a
connection until the first command is executed, so importing this module is
safe even when Redis is temporarily unavailable.
"""

from functools import lru_cache

from redis import Redis

from app.core.config import settings


@lru_cache(maxsize=1)
def get_redis() -> Redis:
    """Return a cached Redis client backed by a connection pool."""
    return Redis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
        socket_timeout=5,
        socket_connect_timeout=5,
    )


# Module-level singleton for non-DI usage (e.g. background workers).
redis_client = get_redis()
