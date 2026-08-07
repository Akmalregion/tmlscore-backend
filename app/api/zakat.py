"""Zakat calculator endpoints: /zakat.

``GET /zakat/calculate`` returns the user's current zakat obligation based on
their account balance, savings goals and outstanding debts: 2.5% of net assets,
always calculated. The 85g-gold nisab is returned for reference.
"""

from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.zakat import ZakatRead
from app.services.zakat_service import calculate_zakat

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
