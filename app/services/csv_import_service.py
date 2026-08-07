"""CSV import service: parse, validate, de-duplicate and store transactions.

The import is synchronous: the uploaded file is saved under ``uploads/``, parsed
row by row, each row validated, duplicates (identified by the canonical
``dedup_hash``) skipped, and the remaining rows inserted with ``source="csv"``.
The outcome is recorded on an ``UploadedFile`` row so users can inspect their
import history through ``GET /imports``.

Expected columns (aliases are case/space-insensitive): ``date``, ``amount``,
``type`` (income | expense), plus optional ``merchant``, ``category`` and
``description``.
"""

import csv
import io
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.category import Category
from app.models.transaction import Transaction
from app.models.uploaded_file import UploadedFile
from app.repositories.transaction_repository import TransactionRepository
from app.repositories.uploaded_file_repository import UploadedFileRepository
from app.schemas.imports import ImportRowError
from app.services.dedup import compute_dedup_hash

MAX_FILE_SIZE_BYTES = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
CSV_EXTENSIONS = frozenset({".csv"})

# Accepted header spellings -> canonical CSV column names.
HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "date": ("date", "transaction_date", "sana"),
    "amount": ("amount", "sum", "summa"),
    "type": ("type", "transaction_type", "tur"),
    "merchant": ("merchant", "merchant_name", "payee", "counterparty", "nom"),
    "category": ("category", "category_name", "kategoriya"),
    "description": ("description", "desc", "izoh"),
}
REQUIRED_COLUMNS = ("date", "amount", "type")

# Accept common bank/export synonyms for income and expense.
TYPE_ALIASES = {
    "income": "income",
    "expense": "expense",
    "credit": "income",
    "debit": "expense",
    "daromad": "income",
    "xarajat": "expense",
}

DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y-%m-%d %H:%M:%S",
    "%d.%m.%Y",
    "%d.%m.%Y %H:%M:%S",
    "%d/%m/%Y",
)

# Upper bound of NUMERIC(12, 2).
MAX_AMOUNT = Decimal("9999999999.99")

THOUSANDS_PATTERN = re.compile(r"^\d{1,3}(,\d{3})+(\.\d+)?$")


class CsvImportError(ValueError):
    """Raised for fatal, whole-file errors (mapped to a 400 response)."""

def import_csv(db: Session, user_id: int, file: UploadFile) -> dict:
    """Import a CSV file into transactions; returns a CsvImportResult dict."""
    filename = file.filename or ""
    if Path(filename).suffix.lower() not in CSV_EXTENSIONS:
        raise CsvImportError("Only .csv files are supported")

    raw = file.file.read()
    if len(raw) > MAX_FILE_SIZE_BYTES:
        raise CsvImportError(
            f"File exceeds the {settings.MAX_UPLOAD_SIZE_MB} MB limit"
        )
    if not raw:
        raise CsvImportError("The uploaded file is empty")
    text = _decode_csv(raw)

    upload_root = Path(settings.UPLOAD_DIR) / str(user_id)
    upload_root.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid4().hex}.csv"
    file_path = upload_root / stored_filename
    file_path.write_bytes(raw)

    uploaded = UploadedFile(
        user_id=user_id,
        original_filename=filename,
        stored_filename=stored_filename,
        file_path=str(file_path),
        file_type="csv",
        file_size=len(raw),
        status="processing",
    )
    db.add(uploaded)
    db.flush()

    reader = csv.DictReader(io.StringIO(text))
    column_map = _normalize_headers(reader.fieldnames or [])
    missing = [name for name in REQUIRED_COLUMNS if name not in column_map]
    if missing:
        uploaded.status = "failed"
        uploaded.error_message = f"Missing required columns: {', '.join(missing)}"
        db.commit()
        raise CsvImportError(uploaded.error_message)

    repo = TransactionRepository(db)
    seen_hashes: set[str] = set()
    errors: list[ImportRowError] = []
    to_insert: list[Transaction] = []
    duplicate_count = 0
    total_rows = 0

    for row_number, row in enumerate(reader, start=2):  # row 1 is the header
        if not any((value or "").strip() for value in row.values()):
            continue  # skip blank trailing lines
        total_rows += 1
        parsed, error = _parse_row(row, column_map, row_number)
        if error is not None:
            errors.append(ImportRowError(row=row_number, message=error))
            continue

        parsed["category_id"], parsed["category"] = _resolve_category(
            db, user_id, parsed.get("category"), parsed["transaction_type"]
        )
        parsed["dedup_hash"] = compute_dedup_hash(
            user_id,
            parsed["transaction_date"],
            parsed["amount"],
            parsed.get("merchant_name"),
        )

        if parsed["dedup_hash"] in seen_hashes:
            duplicate_count += 1
            continue
        if repo.exists_dedup_hash(user_id, parsed["dedup_hash"]):
            duplicate_count += 1
            continue
        seen_hashes.add(parsed["dedup_hash"])
        to_insert.append(Transaction(user_id=user_id, source="csv", **parsed))

    db.add_all(to_insert)
    db.commit()

    uploaded.status = "completed"
    uploaded.total_rows = total_rows
    uploaded.imported_rows = len(to_insert)
    uploaded.error_rows = len(errors)
    uploaded.error_message = f"{len(errors)} row(s) skipped" if errors else None
    db.commit()
    db.refresh(uploaded)

    return {
        "file_id": uploaded.id,
        "status": uploaded.status,
        "total_rows": total_rows,
        "imported_rows": len(to_insert),
        "duplicate_rows": duplicate_count,
        "error_rows": len(errors),
        "errors": errors,
    }


