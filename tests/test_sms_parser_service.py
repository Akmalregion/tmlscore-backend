"""Unit tests for the SMS parser service.

Covers the pure parsing layer (Uzcard/Humo/Click/Payme detection, amounts,
merchants, balances) and the persistence path (``parse_and_create_transaction``)
on an in-memory SQLite database, including duplicate protection.
"""

from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import Base
from app.models import User  # noqa: F401  (registers every model on Base.metadata)
from app.services.sms_parser_service import (
    SMSParseError,
    parse_and_create_transaction,
    parse_preview,
    parse_sms,
)


UZCARD_EXPENSE = (
    "UZCARD 8600****5678. XARID. Summa: 45 000.00 so'm. "
    "QOLDIQ: 250 000.00. 12.03.2025 14:05 Korzinka"
)
HUMO_INCOME = (
    "HUMO. PUL KELIB TUSHDI. Summa: 1 000 000.00 UZS. "
    "8600****1234. QOLDIQ: 3 000 000.00."
)
CLICK_EXPENSE = (
    "Click. To'lov amalga oshirildi. Magazin: Korzinka. Summa: 50 000.00 UZS."
)
PAYME_EXPENSE = (
    "PAYME. O'TKAZMA. Kompaniya: Ucell. Summa: 10 000.00 so'm."
)


@pytest.fixture()
def db():
    """Fresh SQLite in-memory session for every test."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()

    yield session

    session.close()
    engine.dispose()


def _create_user(db, user_id: int = 1) -> User:
    user = User(
        first_name="Test",
        last_name="User",
        email="sms@test.io",
        phone="+998901234567",
        birth_date=date(1995, 5, 10),
        passport_number=f"EF{user_id:08d}",
        monthly_income=5_000_000,
        employment_status="employed",
    )
    db.add(user)
    db.commit()
    return user


# ---------------------------------------------------------------------------
# Pure parsing
# ---------------------------------------------------------------------------


def test_parse_uzcard_expense():
    parsed = parse_sms(UZCARD_EXPENSE)
    assert parsed.provider == "uzcard"
    assert parsed.transaction_type == "expense"
    assert parsed.amount == Decimal("45000")
    assert parsed.balance_after == Decimal("250000")
    assert parsed.card_last4 == "5678"
    assert parsed.transaction_date == datetime(2025, 3, 12, 14, 5)


def test_parse_humo_income():
    parsed = parse_sms(HUMO_INCOME)
    assert parsed.provider == "humo"
    assert parsed.transaction_type == "income"
    assert parsed.amount == Decimal("1000000")
    assert parsed.balance_after == Decimal("3000000")
    assert parsed.card_last4 == "1234"


def test_parse_click_extracts_magazin_merchant():
    parsed = parse_sms(CLICK_EXPENSE)
    assert parsed.provider == "click"
    assert parsed.transaction_type == "expense"
    assert parsed.amount == Decimal("50000")
    assert parsed.merchant_name == "Korzinka"


def test_parse_payme_extracts_company_merchant():
    parsed = parse_sms(PAYME_EXPENSE)
    assert parsed.provider == "payme"
    assert parsed.transaction_type == "expense"
    assert parsed.amount == Decimal("10000")
    assert parsed.merchant_name == "Ucell"


def test_parse_empty_text_raises():
    with pytest.raises(SMSParseError):
        parse_sms("   ")


def test_parse_missing_amount_raises():
    with pytest.raises(SMSParseError):
        parse_sms("UZCARD. XARID. QOLDIQ: 250 000.00.")


def test_parse_unrecognised_type_raises():
    # Amount is present but neither income nor expense keywords match.
    with pytest.raises(SMSParseError):
        parse_sms("UZCARD. Summa: 45 000.00 so'm. Tushuntirish xabari.")


def test_parse_preview_never_raises():
    ok = parse_preview(UZCARD_EXPENSE)
    assert ok["success"] is True
    assert ok["parsed"] is not None

    bad = parse_preview("bu bank sms emas")
    assert bad["success"] is False
    assert bad["parsed"] is None
    assert bad["message"]


# ---------------------------------------------------------------------------
# Persistence path
# ---------------------------------------------------------------------------


def test_parse_and_create_transaction_persists(db):
    user = _create_user(db)
    result = parse_and_create_transaction(db, user.id, UZCARD_EXPENSE)

    assert result["success"] is True
    assert result["transaction_id"] is not None

    from app.repositories.transaction_repository import TransactionRepository

    txn = TransactionRepository(db).get_for_user(user.id, result["transaction_id"])
    assert txn is not None
    assert txn.amount == Decimal("45000")
    assert txn.transaction_type == "expense"
    assert txn.source == "sms"


def test_duplicate_sms_is_skipped(db):
    user = _create_user(db)
    first = parse_and_create_transaction(db, user.id, UZCARD_EXPENSE)
    assert first["transaction_id"] is not None

    second = parse_and_create_transaction(db, user.id, UZCARD_EXPENSE)
    assert second["success"] is True
    assert second["transaction_id"] is None  # duplicate skipped
    assert "dublikat" in second["message"].lower()
