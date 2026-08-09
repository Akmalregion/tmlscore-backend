"""Islamic Finance endpoints: /islamic (Phase 4) + governance workflow (Phase 5).

Shariah-conscious, education-first endpoints:
- ``GET /islamic/shariah-status`` — the user's compliance snapshot (riba
  exposure, haram-flagged spends, zakat due/paid/remaining, 0-100 score);
- ``GET /islamic/products`` — the educational halal product catalogue;
- ``GET /islamic/murabaha/calculator`` and ``/ijara/calculator`` — pure
  cost-plus / lease-to-own quotes with full payment schedules;
- ``GET/POST /islamic/contracts`` — planning-only financing contract records
  (no real money is moved; always marked as an estimate/education).

Phase 5 governance workflow (internal + simulated, never bank/fatwa/funding):
- user: ``GET /islamic/contracts/{id}``, ``POST .../submit``, ``.../cancel``,
  ``GET .../history`` (own contracts only);
- admin: ``GET /islamic/admin/contracts`` (review queue, filter by status) and
  ``POST /islamic/admin/contracts/{id}/transition``
  (under_review | approved_sim | rejected — rejection requires a note).

All endpoints are ownership-scoped to the authenticated user.
"""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user, require_roles
from app.db.database import get_db
from app.models.financing_contract import FinancingContract
from app.models.user import User
from app.schemas.islamic import (
    AdminFinancingContractList,
    AdminFinancingContractRead,
    ContractHistoryEntry,
    ContractHistoryList,
    FinancingContractCreate,
    FinancingContractList,
    FinancingContractRead,
    FinancingContractTransition,
    IjaraQuoteRead,
    MurabahaQuoteRead,
    ShariahStatusRead,
)
from app.services.islamic_service import (
    ContractTransitionError,
    admin_transition_contract,
    cancel_contract,
    contract_to_dict,
    create_contract,
    get_contract,
    get_shariah_status,
    list_all_contracts,
    list_contract_history,
    list_contracts,
    list_halal_products,
    quote_ijara,
    quote_murabaha,
    submit_contract,
)
from app.schemas.islamic import IslamicProductRead

router = APIRouter(prefix="/islamic", tags=["islamic"])


