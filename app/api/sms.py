"""SMS parser endpoints: /sms.

``POST /sms/parse-preview`` only analyses the message; ``POST /sms/parse``
additionally persists the parsed money movement as a real transaction
(``source="sms"``), so it feeds the credit score engine automatically.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.sms import SMSParseRequest, SMSParseResponse
from app.services.sms_parser_service import (
    SMSParseError,
    parse_and_create_transaction,
    parse_preview,
)

router = APIRouter(prefix="/sms", tags=["sms"])


@router.post("/parse-preview", response_model=SMSParseResponse)
def sms_parse_preview(
    payload: SMSParseRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SMSParseResponse:
    """Analyse an SMS and show what would be extracted (nothing is stored)."""
    return parse_preview(payload.text)


@router.post("/parse", response_model=SMSParseResponse)
def sms_parse(
    payload: SMSParseRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SMSParseResponse:
    """Parse an SMS and create a transaction from it.

    Duplicates (same date/minute, amount and merchant) are skipped so
    re-parsing the same SMS never double-counts money.
    """
    try:
        return parse_and_create_transaction(db, current_user.id, payload.text)
    except SMSParseError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=exc.reason
        )
