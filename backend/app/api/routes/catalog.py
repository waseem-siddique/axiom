"""Course catalogue and assessment pattern - readable by any signed-in user."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import CurriculumSource, Subject, SyllabusResource, User
from app.services import catalog

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("/subjects")
def list_subjects(
    semester: int | None = Query(default=None, ge=1, le=8),
    search: str | None = None,
    branch: str | None = Query(default=None, max_length=16),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if branch is None:
        if user.student_profile:
            branch = user.student_profile.programme.department.code
        elif user.faculty_profile:
            branch = user.faculty_profile.department.code
        else:
            branch = "CSE"
    subjects = catalog.subject_summaries(db, semester, search, branch)
    return {"count": len(subjects), "subjects": subjects}


@router.get("/branches")
def branches(_: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return {"branches": catalog.branch_summaries(db)}


@router.get("/faculty-directory")
def faculty_directory(
    department: str | None = Query(default=None, max_length=16),
    search: str | None = Query(default=None, max_length=120),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return catalog.directory(db, department, search)


@router.get("/subjects/{subject_id}/topics")
def subject_topics(
    subject_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    import uuid as uuid_module

    try:
        parsed = uuid_module.UUID(subject_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid subject id") from None
    subject = db.get(Subject, parsed)
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found")
    source = db.scalar(select(SyllabusResource.resource_uri).where(
        SyllabusResource.subject_id == subject.id,
        SyllabusResource.title == "Official KITS R23 syllabus",
    ))
    if not source:
        curriculum = db.get(CurriculumSource, subject.programme_id)
        source = curriculum.pdf_url if curriculum else None
    return {
        "source_url": source,
        "subject": {
            "id": str(subject.id),
            "code": subject.subject_code,
            "name": subject.subject_name,
            "semester": subject.semester,
            "course_type": subject.course_type.value,
            "credits": float(subject.credits) if subject.credits is not None else None,
        },
        "topics": catalog.subject_topics(db, subject.id),
    }


@router.get("/schemes")
def list_schemes(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    schemes = catalog.all_schemes(db)
    return {"count": len(schemes), "schemes": schemes}
