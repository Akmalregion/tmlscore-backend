"""Islamic Finance endpoints: /islamic (Phase 4).

Shariah-conscious, education-first endpoints:
- ``GET /islamic/shariah-status`` — the user's compliance snapshot (riba
  exposure, haram-flagged spends, zakat due/paid/remaining, 0-100 score);
- ``GET /islamic/products`` — the educational halal product catalogue;
- ``GET /islamic/murabaha/calculator`` and ``/ijara/calculator`` — pure
  cost-plus / lease-to-own quotes with full payment schedules;
- ``GET/POST /islamic/contracts`` — planning-only financing contract records
  (no real money is moved; always marked as an estimate/education).

All endpoints are ownership-scoped to the authenticated user.
"""

from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.islamic import (
    FinancingContractCreate,
    FinancingContractList,
    FinancingContractRead,
    IjaraQuoteRead,
    MurabahaQuoteRead,
    ShariahStatusRead,
)
from app.services.islamic_service import (
    create_contract,
    get_shariah_status,
    list_contracts,
    list_halal_products,
    quote_ijara,
    quote_murabaha,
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
        items=[
            FinancingContractRead(
                id=c.id,
                product_type=c.product_type,
                status=c.status,
                asset_name=c.asset_name,
                asset_value=c.asset_value,
                markup_pct=c.markup_pct,
                markup_amount=c.markup_amount,
                total_amount=c.total_amount,
                installments=c.installments,
                installment_amount=c.installment_amount,
                rental_monthly=c.rental_monthly,
                lease_term_months=c.lease_term_months,
                advance_payment=c.advance_payment,
                remaining_balance=c.remaining_balance,
                start_date=c.start_date,
                created_at=c.created_at,
            )
            for c in items
        ],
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
    return FinancingContractRead(
        id=c.id,
        product_type=c.product_type,
        status=c.status,
        asset_name=c.asset_name,
        asset_value=c.asset_value,
        markup_pct=c.markup_pct,
        markup_amount=c.markup_amount,
        total_amount=c.total_amount,
        installments=c.installments,
        installment_amount=c.installment_amount,
        rental_monthly=c.rental_monthly,
        lease_term_months=c.lease_term_months,
        advance_payment=c.advance_payment,
        remaining_balance=c.remaining_balance,
        start_date=c.start_date,
        created_at=c.created_at,
    )
