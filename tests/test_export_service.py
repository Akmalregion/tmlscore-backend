"""Unit tests for the export service's pure CSV writers."""

from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace

from app.services.export_service import (
    score_history_to_csv,
    transactions_to_csv,
)


def _txn(**overrides):
    base = dict(
        id=1,
        transaction_date=datetime(2026, 8, 5, 12, 30),
        transaction_type="expense",
        amount=Decimal("12500.00"),
        currency="UZS",
        merchant_name="Korzinka, Oshxona",
        category_ref=None,
        category="Oziq-ovqat",
        card=None,
        description=None,
        source="manual",
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def test_transactions_csv_has_bom_and_header():
    csv_text = transactions_to_csv([_txn()])
    assert csv_text.startswith("\ufeff")
    header = csv_text.splitlines()[0].lstrip("\ufeff")
    assert "id" in header and "summa" in header and "kategoriya" in header


def test_transactions_csv_rows_escaped():
    csv_text = transactions_to_csv([_txn()])
    # A merchant with a comma must be quoted by the CSV writer.
    assert '"Korzinka, Oshxona"' in csv_text
    assert "12500.00" in csv_text
    assert "Oziq-ovqat" in csv_text


def test_transactions_csv_uses_card_last4():
    card = SimpleNamespace(last4="8821")
    csv_text = transactions_to_csv([_txn(card=card)])
    assert "8821" in csv_text


def test_score_history_csv_oldest_first_with_bom():
    snapshots = [
        SimpleNamespace(
            id=2,
            score_date=datetime(2026, 8, 6).date(),
            score=672,
            risk_level="medium",
            model_version="rule-v1",
            calculated_at=datetime(2026, 8, 6, 10, 0),
        ),
        SimpleNamespace(
            id=1,
            score_date=datetime(2026, 7, 6).date(),
            score=645,
            risk_level="medium",
            model_version="rule-v1",
            calculated_at=datetime(2026, 7, 6, 10, 0),
        ),
    ]
    csv_text = score_history_to_csv(snapshots)
    assert csv_text.startswith("\ufeff")
    lines = csv_text.splitlines()
    assert len(lines) == 3  # header + 2 rows
    # Oldest snapshot appears first (id=1 before id=2).
    assert lines[1].startswith("1,")
    assert lines[2].startswith("2,")
    assert "672" in csv_text and "645" in csv_text
