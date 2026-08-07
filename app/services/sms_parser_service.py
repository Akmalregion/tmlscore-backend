"""SMS parser: extract structured transactions from Uzbek bank SMS messages.

Supports the four most common local providers:
- **Uzcard / Humo** — card operations (XARID, O'TKAZMA, PUL KELIB TUSHDI, ...).
- **Click / Payme** — online payments and merchant receipts.

The parser is pure and unit-tested (``tests/test_sms_parser.py``). The API
layer turns a parsed message into a real ``Transaction`` record, so parsed
SMS money flows feed the credit score engine like any other transaction.
"""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session

from app.repositories.transaction_repository import TransactionRepository
from app.schemas.sms import ParsedSMS
from app.schemas.transaction import TransactionCreate
from app.services.dedup import compute_dedup_hash
from app.services.transaction_service import create_transaction

ZERO = Decimal("0")
MAX_AMOUNT = Decimal("9999999999")  # sanity cap for parsed values


class SMSParseError(ValueError):
    """Raised when the SMS text cannot be parsed into a transaction."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


# ---------------------------------------------------------------------------
# Detection primitives
# ---------------------------------------------------------------------------

PROVIDER_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"UZCARD", re.IGNORECASE), "uzcard"),
    (re.compile(r"\bHUMO\b", re.IGNORECASE), "humo"),
    (re.compile(r"\bCLICK\b|\bCLIK\b", re.IGNORECASE), "click"),
    (re.compile(r"\bPAYME\b", re.IGNORECASE), "payme"),
]

# Income phrases must be checked before the generic expense ones ("TO'LOV" is
# both a Click expense and part of "TO'LOV QABUL QILINDI" income receipts).
INCOME_KEYWORDS: tuple[str, ...] = (
    "QAYTARILDI",
    "KELIB TUSHDI",
    "PUL TUSHUMI",
    "TUSHUM",
    "KIRIM",
    "BONUS",
    "KESHBEK",
    "TO'LDIRILDI",
    "HISOBNI TO'LDIRISH",
    "TO'LOV QABUL QILINDI",
    "XARIDOR:",
)
EXPENSE_KEYWORDS: tuple[str, ...] = (
    "XARID",
    "XARIDLAR",
    "O'TKAZMA",
    "OTKAZMA",
    "YECHIB OLINDI",
    "YECHILDI",
    "TO'LOV AMALGA OSHIRILDI",
    "TO'LOV",
    "CHIQIM",
    "PEREVOD",
)

_APOSTROPHE_PATTERN = re.compile(r"[`'ʹ]")


def _upper(text: str) -> str:
    """Upper-case text with apostrophe variants normalised to ``'``."""
    return _APOSTROPHE_PATTERN.sub("'", text).upper()


def _normalize_amount(raw: str) -> Decimal:
    """Turn '250 000.00' / '250 000,00' / '250,000' into a Decimal."""
    cleaned = raw.strip().replace(" ", "").replace("\u00a0", "")
    cleaned = cleaned.replace(",", ".")
    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise SMSParseError(f"Summa formatini aniqlab bo'lmadi: '{raw}'") from exc
    if value <= ZERO:
        raise SMSParseError("Summa noldan katta bo'lishi kerak")
    if value > MAX_AMOUNT:
        raise SMSParseError(f"Summa haddan tashqari katta: {value:,.2f}")
    return value


def _find_amount(text: str) -> Decimal | None:
    """Extract the transaction amount after SUM:/SUMMA:/Summa: markers."""
    for pattern in (
        r"(?:SUMMA|SUM)\s*[:.]?\s*([\d][\d\s\u00a0]{0,18}[.,]\d{1,2})",
        r"[Ss]umma\s*[:.]?\s*([\d][\d\s\u00a0]{0,18}(?:[.,]\d{1,2})?)",
    ):
        match = re.search(pattern, text)
        if match:
            try:
                return _normalize_amount(match.group(1))
            except SMSParseError:
                continue
    return None


def _find_balance(text: str) -> Decimal | None:
    """Extract the account balance after QOLDIQ: (Uzcard/Humo only)."""
    match = re.search(r"QOLDIQ\s*[:.]?\s*([\d][\d\s\u00a0]{0,18}[.,]\d{1,2})", text)
    if match:
        try:
            return _normalize_amount(match.group(1))
        except SMSParseError:
            return None
    return None


def _find_card_last4(text: str) -> str | None:
    """Extract the masked card's last four digits (e.g. '8600****5678')."""
    match = re.search(r"\*{2,}[\s*]*(\d{4})\b", text)
    if match:
        return match.group(1)
    # "8600 1234 **** 5678" style masks use 4 stars.
    match = re.search(r"\b\d{4}\s+\*{2,4}\s+(\d{4})\b", text)
    return match.group(1) if match else None


def _find_transaction_date(text: str) -> datetime | None:
    """Extract the operation date (DD.MM.YYYY) when present."""
    match = re.search(r"\b(\d{2})\.(\d{2})\.(\d{4})\b", text)
    if not match:
        return None
    try:
        parsed = date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
    except ValueError:
        return None
    time_match = re.search(r"\b(\d{1,2}):(\d{2})\b", text)
    hour, minute = 0, 0
    if time_match:
        hour = int(time_match.group(1))
        minute = int(time_match.group(2))
    return datetime.combine(parsed, datetime.min.time()).replace(
        hour=hour, minute=minute
    )