@router.get("/shariah-status", response_model=ShariahStatusRead)
def shariah_status_endpoint(
    lang: str = Query(default="uz", pattern="^(uz|ru|en)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ShariahStatusRead:
    """Return the user's Shariah-awareness snapshot (educational)."""
    return ShariahStatusRead(**get_shariah_status(db, current_user, lang=lang))


@router.get("/products", response_model=list[IslamicProductRead])
def islamic_products_endpoint(
    lang: str = Query(default="uz", pattern="^(uz|ru|en)$"),
) -> list[IslamicProductRead]:
    """Return the educational halal product catalogue."""
    return [IslamicProductRead(**p) for p in list_halal_products(lang=lang)]


@router.get("/murabaha/calculator", response_model=MurabahaQuoteRead)
def murabaha_calculator_endpoint(
    asset_value: Decimal = Query(gt=0),
    markup_pct: Decimal = Query(default=Decimal("0"), ge=0, le=100),
    installments: int = Query(default=12, ge=2, le=120),
) -> MurabahaQuoteRead:
    """Murabaha quote: cost + disclosed markup in fixed installments."""
    return MurabahaQuoteRead(**quote_murabaha(asset_value, markup_pct, installments))


@router.get("/ijara/calculator", response_model=IjaraQuoteRead)
def ijara_calculator_endpoint(
    asset_value: Decimal = Query(gt=0),
    lease_term_months: int = Query(default=12, ge=1, le=120),
    rental_monthly: Decimal = Query(gt=0),
    ownership_fee_pct: Decimal = Query(
        default=Decimal("0.01"), ge=0, le=10, alias="ownership_fee_pct"
    ),
) -> IjaraQuoteRead:
    """Ijara (lease-to-own) quote: rental stream + ownership transfer fee."""
    return IjaraQuoteRead(
        **quote_ijara(
            asset_value,
            lease_term_months,
            rental_monthly,
            ownership_fee_pct,
        )
    )


@router.get("/contracts", response_model=FinancingContractList)
def islamic_contracts_list(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FinancingContractList:
    """List the user's planning-only halal financing contracts."""
    items, total = list_contracts(db, current_user.id, skip=skip, limit=limit)
    return FinancingContractList(
        total=total,
        items=[FinancingContractRead(**contract_to_dict(c)) for c in items],
    )


@router.post(
    "/contracts",
    response_model=FinancingContractRead,
    status_code=status.HTTP_201_CREATED,
)
def islamic_contracts_create(
    payload: FinancingContractCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FinancingContractRead:
    """Record a planning-only halal financing contract."""
    c = create_contract(db, current_user, payload.model_dump())
    return FinancingContractRead(**contract_to_dict(c))


# --- Phase 5: governance workflow -------------------------------------------


def _resolve_contract(db: Session, contract_id: int, user: User) -> FinancingContract:
    """Fetch one contract, visible only to its owner (or any admin)."""
    contract = get_contract(db, contract_id)
    if contract is None or (contract.user_id != user.id and user.role != "admin"):
        raise HTTPException(status_code=404, detail="Contract not found")
    return contract


@router.get("/contracts/{contract_id}", response_model=FinancingContractRead)
def islamic_contracts_get(
    contract_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FinancingContractRead:
    """View one financing contract (own contract, or any contract for admins)."""
    return FinancingContractRead(
        **contract_to_dict(_resolve_contract(db, contract_id, current_user))
    )


@router.post("/contracts/{contract_id}/submit", response_model=FinancingContractRead)
def islamic_contracts_submit(
    contract_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FinancingContractRead:
    """Submit an own draft for internal review (draft -> submitted).

    Submission is not an application to any bank — it only enters the
    platform's simulated review queue.
    """
    contract = _resolve_contract(db, contract_id, current_user)
    try:
        updated = submit_contract(db, contract, current_user)
    except ContractTransitionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return FinancingContractRead(**contract_to_dict(updated))


@router.post("/contracts/{contract_id}/cancel", response_model=FinancingContractRead)
def islamic_contracts_cancel(
    contract_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FinancingContractRead:
    """Cancel an own draft/submitted contract (-> cancelled)."""
    contract = _resolve_contract(db, contract_id, current_user)
    try:
        updated = cancel_contract(db, contract, current_user)
    except ContractTransitionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return FinancingContractRead(**contract_to_dict(updated))


@router.get("/contracts/{contract_id}/history", response_model=ContractHistoryList)
def islamic_contracts_history(
    contract_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ContractHistoryList:
    """Audit trail for one contract (owner or admin); newest first, immutable."""
    _resolve_contract(db, contract_id, current_user)
    entries = list_contract_history(db, contract_id)
    return ContractHistoryList(
        total=len(entries),
        items=[
            ContractHistoryEntry(
                id=e.id,
                action=e.action,
                user_id=e.user_id,
                from_status=(e.details or {}).get("from_status"),
                to_status=(e.details or {}).get("to_status"),
                note=(e.details or {}).get("note"),
                created_at=e.created_at,
            )
            for e in entries
        ],
    )


@router.get("/admin/contracts", response_model=AdminFinancingContractList)
def islamic_admin_contracts_list(
    status: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
) -> AdminFinancingContractList:
    """List every financing contract (admin review queue), filterable by status."""
    try:
        items, total = list_all_contracts(db, status=status, skip=skip, limit=limit)
    except ContractTransitionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return AdminFinancingContractList(
        total=total,
        items=[
            AdminFinancingContractRead(
                **contract_to_dict(c),
                owner_email=c.user.email,
                owner_name=f"{c.user.first_name} {c.user.last_name}".strip(),
            )
            for c in items
        ],
    )


@router.post(
    "/admin/contracts/{contract_id}/transition",
    response_model=FinancingContractRead,
)
def islamic_admin_transition(
    contract_id: int,
    payload: FinancingContractTransition,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
) -> FinancingContractRead:
    """Admin review decision: under_review | approved_sim | rejected.

    ``approved_sim`` is a **simulated** product decision only — it is never a
    bank approval, a fatwa or funding. Rejection requires a review note.
    """
    contract = _resolve_contract(db, contract_id, admin)
    try:
        updated = admin_transition_contract(
            db, contract, admin, payload.action, note=payload.note
        )
    except ContractTransitionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return FinancingContractRead(**contract_to_dict(updated))
