"""Transaction Pydantic schemas for the /transactions endpoints."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

# A transaction is either money coming in or money going out.
VALID_TRANSACTION_TYPES = ("income", "expense")
# Origin of the record: manually entered, imported from a CSV file or parsed SMS.
VALID_SOURCES = ("manual", "csv", "sms")


class TransactionCreate(BaseModel):
    amount: Decimal = Field(..., gt=0, max_digits=12, decimal_places=2)
    transaction_type: str = Field(..., min_length=1, max_length=20)
    transaction_date: datetime | None = None
    currency: str = Field(default="UZS", min_length=3, max_length=10)
    merchant_name: str | None = Field(default=None, max_length=255)
    category_id: int | None = None
    # Optional link to one of the user's payment cards.
    card_id: int | None = None
    category: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    source: str = Field(default="manual", min_length=1, max_length=20)


class TransactionUpdate(BaseModel):
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    transaction_type: str | None = Field(default=None, min_length=1, max_length=20)
    transaction_date: datetime | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=10)
    merchant_name: str | None = Field(default=None, max_length=255)
    category_id: int | None = Field(default=None)
    card_id: int | None = Field(default=None)
    category: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=2000)


class TransactionRead(BaseModel):
    id: int
    user_id: int
    category_id: int | None = None
    card_id: int | None = None
    transaction_date: datetime
    amount: Decimal
    transaction_type: str
    currency: str
    merchant_name: str | None = None
    category: str | None = None
    description: str | None = None
    source: str
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class TransactionList(BaseModel):
    total: int
    items: list[TransactionRead]


class TransactionSummary(BaseModel):
    total_income: Decimal
    total_expense: Decimal
    net: Decimal
    count: int