def _find_merchant(text: str) -> str | None:
    """Best-effort merchant name extraction per provider format."""
    # Click / Payme structured fields win when present.
    for field in (
        r"Magazin\s*:\s*([^.,\n]{1,60})",
        r"Do'kon\s*:\s*([^.,\n]{1,60})",
        r"Kompaniya\s*:\s*([^.,\n]{1,60})",
        r"Tovar\s*:\s*([^.,\n]{1,60})",
        r"Xizmat\s*:\s*([^.,\n]{1,60})",
    ):
        match = re.search(field, text, re.IGNORECASE)
        if match:
            merchant = match.group(1).strip().strip(":;")
            if merchant:
                return merchant

    # Uzcard/Humo: take the last fragment before the SUM marker.
    sum_match = re.search(r"\bSUM(?:MA)?\s*[:.]", text)
    if sum_match:
        segment = text[: sum_match.start()].strip()
        fragments = [f.strip() for f in re.split(r"[.\n]\s*", segment) if f.strip()]
        if fragments:
            candidate = fragments[-1]
            # Skip fragments that are just card/date headers ("UZCARD 8600 ...").
            if not re.search(r"\d{4}\s+\*|\*{2,}", candidate) and not re.search(
                r"\d{2}\.\d{2}\.\d{4}", candidate
            ):
                merchant = candidate.strip(" :;")
                if merchant:
                    return merchant
    return None


def _detect_provider(text: str) -> str | None:
    for pattern, provider in PROVIDER_PATTERNS:
        if pattern.search(text):
            return provider
    return None


def _detect_type(text: str) -> str:
    for keyword in INCOME_KEYWORDS:
        if keyword in text:
            return "income"
    for keyword in EXPENSE_KEYWORDS:
        if keyword in text:
            return "expense"
    raise SMSParseError(
        "Tranzaksiya turini aniqlab bo'lmadi (income/expense kalit so'zlari "
        "topilmadi)"
    )


PROVIDER_DISPLAY: dict[str, str] = {
    "uzcard": "Uzcard",
    "humo": "Humo",
    "click": "Click",
    "payme": "Payme",
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def parse_sms(text: str) -> ParsedSMS:
    """Parse SMS text into a structured transaction.

    Raises ``SMSParseError`` with a human-readable reason when the message
    cannot be interpreted (not a bank SMS, unknown type, ...).
    """
    raw = text.strip()
    upper = _upper(raw)
    if not raw:
        raise SMSParseError("SMS matni bo'sh")

    provider = _detect_provider(raw)
    amount = _find_amount(upper) or _find_amount(raw)

    # Click/Payme receipts may put the amount before any SUM marker — fall
    # back to the first plausible currency-denominated number.
    if amount is None:
        match = re.search(r"([\d][\d\s\u00a0]{0,18}[.,]\d{1,2})\s*(?:so'm|сум)", raw)
        if match:
            amount = _normalize_amount(match.group(1))
    if amount is None:
        raise SMSParseError("Summani aniqlab bo'lmadi")

    transaction_type = _detect_type(upper)
    merchant = _find_merchant(raw)
    if merchant is None:
        merchant = PROVIDER_DISPLAY.get(provider or "", "SMS")

    return ParsedSMS(
        amount=amount,
        transaction_type=transaction_type,
        merchant_name=merchant,
        card_last4=_find_card_last4(raw),
        balance_after=_find_balance(upper),
        currency="UZS",
        provider=provider,
        transaction_date=_find_transaction_date(raw),
        raw_text=raw,
    )


def parse_preview(text: str) -> dict:
    """Parse for preview without creating anything.

    Returns an ``SMSParseResponse``-compatible dict; ``success=False`` with a
    friendly ``message`` when the text is not a recognisable bank SMS.
    """
    try:
        parsed = parse_sms(text)
        return {
            "success": True,
            "parsed": parsed,
            "transaction_id": None,
            "message": "SMS muvaffaqiyatli tahlil qilindi.",
        }
    except SMSParseError as exc:
        return {
            "success": False,
            "parsed": None,
            "transaction_id": None,
            "message": exc.reason,
        }


def parse_and_create_transaction(db: Session, user_id: int, text: str) -> dict:
    """Parse an SMS and persist it as a real transaction.

    Duplicate protection mirrors the CSV import: when a transaction with the
    same ``dedup_hash`` already exists, nothing is created.
    """
    parsed = parse_sms(text)

    transaction_date = parsed.transaction_date or datetime.now()
    merchant = parsed.merchant_name or PROVIDER_DISPLAY.get(parsed.provider or "", "SMS")
    data = TransactionCreate(
        amount=parsed.amount,
        transaction_type=parsed.transaction_type,
        transaction_date=transaction_date,
        merchant_name=merchant,
        source="sms",
        description=f"Parsed SMS ({parsed.provider or 'unknown'}) — {parsed.raw_text[:300]}",
    )
    dedup_hash = compute_dedup_hash(
        user_id, transaction_date, parsed.amount, merchant
    )
    if dedup_hash and TransactionRepository(db).exists_dedup_hash(user_id, dedup_hash):
        return {
            "success": True,
            "parsed": parsed,
            "transaction_id": None,
            "message": "Bu SMS allaqachon qo'shilgan (dublikat o'tkazib yuborildi).",
        }

    transaction = create_transaction(db, user_id, data)
    return {
        "success": True,
        "parsed": parsed,
        "transaction_id": transaction.id,
        "message": "Tranzaksiya muvaffaqiyatli yaratildi.",
    }



