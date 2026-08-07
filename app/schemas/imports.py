"""Pydantic schemas for the CSV import module (/imports)."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ImportRowError(BaseModel):
    """A single CSV row that failed validation."""

    row: int
    message: str


class CsvImportResult(BaseModel):
    """Outcome of a CSV import: counts plus per-row errors."""

    file_id: int
    status: str
    total_rows: int
    imported_rows: int
    duplicate_rows: int
    error_rows: int
    errors: list[ImportRowError] = []


class ImportedFileRead(BaseModel):
    """Metadata of a previously uploaded import file."""

    id: int
    original_filename: str
    file_type: str
    file_size: int
    status: str
    total_rows: int
    imported_rows: int
    error_rows: int
    error_message: str | None = None
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class ImportedFileList(BaseModel):
    """Paginated list of the user's import history."""

    total: int
    items: list[ImportedFileRead]
