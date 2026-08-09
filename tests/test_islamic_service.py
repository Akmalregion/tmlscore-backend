"""Unit tests for the Islamic finance service (Phase 4/5).

Covers the pure calculators (Murabaha / Ijara quotes), the halal product
catalogue, contract persistence and the Shariah-awareness snapshot assembled
from the user's own data (riba loans, haram-flagged spends, zakat payments).
"""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import Base
from app.models import User  # noqa: F401  (registers every model on Base.metadata)
from app.models.loan import Loan
from app.schemas.transaction import TransactionCreate
from app.services.islamic_service import (
    create_contract,
    get_shariah_status,
    list_contracts,
    list_halal_products,
    quote_ijara,
    quote_murabaha,
)
from app.services.transaction_service import create_transaction
from app.services.zakat_service import record_zakat_payment

# 100,000,000 UZS asset.
ASSET = Decimal("100000000")
RENTAL = Decimal("500000")
# 85g * 1,200,000 UZS/gram default reference price.
NISAB = Decimal("102000000")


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
        email=f"islamic{user_id}@test.io",
        phone="+998901234567",
        birth_date=date(1995, 5, 10),
        passport_number=f"HI{user_id:08d}",
        monthly_income=5_000_000,
        employment_status="employed",
    )
    db.add(user)
    db.commit()
    return user


def _add_income(db, user_id: int, amount: str) -> None:
    create_transaction(
        db,
        user_id,
        TransactionCreate(
            amount=Decimal(amount),
            transaction_type="income",
            merchant_name="Salary",
        ),
    )


# --- Pure calculators -------------------------------------------------------


def test_quote_murabaha_discloses_markup_and_fully_amortizes():
    quote = quote_murabaha(ASSET, Decimal("10"), 12)

    assert quote["asset_value"] == ASSET
    assert quote["markup_pct"] == Decimal("10")
    assert quote["markup_amount"] == Decimal("10000000.00")
    assert quote["total_amount"] == Decimal("110000000.00")
    assert quote["installments"] == 12
    assert len(quote["schedule"]) == 12
    # The schedule fully amortizes to zero.
    assert quote["schedule"][-1]["balance"] == 0
    # Sum of all installments equals the total amount.
    total_paid = sum(row["installment"] for row in quote["schedule"])
    assert total_paid == quote["total_amount"]


def test_quote_murabaha_zero_markup_keeps_cost_plus():
    quote = quote_murabaha(ASSET, Decimal("0"), 6)
    assert quote["markup_amount"] == Decimal("0.00")
    assert quote["total_amount"] == ASSET
    assert len(quote["schedule"]) == 6


def test_quote_ijara_rental_plus_ownership_fee():
    quote = quote_ijara(ASSET, 24, RENTAL)

    assert quote["lease_term_months"] == 24
    assert quote["rental_monthly"] == RENTAL
    # 24 * 500,000 rent + 1% ownership transfer fee (1,000,000).
    assert quote["total_amount"] == Decimal("13000000.00")
    assert len(quote["schedule"]) == 24
    # The ownership fee is charged once, on the final period.
    assert quote["schedule"][-1]["ownership_fee"] == Decimal("1000000.00")
    assert quote["schedule"][0]["ownership_fee"] == Decimal("0")


def test_list_halal_products_catalogue_complete_for_every_lang():
    for lang in ("uz", "ru", "en"):
        products = list_halal_products(lang)
        assert {p["code"] for p in products} == {"murabaha", "ijara", "zakat"}
        assert all(p["available"] for p in products)
        assert all(p["name"] for p in products)
        assert all(p["shariah_basis"] for p in products)


# --- Contract persistence ---------------------------------------------------


def test_create_murabaha_contract_persists(db):
    user = _create_user(db)

    contract = create_contract(
        db,
        user,
        {
            "product_type": "murabaha",
            "asset_name": "Avtomobil",
            "asset_value": ASSET,
            "markup_pct": Decimal("10"),
            "installments": 12,
            "advance_payment": Decimal("0"),
        },
    )

    assert contract.id is not None
    assert contract.product_type == "murabaha"
    assert contract.status == "draft"
    assert contract.total_amount == Decimal("110000000.00")
    assert contract.installment_amount == Decimal("9166666.67")
    assert contract.remaining_balance == Decimal("110000000.00")

    items, total = list_contracts(db, user.id)
    assert total == 1
    assert items[0].asset_name == "Avtomobil"


