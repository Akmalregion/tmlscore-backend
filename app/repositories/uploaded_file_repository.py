"""Repository for uploaded files (CSV import history), scoped per user."""

from sqlalchemy.orm import Session

from app.models.uploaded_file import UploadedFile
from app.repositories.base import BaseRepository


class UploadedFileRepository(BaseRepository[UploadedFile]):
    """Persistence operations for uploaded import files."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, UploadedFile)

    def list_for_user(
        self,
        user_id: int,
        *,
        skip: int = 0,
        limit: int = 50,
    ) -> list[UploadedFile]:
        """Return the user's import history, newest first."""
        return (
            self.db.query(UploadedFile)
            .filter(UploadedFile.user_id == user_id)
            .order_by(UploadedFile.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def count_for_user(self, user_id: int) -> int:
        """Return the number of the user's import files."""
        return (
            self.db.query(UploadedFile.id)
            .filter(UploadedFile.user_id == user_id)
            .count()
        )

    def get_for_user(self, user_id: int, file_id: int) -> UploadedFile | None:
        """Return one import file only when it belongs to the user."""
        return (
            self.db.query(UploadedFile)
            .filter(
                UploadedFile.id == file_id,
                UploadedFile.user_id == user_id,
            )
            .first()
        )
