"""Export endpoints: /exports.

Authenticated CSV / printable-report downloads. Downloads go through the same
Bearer auth as every other endpoint — the frontend fetches them and saves the
blob, so tokens never leak into plain URLs.
"""

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.repositories.transaction_repository import TransactionRepository
from app.services.credit_score_service import list_history
from app.services.export_service import (
    EXPORT_LIMIT,
    build_score_report_html,
    score_history_to_csv,
    transactions_to_csv,
)

router = APIRouter(prefix="/exports", tags=["exports"])


def _attachment_csv(text: str, filename: str) -> Response:
    """Wrap CSV text as a downloadable attachment (UTF-8 + BOM already in text)."""
    return Response(
        content=text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/transactions.csv")
def export_transactions_csv(
    transaction_type: str | None = Query(default=None),
    category_id: int | None = Query(default=None),
    card_id: int | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Download the user's transactions as a CSV file (Excel-friendly)."""
    items = TransactionRepository(db).list_for_user(
        current_user.id,
        skip=0,
        limit=EXPORT_LIMIT,
        transaction_type=transaction_type,
        category_id=category_id,
        card_id=card_id,
        date_from=date_from,
        date_to=date_to,
        sort_by="transaction_date",
        order="asc",
    )
    return _attachment_csv(transactions_to_csv(items), "transactions.csv")


@router.get("/score-history.csv")
def export_score_history_csv(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Download the user's credit-score history as a CSV file."""
    snapshots, _total = list_history(db, current_user.id, skip=0, limit=EXPORT_LIMIT)
    return _attachment_csv(score_history_to_csv(snapshots), "score-history.csv")


@router.get("/report.html", response_class=HTMLResponse)
def export_score_report(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Printable HTML score report (save-as-PDF from the browser)."""
    html_doc = build_score_report_html(db, current_user)
    return Response(
        content=html_doc,
        media_type="text/html; charset=utf-8",
        headers={
            "Content-Disposition": 'inline; filename="score-report.html"'
        },
    )
