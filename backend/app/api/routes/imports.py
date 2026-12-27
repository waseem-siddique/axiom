"""Module 3 - faculty CSV/XLSX import: inspect, preview, commit, history."""
import csv
import io
import json
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_faculty
from app.db.session import get_db
from app.models import AcademicTerm, ImportBatch, ImportIssue, User
from app.services import imports as import_service
from app.services.imports import ImportError_

router = APIRouter(prefix="/faculty/imports", tags=["imports"])

MAX_BYTES = 5 * 1024 * 1024


def _current_term(db: Session) -> str:
    term = db.scalar(select(AcademicTerm).where(AcademicTerm.is_current.is_(True)))
    if term is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No current term is set. Ask an administrator to mark a term as current.",
        )
    return term.name


async def _read_upload(file: UploadFile) -> bytes:
    data = await file.read(MAX_BYTES + 1)
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The file is empty")
    if len(data) > MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="That file is larger than 5 MB. Split it into smaller files.",
        )
    return data


@router.get("/terms")
def list_terms(_: User = Depends(require_faculty), db: Session = Depends(get_db)) -> dict:
    terms = db.scalars(select(AcademicTerm).order_by(AcademicTerm.academic_year.desc(), AcademicTerm.semester_number))
    return {"terms": [{"name": term.name, "is_current": term.is_current} for term in terms]}


@router.post("/inspect")
async def inspect(
    file: UploadFile = File(...),
    _: User = Depends(require_faculty),
) -> dict:
    data = await _read_upload(file)
    try:
        return import_service.inspect_file(file.filename or "upload.csv", data)
    except ImportError_ as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from None


@router.post("/run")
async def run(
    file: UploadFile = File(...),
    mapping: str = Form("{}"),
    term: str = Form(""),
    kind: str = Form("MARKS"),
    dry_run: bool = Form(True),
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    data = await _read_upload(file)
    try:
        parsed_mapping = json.loads(mapping or "{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Column mapping is not valid JSON") from None
    if not isinstance(parsed_mapping, dict):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Column mapping must be an object")
    term_name = term.strip() or _current_term(db)
    if db.scalar(select(AcademicTerm.id).where(AcademicTerm.name == term_name)) is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Pick an academic term from the list.")
    try:
        return import_service.run_import(
            db,
            uploaded_by=user.id,
            filename=file.filename or "upload.csv",
            data=data,
            mapping=parsed_mapping,
            term=term_name,
            kind=kind,
            dry_run=dry_run,
        )
    except ImportError_ as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from None


@router.get("")
def list_imports(
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    batches = import_service.list_batches(db, user.id)
    return {"count": len(batches), "batches": batches}


@router.get("/template.csv")
def template(
    kind: str = "MARKS",
    _: User = Depends(require_faculty),
) -> StreamingResponse:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    if kind.upper() == "ATTENDANCE":
        writer.writerow(["Roll Number", "Subject Code", "Conducted", "Attended"])
        writer.writerow(["24285A0501", "23CS28PC702", "48", "41"])
    else:
        writer.writerow(["Roll Number", "Subject Code", "Assessment", "Marks", "Attendance %"])
        writer.writerow(["24285A0501", "23CS28PC702", "Mid 1", "18", "72"])
        writer.writerow(["24285A0501", "23CS28PC702", "Mid 2", "22", "72"])
        writer.writerow(["24285A0501", "23CS28PC702", "End Sem", "41", "72"])
    buffer.seek(0)
    filename = "axiom-attendance-template.csv" if kind.upper() == "ATTENDANCE" else "axiom-marks-template.csv"
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{batch_id}")
def batch_detail(
    batch_id: str,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    try:
        parsed = uuid.UUID(batch_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid batch id") from None
    batch = db.get(ImportBatch, parsed)
    if batch is None or batch.uploaded_by != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import not found")
    issues = db.scalars(
        select(ImportIssue)
        .where(ImportIssue.batch_id == batch.id)
        .order_by(ImportIssue.row_number)
        .limit(300)
    ).all()
    return {
        "id": str(batch.id),
        "filename": batch.original_filename,
        "file_type": batch.file_type,
        "kind": batch.kind.value,
        "term": batch.term,
        "status": batch.status.value,
        "column_mapping": batch.column_mapping,
        "total_rows": batch.total_rows,
        "valid_rows": batch.valid_rows,
        "warning_rows": batch.warning_rows,
        "rejected_rows": batch.rejected_rows,
        "created_at": batch.created_at.isoformat() if batch.created_at else None,
        "issues": [
            {
                "row_number": issue.row_number,
                "issue_type": issue.issue_type.value,
                "detail": issue.issue_detail,
                "raw": issue.raw_row,
            }
            for issue in issues
        ],
    }
