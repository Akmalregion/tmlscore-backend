"""Repository for payment cards.

Every card belongs to exactly one user, so all reads/writes are scoped by
``user_id``. The repository also enforces the single-default invariant by
offering ``clear_defaults`` used before promoting another card.
"""

from sqlalchemy.orm import Session

from app.models.payment_card import PaymentCard
from app.repositories.base import BaseRepository


class CardRepository(BaseRepository[PaymentCard]):
    """Persistence operations for payment cards, scoped per user."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, PaymentCard)

    def list_for_user(self, user_id: int) -> list[PaymentCard]:
        """Return the user's cards, defaults first, then newest first."""
        return (
            self.db.query(PaymentCard)
            .filter(PaymentCard.user_id == user_id)
            .order_by(
                PaymentCard.is_default.desc(),
                PaymentCard.created_at.desc(),
                PaymentCard.id.desc(),
            )
            .all()
        )

    def count_for_user(self, user_id: int) -> int:
        """Count the user's cards."""
        return (
            self.db.query(PaymentCard.id)
            .filter(PaymentCard.user_id == user_id)
            .count()
        )

    def get_for_user(self, user_id: int, card_id: int) -> PaymentCard | None:
        """Return one card only when it belongs to the user."""
        return (
            self.db.query(PaymentCard)
            .filter(
                PaymentCard.id == card_id,
                PaymentCard.user_id == user_id,
            )
            .first()
        )

    def clear_defaults(self, user_id: int) -> None:
        """Unmark every card of the user as default (before promoting one)."""
        cards = self.list_for_user(user_id)
        for card in cards:
            if card.is_default:
                card.is_default = False
        self.db.commit()

    def count_linked_transactions(self, card_id: int) -> int:
        """Return how many transactions are currently linked to a card."""
        from app.models.transaction import Transaction

        return (
            self.db.query(Transaction.id)
            .filter(Transaction.card_id == card_id)
            .count()
        )