def test_create_ijara_contract_persists(db):
    user = _create_user(db)

    contract = create_contract(
        db,
        user,
        {
            "product_type": "ijara",
            "asset_name": "Uy",
            "asset_value": ASSET,
            "lease_term_months": 24,
            "rental_monthly": RENTAL,
            "advance_payment": Decimal("2000000"),
        },
    )

    assert contract.product_type == "ijara"
    assert contract.rental_monthly == RENTAL
    assert contract.lease_term_months == 24
    assert contract.total_amount == Decimal("13000000.00")
    assert contract.remaining_balance == Decimal("11000000.00")


def test_contracts_are_scoped_per_user(db):
    first = _create_user(db, 1)
    second = _create_user(db, 2)

    create_contract(
        db,
        first,
        {
            "product_type": "murabaha",
            "asset_name": "Noutbuk",
            "asset_value": Decimal("10000000"),
            "markup_pct": Decimal("5"),
            "installments": 6,
        },
    )

    items, total = list_contracts(db, second.id)
    assert total == 0
    assert items == []


# --- Shariah-awareness snapshot ---------------------------------------------


def test_shariah_status_baseline_for_empty_user(db):
    user = _create_user(db)

    status = get_shariah_status(db, user, lang="uz")

    assert status["riba_exposure"] is False
    assert status["riba_note"] != ""
    assert status["haram_spend_count"] == 0
    assert status["haram_spend_total"] == Decimal("0")
    assert status["halal_ratio"] is None
    assert status["compliance_score"] == 60
    assert status["nisab_met"] is False
    assert status["note"] != ""


def test_shariah_status_flags_active_interest_loan(db):
    user = _create_user(db)
    db.add(
        Loan(
            user_id=user.id,
            loan_amount=Decimal("5000000"),
            interest_rate=Decimal("18"),
            loan_term_months=12,
            status="active",
        )
    )
    db.commit()

    status = get_shariah_status(db, user, lang="en")

    assert status["riba_exposure"] is True
    assert status["compliance_score"] == 25  # 60 - 35 riba penalty


def test_shariah_status_ignores_closed_loan(db):
    user = _create_user(db)
    db.add(
        Loan(
            user_id=user.id,
            loan_amount=Decimal("5000000"),
            interest_rate=Decimal("18"),
            loan_term_months=12,
            status="closed",
        )
    )
    db.commit()

    status = get_shariah_status(db, user, lang="en")
    assert status["riba_exposure"] is False
    assert status["compliance_score"] == 60


def test_shariah_status_counts_haram_spends(db):
    user = _create_user(db)
    create_transaction(
        db,
        user.id,
        TransactionCreate(
            amount=Decimal("50000"),
            transaction_type="expense",
            merchant_name="Grand Casino",
            category="O'yin-kulgi",
        ),
    )

    status = get_shariah_status(db, user, lang="uz")

    assert status["haram_spend_count"] == 1
    assert status["compliance_score"] == 40  # 60 - 20 haram penalty


def test_shariah_status_zakat_bonus_when_paid_and_nisab_met(db):
    user = _create_user(db)
    _add_income(db, user.id, "200000000")  # net assets > 102M nisab
    record_zakat_payment(db, user.id, Decimal("5000000"), date.today().year)

    status = get_shariah_status(db, user, lang="ru")

    assert status["nisab_met"] is True
    assert status["zakat_due"] == Decimal("5000000.00")  # 200M * 2.5%
    assert status["zakat_paid"] == Decimal("5000000")
    assert status["zakat_remaining"] == Decimal("0")
    assert status["compliance_score"] == 75  # 60 + 15 zakat bonus


def test_shariah_status_no_bonus_without_payment(db):
    user = _create_user(db)
    _add_income(db, user.id, "200000000")  # nisab met, but nothing recorded

    status = get_shariah_status(db, user, lang="uz")

    assert status["nisab_met"] is True
    assert status["zakat_paid"] == Decimal("0")
    assert status["compliance_score"] == 60


