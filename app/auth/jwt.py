"""JWT access tokens and short-lived service tokens.

Two kinds of tokens are produced here:

* **Access tokens** (``type=access``) — short-lived JWTs returned to clients
  after login/refresh. They carry ``sub`` (user id) and ``role``.
* **Service tokens** (``type=email_verify`` / ``type=password_reset``) —
  short-lived one-purpose JWTs exchanged for a one-time action.
"""

from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt

from app.core.config import settings


def create_access_token(data: dict) -> str:
    """Create a short-lived JWT access token.

    ``data`` must contain ``sub`` (user id) and should contain ``role``.
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    to_encode.update({"exp": expire, "type": "access"})

    return jwt.encode(
        to_encode,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )


def verify_access_token(token: str) -> dict | None:
    """Decode and validate an access token; return its claims or None."""
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
    except JWTError:
        return None

    if payload.get("type") != "access":
        return None

    return payload


def create_service_token(user_id: int, token_type: str, expires_minutes: int) -> str:
    """Create a short-lived JWT for email verification or password reset."""
    expire = datetime.now(timezone.utc) + timedelta(minutes=expires_minutes)
    return jwt.encode(
        {"sub": str(user_id), "type": token_type, "exp": expire},
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )


def decode_service_token(token: str, token_type: str) -> int | None:
    """Validate a service token and return the user id, or None if invalid."""
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
    except JWTError:
        return None

    if payload.get("type") != token_type:
        return None

    try:
        return int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        return None