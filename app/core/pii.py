"""Optional Fernet encryption helpers for passport PII at rest.

Values stored with the ``enc:v1:`` prefix are ciphertext. Anything else is
treated as legacy plaintext so existing rows remain readable. Re-encrypt on
the next write path once a key is configured.

Fernet is non-deterministic: encrypted values do not preserve uniqueness for
identity lookups. Login is email-based; duplicate-passport checks still match
plaintext leftovers. Deterministic encryption / HMAC-indexed lookup is a
follow-up. Production requires ``PII_ENCRYPTION_KEY``; development may leave
it empty (values stay plaintext when collection is on).
"""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken

ENC_PREFIX = "enc:v1:"


def _fernet_or_none(key: str | None) -> Fernet | None:
    """Build a Fernet instance from the configured key, or None if unset."""
    if not key:
        return None
    # Accept either a str or bytes urlsafe-base64 key.
    raw = key.encode("ascii") if isinstance(key, str) else key
    return Fernet(raw)


def encrypt_optional(value: str | None, key: str | None = None) -> str | None:
    """Encrypt a passport (or similar) value for storage.

    Returns ``None`` for empty input. Already-prefixed ciphertext is returned
    unchanged. When *key* (or ``settings.PII_ENCRYPTION_KEY``) is empty the
    plaintext is stored as-is — development convenience only.
    """
    if value is None or value == "":
        return None
    if value.startswith(ENC_PREFIX):
        return value

    if key is None:
        from app.core.config import settings

        key = settings.PII_ENCRYPTION_KEY

    fernet = _fernet_or_none(key)
    if fernet is None:
        return value

    token = fernet.encrypt(value.encode("utf-8")).decode("ascii")
    return f"{ENC_PREFIX}{token}"


def decrypt_optional(value: str | None, key: str | None = None) -> str | None:
    """Decrypt a stored passport value for API responses.

    Legacy plaintext (no ``enc:v1:`` prefix) is returned unchanged. Missing key
    with ciphertext raises ``ValueError`` so misconfiguration is loud rather
    than silently returning ciphertext to clients.
    """
    if value is None or value == "":
        return None
    if not value.startswith(ENC_PREFIX):
        return value

    if key is None:
        from app.core.config import settings

        key = settings.PII_ENCRYPTION_KEY

    fernet = _fernet_or_none(key)
    if fernet is None:
        raise ValueError(
            "Encrypted PII is present but PII_ENCRYPTION_KEY is not configured"
        )

    token = value[len(ENC_PREFIX) :].encode("ascii")
    try:
        return fernet.decrypt(token).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Failed to decrypt PII value") from exc


def is_encrypted(value: str | None) -> bool:
    """Return True when *value* carries the ``enc:v1:`` ciphertext prefix."""
    return bool(value) and value.startswith(ENC_PREFIX)
