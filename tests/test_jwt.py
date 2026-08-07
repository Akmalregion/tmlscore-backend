from jose import jwt

from app.auth.jwt import create_access_token, verify_access_token
from app.core.config import settings


def test_create_access_token_has_sub_and_exp():
    token = create_access_token({"sub": "42"})
    payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    assert payload["sub"] == "42"
    assert "exp" in payload


def test_verify_access_token_valid():
    token = create_access_token({"sub": "42"})
    payload = verify_access_token(token)
    assert payload is not None
    assert payload["sub"] == "42"


def test_verify_access_token_invalid():
    assert verify_access_token("not-a-valid-token") is None
