"""Unit tests for the dispute-service validation (no database).

Validation failures raise before any persistence work happens, so these tests
run with a fake session that fails the test the moment the repository is
touched. Happy-path creation, listing and ownership isolation are covered by
the PostgreSQL-backed integration module.
"""

import pytest

from app.services.dispute_service import (
    DisputeValidationError,
    create_dispute,
    list_disputes,
)


class _FakeDb:
    """A session stand-in; any real database call fails the test."""

    def __getattr__(self, name):  # pragma: no cover - only reached on bugs
        raise AssertionError(f"database accessed during validation: {name}")


def test_invalid_type_raises_before_db():
    with pytest.raises(DisputeValidationError, match="type must be one of"):
        create_dispute(
            _FakeDb(), 1, dispute_type="not_a_real_type", description="hello"
        )


def test_blank_description_raises_before_db():
    with pytest.raises(DisputeValidationError, match="description is required"):
        create_dispute(
            _FakeDb(), 1, dispute_type="incorrect_transaction", description="   "
        )


def test_overlong_description_raises_before_db():
    with pytest.raises(DisputeValidationError, match="too long"):
        create_dispute(_FakeDb(), 1, dispute_type="other", description="x" * 4001)


def test_invalid_status_filter_raises_before_db():
    with pytest.raises(DisputeValidationError, match="status must be one of"):
        list_disputes(_FakeDb(), 1, status="CLOSED")
