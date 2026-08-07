"""Opaque rotating refresh tokens.

Refresh tokens are high-entropy random strings that are never stored in plain
text: only their SHA-256 digest is persisted, and the plaintext value is
returned to the client exactly once at issue time. A fresh token replaces the
previous one on every ``/auth/refresh`` call (rotation), which limits the
damage of token leakage.
"""

import hashlib
import secrets


def generate_refresh_token() -> str:
    """Return a new cryptographically secure refresh token (URL-safe)."""
    return secrets.token_urlsafe(64)


def hash_refresh_token(token: str) -> str:
    """Return the SHA-256 hex digest used for storage and lookup.

    The digest is deterministic so it can be used as a unique index for fast
    revocation lookups, while still protecting the plaintext value at rest.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
