"""CSV import endpoints: /imports.

Authenticated users upload CSV files containing financial transactions
(``POST /imports/csv``), download a ready-made template, and inspect their
import history (``GET /imports`` and ``GET /imports/{file_id}``). Duplicate
rows are skipped by the service, so re-uploading a file never creates
duplicate transactions.
"""

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.imports import (
    CsvImportResult,
    ImportedFileList,
    ImportedFileRead,
)
from app.services.csv_import_service import (
    CsvImportError,
    get_import,
    import_csv,
    list_imports,
)

router = APIRouter(prefix="/imports", tags=["imports"])

CSV_TEMPLATE = (
    "date,amount,type,merchant,category,description\n"
    "2026-01-05,250000,income,Acme Corp,Salary,January salary\n"
    "2026-01-06,45000,expense,Korzinka,Food,groceries\n"
)


@router.get("/template", include_in_schema=False)
def download_csv_template() -> Response:
    """Download a CSV template matching the expected import format."""
    return Response(
        content=CSV_TEMPLATE,
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="transactions_template.csv"'
        },
    )


@router.post("/csv", response_model=CsvImportResult, status_code=status.HTTP_201_CREATED)
def upload_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Import transactions from an uploaded CSV file."""
    try:
        return import_csv(db, current_user.id, file)
    except CsvImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.get("", response_model=ImportedFileList)
def read_imports(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List the user's CSV import history, newest first."""
    items, total = list_imports(db, current_user.id, skip=skip, limit=limit)
    return ImportedFileList(total=total, items=items)


@router.get("/{file_id}", response_model=ImportedFileRead)
def read_import(
    file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return one import file's metadata when it belongs to the user."""
    uploaded = get_import(db, current_user.id, file_id)
    if uploaded is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Import not found",
        )
    return uploaded
