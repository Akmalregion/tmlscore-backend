"""Unit tests for the Phase 5 governance workflow (Islamic contracts).

Covers the financing-contract status machine end to end at the service layer:
legal/illegal transitions, role enforcement (user vs admin), ownership
isolation, mandatory review note on rejection, the immutable audit trail on
every transition, and the admin review queue.
"""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import Base
from app.models import User  # noqa: F401  (registers every model on Base.metadata)
from app.models.audit_log import AuditLog
from app.services.islamic_service import (
    CONTRACT_ENTITY_TYPE,
    ContractTransitionError,
    admin_transition_contract,
    cancel_contract,
    create_contract,
    list_all_contracts,
    list_contract_history,
    submit_contract,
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


def _make_user(db, user_id: int = 1, role: str = "user") -> User:
    user = User(
        first_name="Test",
        last_name="User",
        email=f"gov{user_id}@test.io",
        phone=f"+9989012345{user_id % 10}",
        birth_date=date(1995, 5, 10),
        passport_number=f"AB{user_id:08d}",
        monthly_income=5_000_000,
        employment_status="employed",
        role=role,
    )
    db.add(user)
    db.commit()
    return user


def _make_contract(db, user: User):
    return create_contract(
        db,
        user,
        {
            "product_type": "murabaha",
            "asset_name": "Noutbuk",
            "asset_value": Decimal("10000000"),
            "markup_pct": Decimal("5"),
            "installments": 6,
        },
    )


def _audit_rows(db, contract_id: int) -> list[AuditLog]:
    return list(
        db.scalars(
            select(AuditLog)
            .where(
                AuditLog.entity_type == CONTRACT_ENTITY_TYPE,
                AuditLog.entity_id == contract_id,
            )
            .order_by(AuditLog.id.desc())
        )
    )


# --- Legal / illegal transitions --------------------------------------------


def test_submit_draft_to_submitted_is_legal(db):
    user = _make_user(db)
    contract = _make_contract(db, user)

    updated = submit_contract(db, contract, user)

    assert updated.status == "submitted"
    assert updated.reviewer_id is None
    assert updated.review_note is None


def test_submit_from_submitted_is_illegal(db):
    user = _make_user(db)
    contract = _make_contract(db, user)
    submit_contract(db, contract, user)

    with pytest.raises(ContractTransitionError):
        submit_contract(db, contract, user)
    assert contract.status == "submitted"


def test_cancel_from_draft_and_submitted_is_legal(db):
    user = _make_user(db)

    draft = _make_contract(db, user)
    cancelled_draft = cancel_contract(db, draft, user)
    assert cancelled_draft.status == "cancelled"

    submitted = _make_contract(db, user)
    submit_contract(db, submitted, user)
    cancelled_submitted = cancel_contract(db, submitted, user)
    assert cancelled_submitted.status == "cancelled"


def test_cancel_from_approved_is_illegal(db):
    user = _make_user(db)
    admin = _make_user(db, user_id=2, role="admin")
    contract = _make_contract(db, user)
    submit_contract(db, contract, user)
    admin_transition_contract(db, contract, admin, "under_review")
    admin_transition_contract(db, contract, admin, "approved_sim")

    with pytest.raises(ContractTransitionError):
        cancel_contract(db, contract, user)


def test_admin_under_review_from_submitted_is_legal(db):
    user = _make_user(db)
    admin = _make_user(db, user_id=2, role="admin")
    contract = _make_contract(db, user)
    submit_contract(db, contract, user)

    updated = admin_transition_contract(db, contract, admin, "under_review")

    assert updated.status == "under_review"
    assert updated.reviewer_id == admin.id
    assert updated.review_note is None


def test_admin_under_review_from_draft_is_illegal(db):
    user = _make_user(db)
    admin = _make_user(db, user_id=2, role="admin")
    contract = _make_contract(db, user)

    with pytest.raises(ContractTransitionError):
        admin_transition_contract(db, contract, admin, "under_review")
    assert contract.status == "draft"


def test_admin_approve_requires_under_review(db):
    user = _make_user(db)
    admin = _make_user(db, user_id=2, role="admin")
    contract = _make_contract(db, user)
    submit_contract(db, contract, user)

    with pytest.raises(ContractTransitionError):
        admin_transition_contract(db, contract, admin, "approved_sim")


def test_admin_reject_requires_note(db):
    user = _make_user(db)
    admin = _make_user(db, user_id=2, role="admin")
    contract = _make_contract(db, user)
    submit_contract(db, contract, user)
    admin_transition_contract(db, contract, admin, "under_review")

    with pytest.raises(ContractTransitionError):
        admin_transition_contract(db, contract, admin, "rejected")
    with pytest.raises(ContractTransitionError):
        admin_transition_contract(db, contract, admin, "rejected", note="   ")
    assert contract.status == "under_review"

    rejected = admin_transition_contract(
        db, contract, admin, "rejected", note="Hujjatlar to'liq emas"
    )
    assert rejected.status == "rejected"
    assert rejected.review_note == "Hujjatlar to'liq emas"
    assert rejected.reviewer_id == admin.id


def test_full_approval_flow_sets_reviewer_and_note(db):
    user = _make_user(db)
    admin = _make_user(db, user_id=2, role="admin")
    contract = _make_contract(db, user)
    submit_contract(db, contract, user)
    admin_transition_contract(db, contract, admin, "under_review")

    approved = admin_transition_contract(
        db, contract, admin, "approved_sim", note="Illustrative approval"
    )

    assert approved.status == "approved_sim"
    assert approved.reviewer_id == admin.id
    assert approved.review_note == "Illustrative approval"


# --- Roles ------------------------------------------------------------------


def test_regular_user_cannot_approve(db):
    user = _make_user(db)
    other = _make_user(db, user_id=2)  # regular user, not admin
    contract = _make_contract(db, user)
    submit_contract(db, contract, user)

    with pytest.raises(PermissionError):
        admin_transition_contract(db, contract, other, "under_review")


def test_user_cannot_transition_another_users_contract(db):
    owner = _make_user(db)
    intruder = _make_user(db, user_id=2)
    contract = _make_contract(db, owner)

    with pytest.raises(PermissionError):
        submit_contract(db, contract, intruder)
    with pytest.raises(PermissionError):
        cancel_contract(db, contract, intruder)


def test_unknown_admin_action_rejected(db):
    user = _make_user(db)
    admin = _make_user(db, user_id=2, role="admin")
    contract = _make_contract(db, user)
    submit_contract(db, contract, user)

    with pytest.raises(ContractTransitionError):
        admin_transition_contract(db, contract, admin, "bless")


# --- Audit trail ------------------------------------------------------------


def test_every_transition_writes_audit_entry(db):
    user = _make_user(db)
    admin = _make_user(db, user_id=2, role="admin")
    contract = _make_contract(db, user)

    submit_contract(db, contract, user)
    admin_transition_contract(db, contract, admin, "under_review")
    admin_transition_contract(db, contract, admin, "approved_sim")

    rows = _audit_rows(db, contract.id)
    assert [r.action for r in rows] == [
        "contract_approve_sim",
        "contract_under_review",
        "contract_submit",
    ]
    assert all(r.entity_type == CONTRACT_ENTITY_TYPE for r in rows)
    assert all(r.entity_id == contract.id for r in rows)
    assert all(r.user_id is not None for r in rows)

    submit = next(r for r in rows if r.action == "contract_submit")
    assert submit.details == {
        "contract_id": contract.id,
        "from_status": "draft",
        "to_status": "submitted",
        "note": None,
    }

    approve = next(r for r in rows if r.action == "contract_approve_sim")
    assert approve.details["from_status"] == "under_review"
    assert approve.details["to_status"] == "approved_sim"
    assert approve.user_id == admin.id


def test_audit_trail_is_immutable_sequence_newest_first(db):
    user = _make_user(db)
    contract = _make_contract(db, user)
    submit_contract(db, contract, user)

    history = list_contract_history(db, contract.id)
    assert len(history) == 1
    assert history[0].action == "contract_submit"


def test_rejected_contract_audit_keeps_note(db):
    user = _make_user(db)
    admin = _make_user(db, user_id=2, role="admin")
    contract = _make_contract(db, user)
    submit_contract(db, contract, user)
    admin_transition_contract(db, contract, admin, "under_review")
    admin_transition_contract(db, contract, admin, "rejected", note="Not enough data")

    reject = _audit_rows(db, contract.id)[0]
    assert reject.action == "contract_reject"
    assert reject.details["note"] == "Not enough data"
    assert reject.details["from_status"] == "under_review"
    assert reject.details["to_status"] == "rejected"


# --- Admin review queue -----------------------------------------------------


def test_list_all_contracts_is_admin_review_queue(db):
    owner_a = _make_user(db)
    owner_b = _make_user(db, user_id=2)
    contract_a = _make_contract(db, owner_a)
    _make_contract(db, owner_b)
    submit_contract(db, contract_a, owner_a)

    items, total = list_all_contracts(db)
    assert total == 2
    assert {c.user_id for c in items} == {owner_a.id, owner_b.id}

    submitted, submitted_total = list_all_contracts(db, status="submitted")
    assert submitted_total == 1
    assert [c.id for c in submitted] == [contract_a.id]
    assert submitted[0].status == "submitted"
