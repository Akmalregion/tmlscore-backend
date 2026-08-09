"""Zakat calculator endpoints: /zakat.

``GET /zakat/calculate`` returns the user's current zakat obligation based on
their account balance, savings goals and outstanding debts: 2.5% of net assets,
always calculated. The 85g-gold nisab is returned for reference.

Phase 4 (Zakat depth) adds the payment records:
- ``POST /zakat/records`` — mark a zakat payment as paid for a period year,
- ``GET /zakat/records`` — list the user's recorded payments,
- ``GET /zakat/annual`` — due / paid / remaining for the current period plus
  the kambag'al (poor-share) figure.
"""

from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.zakat import (
    ZakatAnnualRead,
    ZakatPaymentCreate,
    ZakatPaymentList,
    ZakatPaymentRead,
    ZakatRead,
)
from app.services.zakat_service import (
    calculate_zakat,
    list_zakat_payments,
    record_zakat_payment,
    zakat_annual_summary,
)

router = APIRouter(prefix="/zakat", tags=["zakat"])


@router.get("/calculate", response_model=ZakatRead)
def zakat_calculate_endpoint(
    gold_price_per_gram: Decimal | None = Query(
        default=None, alias="gold_price_per_gram"
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ZakatRead:
    """Return the user's current zakat obligation."""
    return ZakatRead(
        **calculate_zakat(db, current_user.id, gold_price_per_gram)
    )


@router.post(
    "/records",
    response_model=ZakatPaymentRead,
    status_code=status.HTTP_201_CREATED,
)
def zakat_record_payment(
    payload: ZakatPaymentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ZakatPaymentRead:
    """Record a zakat payment as paid for the given period year."""
    payment = record_zakat_payment(
        db,
        current_user.id,
        payload.amount,
        payload.period_year,
        payload.notes,
    )
    return ZakatPaymentRead(
        id=payment.id,
        amount=payment.amount,
        period_year=payment.period_year,
        paid_at=payment.paid_at,
        notes=payment.notes,
    )


@router.get("/records", response_model=ZakatPaymentList)
def zakat_list_records(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ZakatPaymentList:
    """List the user's recorded zakat payments, newest-first."""
    items, total = list_zakat_payments(db, current_user.id, skip=skip, limit=limit)
    return ZakatPaymentList(
        total=total,
        items=[
            ZakatPaymentRead(
                id=p.id,
                amount=p.amount,
                period_year=p.period_year,
                paid_at=p.paid_at,
                notes=p.notes,
            )
            for p in items
        ],
    )


@router.get("/annual", response_model=ZakatAnnualRead)
def zakat_annual_endpoint(
    period_year: int | None = Query(default=None, ge=2000, le=2100),
    gold_price_per_gram: Decimal | None = Query(
        default=None, alias="gold_price_per_gram"
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ZakatAnnualRead:
    """Return the zakat period summary (due / paid / remaining / poor-share)."""
    import datetime

    year = period_year or datetime.date.today().year
    return ZakatAnnualRead(
        **zakat_annual_summary(db, current_user.id, year, gold_price_per_gram)
    )
