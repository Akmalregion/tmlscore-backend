"""Net worth endpoints: /net-worth.

Authenticated users read their own assets, liabilities and net worth
(ownership-scoped: the computation is always run against the current user).
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.net_worth import NetWorth
from app.services.net_worth_service import compute_net_worth

router = APIRouter(prefix="/net-worth", tags=["net-worth"])


@router.get("", response_model=NetWorth)
def net_worth(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> NetWorth:
    """Return the current user's assets, liabilities and net worth."""
    return NetWorth(**compute_net_worth(db, current_user.id))