def list_imports(
    db: Session,
    user_id: int,
    *,
    skip: int = 0,
    limit: int = 50,
) -> tuple[list[UploadedFile], int]:
    """Return (items, total) of the user's import history, newest first."""
    repo = UploadedFileRepository(db)
    return repo.list_for_user(user_id, skip=skip, limit=limit), repo.count_for_user(
        user_id
    )


def get_import(db: Session, user_id: int, file_id: int) -> UploadedFile | None:
    """Return one import file only when it belongs to the user."""
    return UploadedFileRepository(db).get_for_user(user_id, file_id)


def _decode_csv(raw: bytes) -> str:
    """Decode CSV bytes to text, tolerating BOM and common legacy encodings."""
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    for encoding in ("utf-8", "windows-1251", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise CsvImportError("Unable to decode CSV: expected UTF-8 text")


def _normalize_headers(headers: list[str]) -> dict[str, str]:
    """Map raw CSV headers to canonical column names (case/space-insensitive)."""
    mapping: dict[str, str] = {}
    for raw in headers:
        key = (raw or "").strip().lower().replace(" ", "_")
        for canonical, aliases in HEADER_ALIASES.items():
            if key in aliases:
                mapping[canonical] = raw
                break
    return mapping


def _parse_row(
    row: dict,
    column_map: dict[str, str],
    row_number: int,
) -> tuple[dict | None, str | None]:
    """Validate one CSV row and return (values, None) or (None, error message)."""
    value = lambda key: (row.get(column_map[key]) if column_map.get(key) else "")

    transaction_date = _parse_date(value("date"))
    amount = _parse_amount(value("amount"))
    transaction_type = TYPE_ALIASES.get((value("type") or "").strip().lower())

    problems: list[str] = []
    if transaction_date is None:
        problems.append(f"row {row_number}: invalid or missing date")
    if amount is None:
        problems.append(f"row {row_number}: invalid amount (must be > 0)")
    if transaction_type is None:
        problems.append(
            f"row {row_number}: type must be one of income | expense"
        )
    if problems:
        return None, " ".join(problems)

    return {
        "transaction_date": transaction_date,
        "amount": amount,
        "transaction_type": transaction_type,
        "merchant_name": _clean_optional(value("merchant")),
        "category": _clean_optional(value("category")),
        "description": _clean_optional(value("description")),
    }, None


def _parse_date(raw: str) -> datetime | None:
    """Parse a date cell into a naive datetime, or None when invalid."""
    value = (raw or "").strip()
    if not value:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def _parse_amount(raw: str) -> Decimal | None:
    """Parse an amount cell into a positive Decimal, or None when invalid."""
    value = (raw or "").strip()
    if not value:
        return None
    if THOUSANDS_PATTERN.fullmatch(value):
        value = value.replace(",", "")
    elif value.count(",") == 1 and "." not in value:
        value = value.replace(",", ".")
    try:
        amount = Decimal(value)
    except InvalidOperation:
        return None
    if not amount.is_finite() or amount <= 0 or amount > MAX_AMOUNT:
        return None
    return amount.quantize(Decimal("0.01"))


def _clean_optional(raw: str) -> str | None:
    """Trim an optional text cell; empty cells become None."""
    value = (raw or "").strip()
    return value or None


def _resolve_category(
    db: Session,
    user_id: int,
    name: str | None,
    category_type: str,
) -> tuple[int | None, str | None]:
    """Resolve a category by name (system or the user's own); auto-create when missing.

    Returns ``(category_id, category_name)``; both are None when the cell is empty.
    """
    if not name:
        return None, None

    existing = (
        db.query(Category)
        .filter(
            or_(Category.user_id == user_id, Category.is_system.is_(True)),
            Category.name.ilike(name),
        )
        .first()
    )
    if existing is not None:
        return existing.id, existing.name

    category = Category(
        user_id=user_id,
        name=name,
        category_type=category_type,
        is_system=False,
    )
    db.add(category)
    db.flush()
    return category.id, category.name

