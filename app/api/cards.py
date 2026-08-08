"""Card Management endpoints: /cards.

Ownership-scoped like every other module: the authenticated user can only
read/mutate their own cards. The module integrates tightly with the existing
transactions engine (cards link to transactions via ``card_id``) and the AI
layer (analytics, health score, insights, smart notifications).

Security note: only ``last4`` is collected/stored — full PANs never touch the
system. Freeze/lock/limits are TMLScore state placeholders until the bank-API
integration lands; the UI explicitly labels them as simulations.
"""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.repositories.card_repository import CardRepository
from app.schemas.auth import MessageResponse
from app.schemas.card import (
    CardAdoptResponse,
    CardAnalytics,
    CardCreate,
    CardList,
    CardNotificationsResponse,
    CardRead,
    CardUpdate,
)
from app.schemas.transaction import TransactionList
from app.services.card_service import (
    CardValidationError,
    _cards_to_read,
    _to_read,
    adopt_unlinked_transactions,
    create_card,
    delete_card,
    get_card_analytics,
    get_card,
    list_card_transactions,
    list_cards,
    send_smart_notifications,
    set_default,
    set_status,
    update_card,
)

router = APIRouter(prefix="/cards", tags=["cards"])

# Security actions map to the stored card status field. Until a bank API is
# connected these only simulate the issuer-side behaviour inside TMLScore.
SECURITY_ACTIONS = {
    "freeze": "frozen",
    "unfreeze": "active",
    "lock": "locked",
    "unlock": "active",
}


def _require_card(card_id: int, db: Session, user_id: int):
    """Return the user's card or raise 404."""
    card = get_card(db, user_id, card_id)
    if card is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Karta topilmadi",
        )
    return card


def _card_read(db: Session, card) -> CardRead:
    """Serialize a card with its computed linked-transaction count."""
    count = CardRepository(db).count_linked_transactions(card.id)
    return CardRead(**_to_read(card, count))


@router.get("", response_model=CardList)
def read_cards(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List all of the user's cards (defaults first, newest first)."""
    cards = list_cards(db, current_user.id)
    return CardList(total=len(cards), items=_cards_to_read(db, current_user.id, cards))


@router.post("", response_model=CardRead, status_code=status.HTTP_201_CREATED)
def create_card_endpoint(
    payload: CardCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Link a new card (only last4; the PAN is never collected)."""
    try:
        card = create_card(db, current_user.id, payload)
    except CardValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _card_read(db, card)


@router.get("/{card_id}", response_model=CardRead)
def read_card(
    card_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return one card with its linked-transaction count."""
    card = _require_card(card_id, db, current_user.id)
    return _card_read(db, card)


@router.patch("/{card_id}", response_model=CardRead)
def update_card_endpoint(
    card_id: int,
    payload: CardUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Partially update a card (rename, limits, security flags, status)."""
    _require_card(card_id, db, current_user.id)
    try:
        card = update_card(db, current_user.id, card_id, payload)
    except CardValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _card_read(db, card)


@router.delete("/{card_id}", response_model=MessageResponse)
def delete_card_endpoint(
    card_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete a card. Linked transactions stay (card link is cleared)."""
    if not delete_card(db, current_user.id, card_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Karta topilmadi"
        )
    return MessageResponse(message="Karta o'chirildi")


@router.post("/{card_id}/freeze", response_model=CardRead)
def freeze_card(
    card_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Freeze the card (simulated until the bank API integration lands)."""
    return _security_action("freeze", card_id, db, current_user.id)


@router.post("/{card_id}/unfreeze", response_model=CardRead)
def unfreeze_card(
    card_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Unfreeze the card (simulated until the bank API integration lands)."""
    return _security_action("unfreeze", card_id, db, current_user.id)


@router.post("/{card_id}/lock", response_model=CardRead)
def lock_card(
    card_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Lock the card (simulated until the bank API integration lands)."""
    return _security_action("lock", card_id, db, current_user.id)


@router.post("/{card_id}/unlock", response_model=CardRead)
def unlock_card(
    card_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Unlock the card (simulated until the bank API integration lands)."""
    return _security_action("unlock", card_id, db, current_user.id)


def _security_action(action: str, card_id: int, db: Session, user_id: int):
    """Apply a freeze/unfreeze/lock/unlock transition and return the card."""
    card = set_status(db, user_id, card_id, SECURITY_ACTIONS[action])
    if card is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Karta topilmadi"
        )
    return _card_read(db, card)


@router.post("/{card_id}/adopt", response_model=CardAdoptResponse)
def adopt_transactions(
    card_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Link every currently-unlinked transaction of the user to this card."""
    linked = adopt_unlinked_transactions(db, current_user.id, card_id)
    if linked < 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Karta topilmadi"
        )
    return CardAdoptResponse(card_id=card_id, linked_count=linked)


@router.get("/{card_id}/analytics", response_model=CardAnalytics)
def read_card_analytics(
    card_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Full AI analytics for one card: spending, categories, health, insights."""
    analytics = get_card_analytics(db, current_user.id, card_id)
    if analytics is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Karta topilmadi"
        )
    return CardAnalytics(**analytics)


@router.get("/{card_id}/transactions", response_model=TransactionList)
def read_card_transactions(
    card_id: int,
    transaction_type: str | None = Query(default=None, description="income | expense"),
    search: str | None = Query(default=None, max_length=255),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Paginated, filterable history of the card's linked transactions."""
    result = list_card_transactions(
        db,
        current_user.id,
        card_id,
        skip=skip,
        limit=limit,
        transaction_type=transaction_type,
        search=search,
        date_from=date_from,
        date_to=date_to,
    )
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Karta topilmadi"
        )
    items, total = result
    return TransactionList(total=total, items=items)


@router.post("/{card_id}/send-notifications", response_model=CardNotificationsResponse)
def send_notifications(
    card_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Generate smart notifications from the card's AI insights (deduplicated)."""
    sent = send_smart_notifications(db, current_user.id, card_id)
    if sent < 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Karta topilmadi"
        )
    return CardNotificationsResponse(card_id=card_id, sent_count=sent)

