"""Passport PII encryption-at-rest helpers and settings guards."""

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.core.pii import ENC_PREFIX, decrypt_optional, encrypt_optional, is_encrypted
from app.crud.user import _passport_from_store, _passport_to_store


@pytest.fixture()
def fernet_key() -> str:
    return Fernet.generate_key().decode()


def test_encrypt_decrypt_roundtrip(fernet_key):
    cipher = encrypt_optional("AA1234567", key=fernet_key)
    assert cipher is not None
    assert cipher.startswith(ENC_PREFIX)
    assert is_encrypted(cipher)
    assert decrypt_optional(cipher, key=fernet_key) == "AA1234567"


def test_encrypt_optional_none_and_empty(fernet_key):
    assert encrypt_optional(None, key=fernet_key) is None
    assert encrypt_optional("", key=fernet_key) is None


def test_legacy_plaintext_passthrough_on_decrypt(fernet_key):
    assert decrypt_optional("AA1234567", key=fernet_key) == "AA1234567"
    assert not is_encrypted("AA1234567")


def test_already_encrypted_not_double_wrapped(fernet_key):
    once = encrypt_optional("AA1234567", key=fernet_key)
    twice = encrypt_optional(once, key=fernet_key)
    assert once == twice


def test_encrypt_without_key_stores_plaintext():
    # Explicit empty key → plaintext (development convenience).
    assert encrypt_optional("AA1234567", key="") == "AA1234567"
    assert encrypt_optional("BB9999999", key="") == "BB9999999"


def test_decrypt_ciphertext_without_key_raises():
    key = Fernet.generate_key().decode()
    cipher = encrypt_optional("AA1234567", key=key)
    with pytest.raises(ValueError, match="PII_ENCRYPTION_KEY"):
        decrypt_optional(cipher, key="")


def test_production_requires_pii_encryption_key():
    with pytest.raises(ValidationError):
        Settings(APP_ENV="production", SECRET_KEY="x" * 64, PII_ENCRYPTION_KEY="")


def test_production_rejects_invalid_pii_key():
    with pytest.raises(ValidationError):
        Settings(
            APP_ENV="production",
            SECRET_KEY="x" * 64,
            PII_ENCRYPTION_KEY="not-a-fernet-key",
        )


def test_production_accepts_valid_pii_key(fernet_key):
    cfg = Settings(
        APP_ENV="production",
        SECRET_KEY="x" * 64,
        PII_ENCRYPTION_KEY=fernet_key,
    )
    assert cfg.PII_ENCRYPTION_KEY == fernet_key


def test_development_allows_empty_pii_key():
    cfg = Settings(APP_ENV="development", PII_ENCRYPTION_KEY="")
    assert cfg.APP_ENV == "development"


def test_passport_to_store_encrypts_when_collection_on(monkeypatch, fernet_key):
    monkeypatch.setattr(settings, "COLLECT_PASSPORT", True)
    monkeypatch.setattr(settings, "PII_ENCRYPTION_KEY", fernet_key)
    stored = _passport_to_store("AA1234567")
    assert stored is not None
    assert stored.startswith(ENC_PREFIX)
    assert _passport_from_store(stored) == "AA1234567"


def test_passport_to_store_drops_when_collection_off(monkeypatch, fernet_key):
    monkeypatch.setattr(settings, "COLLECT_PASSPORT", False)
    monkeypatch.setattr(settings, "PII_ENCRYPTION_KEY", fernet_key)
    assert _passport_to_store("AA1234567") is None


def test_passport_from_store_legacy_plaintext(monkeypatch):
    monkeypatch.setattr(settings, "PII_ENCRYPTION_KEY", "")
    assert _passport_from_store("AA1234567") == "AA1234567"
