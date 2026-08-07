from app.auth.security import hash_password, verify_password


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
