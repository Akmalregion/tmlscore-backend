"""SMS Pydantic schemas for the /sms endpoints."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class ParsedSMS(BaseModel):
    """Structured result from parsing an SMS text."""

    amount: Decimal
    transaction_type: str = Field(..., description="income or expense")
    merchant_name: str | None = None
    card_last4: str | None = None
    balance_after: Decimal | None = None
    currency: str = "UZS"
    # Bank / provider detected from the text: uzcard | humo | click | payme
    provider: str | None = None
    transaction_date: datetime | None = None
    raw_text: str


class SMSParseRequest(BaseModel):
    """Payload for parsing an SMS message."""

    text: str = Field(..., min_length=5, max_length=500)


class SMSParseResponse(BaseModel):
    """Response returned when parsing an SMS message."""

    success: bool
    parsed: ParsedSMS | None = None
    transaction_id: int | None = None
    message: str

