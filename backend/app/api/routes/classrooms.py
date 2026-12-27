"""Classroom workspace: stream, classwork, people, marks, and roster access."""
import hashlib
import json
import logging
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_faculty, require_student
from app.core.config import get_settings
from app.db.session import get_db
from app.models import (
    AcademicRecord, AcademicTerm, AssessmentType, Classroom, ClassroomEnrollment, ClassroomPost,
    ClassroomPostKind, ClassroomResource, ClassroomResourceKind, ClassificationBand, CoverageStatus,
    FollowUpReport, InterventionPlan, PeriodicTest, PeriodicTestKind, PeriodicTestResult,
    PlanPriority, RevisionTrigger, Role, StudentClassification, StudentProfile, StudyTask,
    Subject, SyllabusTopic, TestAudience, TopicKind, User,
)
from app.schemas.reports import TestResultRow, TestResultsIn
from app.services import ai_progress, classrooms as service
from app.services import imports as import_service
from app.services.classrooms import ClassroomScopeError
from app.services.imports import ImportError_

router = APIRouter(tags=["classrooms"])
logger = logging.getLogger("axiom.classrooms")
RESOURCE_DIR = Path(__file__).resolve().parents[2] / "storage" / "classroom_resources"
RESOURCE_MAX_BYTES = 10 * 1024 * 1024
ROSTER_TEMPLATE = Path(__file__).resolve().parents[3] / "templates" / "60_student_roster_template.xlsx"
PROVIDED_ROSTER = Path(__file__).resolve().parents[3] / "templates" / "4CSEA_Student_Roster_2026-27.xlsx"


class ClassroomCreate(BaseModel):
    subject_id: uuid.UUID
    term_id: uuid.UUID
    section: str = Field(min_length=1, max_length=32)


class JoinCodeIn(BaseModel):
    active: bool


class JoinClassroomIn(BaseModel):
    code: str = Field(min_length=8, max_length=8)


class PostIn(BaseModel):
    kind: ClassroomPostKind
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(default="", max_length=12000)
    attachment_ref: str | None = Field(default=None, max_length=500)
    due_at: datetime | None = None


class ResourceIn(BaseModel):
    kind: ClassroomResourceKind
    title: str = Field(min_length=1, max_length=200)
    url: str | None = Field(default=None, max_length=2000)
    unit_ref: str | None = Field(default=None, max_length=80)

    @field_validator("url")
    @classmethod
    def only_web_links(cls, value: str | None) -> str | None:
        if value is not None:
            parsed = urlsplit(value.strip())
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError("Resource links must use http or https")
            return value.strip()
        return value


class ResourceTopicIn(BaseModel):
    topic_id: uuid.UUID | None = None
    unit_ref: str | None = Field(default=None, max_length=80)


class ResourceUpdateIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    topic_id: uuid.UUID | None = None
    unit_ref: str | None = Field(default=None, max_length=80)
    confirm_index: bool = True


class BaselineIn(BaseModel):
    title: str = Field(default="Classroom baseline", min_length=1, max_length=160)
    scheduled_on: date
    max_marks: Decimal = Field(default=Decimal("100"), gt=0, le=1000)


class TopicTestIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    scheduled_on: date
    max_marks: Decimal = Field(default=Decimal("20"), gt=0, le=200)
    kind: Literal["TOPIC", "UNIT"] = "TOPIC"
    topic_id: uuid.UUID | None = None
    unit_ref: str | None = Field(default=None, min_length=1, max_length=80)

    @model_validator(mode="after")
    def matching_focus(self):
        if self.kind == "TOPIC" and self.topic_id is None:
            raise ValueError("A topic-wise test needs a syllabus topic")
        if self.kind == "UNIT" and self.unit_ref is None:
            raise ValueError("A unit test needs a syllabus unit number")
        return self


class StudyWeekIn(BaseModel):
    week_start: date | None = None


class FollowUpReportIn(BaseModel):
    period: str | None = Field(default=None, min_length=7, max_length=40)


class ClassroomCheckInIn(BaseModel):
    status: str
    difficulty: str | None = None
    note: str | None = Field(default=None, max_length=400)
    minutes_spent: int | None = Field(default=None, ge=0, le=600)


class SyllabusTopicIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(default="", max_length=3000)


class SyllabusUnitIn(BaseModel):
    unit_no: int = Field(ge=1, le=5)
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(default="", max_length=3000)
    topics: list[SyllabusTopicIn] = Field(min_length=1, max_length=30)


class SyllabusRegisterIn(BaseModel):
    resource_id: uuid.UUID
    subject_code: str = Field(min_length=1, max_length=24)
    subject_name: str = Field(min_length=1, max_length=160)
    units: list[SyllabusUnitIn] = Field(min_length=5, max_length=5)
    replace_existing: bool = False

    @model_validator(mode="after")
    def exactly_five_numbered_units(self):
        if sorted(unit.unit_no for unit in self.units) != [1, 2, 3, 4, 5]:
            raise ValueError("The syllabus needs exactly units 1 through 5")
        return self


class AIQuizIn(BaseModel):
    topic_id: uuid.UUID | None = None
    resource_id: uuid.UUID | None = None
    title: str | None = Field(default=None, max_length=160)

    @model_validator(mode="after")
    def one_quiz_scope(self):
        if self.topic_id is None and self.resource_id is None:
            raise ValueError("Choose a syllabus topic or an uploaded file for the quiz")
        return self


class QuizAnswerIn(BaseModel):
    question_id: str = Field(min_length=1, max_length=16)
    selected_option: int = Field(ge=0, le=3)


class QuizAttemptIn(BaseModel):
    answers: list[QuizAnswerIn] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def no_duplicate_answers(self):
        ids = [row.question_id for row in self.answers]
        if len(set(ids)) != len(ids):
            raise ValueError("Answer each question only once")
        return self


class ClassificationMethodIn(BaseModel):
    method: Literal["TEST", "TEST_AND_MARKS"]


class QuizMarksIn(BaseModel):
    max_marks: Decimal | None = Field(default=None, gt=0, le=1000)
    results: list[TestResultRow] = Field(min_length=1, max_length=200)


class TopicCoverageIn(BaseModel):
    topic_id: uuid.UUID
    covered: bool


class GenerateClassworkIn(BaseModel):
    force: bool = False


class MasteryAnswerIn(BaseModel):
    question_id: str = Field(min_length=1, max_length=16)
    selected_option: int = Field(ge=0, le=3)


class MasteryCheckIn(BaseModel):
    answers: list[MasteryAnswerIn] = Field(min_length=1, max_length=10)

    @model_validator(mode="after")
    def no_duplicate_answers(self):
        ids = [row.question_id for row in self.answers]
        if len(set(ids)) != len(ids):
            raise ValueError("Answer each question only once")
        return self


def _scope(db: Session, user: User, classroom_id: uuid.UUID, *, write: bool = False) -> Classroom:
    try:
        return service.classroom_scope(db, user.id, classroom_id, write=write)
    except ClassroomScopeError as error:
        code = status.HTTP_403_FORBIDDEN if str(error).startswith("Only the classroom") or str(error).startswith("This classroom is archived") else status.HTTP_404_NOT_FOUND
        raise HTTPException(status_code=code, detail=str(error)) from None


def _faculty_department_code(user: User) -> str | None:
    profile = user.faculty_profile
    if profile is not None and profile.department is not None:
        return profile.department.code
    return None


def _classroom_out(db: Session, classroom: Classroom, *, reveal_code: bool) -> dict:
    subject = db.get(Subject, classroom.subject_id)
    term = db.get(AcademicTerm, classroom.term_id)
    count = db.scalar(select(func.count()).select_from(ClassroomEnrollment).where(
        ClassroomEnrollment.classroom_id == classroom.id,
    )) or 0
    result = {
        "id": str(classroom.id), "subject_id": str(classroom.subject_id),
        "subject_code": subject.subject_code if subject else "",
        "subject_name": subject.subject_name if subject else "",
        "section": classroom.section, "term_id": str(classroom.term_id),
        "term": term.name if term else "", "semester": classroom.semester,
        "academic_year": classroom.academic_year, "owner_id": str(classroom.owner_id),
        "owner_name": classroom.owner.full_name if classroom.owner else "",
        "enrollment_count": count, "archived": classroom.archived_at is not None,
        "join_code_active": classroom.join_code_active,
    }
    if reveal_code:
        result["join_code"] = classroom.join_code if classroom.join_code_active else None
    return result


def _post_out(db: Session, post: ClassroomPost) -> dict:
    author = db.get(User, post.author_id)
    return {
        "id": str(post.id), "kind": post.kind.value, "title": post.title,
        "body": post.body, "attachment_ref": post.attachment_ref,
        "published_at": post.published_at.isoformat() if post.published_at else None,
        "due_at": post.due_at.isoformat() if post.due_at else None,
        "author_name": author.full_name if author else "Faculty",
    }


@router.get("/classrooms/catalog/terms")
def classroom_terms(_: User = Depends(require_faculty), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(AcademicTerm).order_by(
        AcademicTerm.academic_year.desc(), AcademicTerm.semester_number.desc(),
    )).all()
    return {"terms": [{"id": str(row.id), "name": row.name, "semester": row.semester_number,
                       "academic_year": row.academic_year, "ends_on": row.ends_on.isoformat() if row.ends_on else None}
                      for row in rows]}


@router.post("/classrooms/syllabus/analyze")
async def analyze_classroom_syllabus(
    file: UploadFile | None = File(default=None),
    subject_code: str = Form(default=""),
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    """Read a syllabus PDF (or a typed code) and report matching R23 subjects.

    The semester comes from the matched catalogue subject, so faculty never pick
    from a long example list. When the PDF holds several subjects or semesters,
    the response returns every candidate so the UI can ask which one to create.
    """
    from app.services import syllabus_detect

    department_code = _faculty_department_code(user)
    code = (subject_code or "").strip()
    if code:
        return await run_in_threadpool(
            syllabus_detect.resolve_subject_code,
            db,
            code,
            department_code=department_code,
        )
    if file is None or not (file.filename or "").strip():
        raise HTTPException(
            status_code=400, detail="Upload a syllabus PDF or enter a subject code"
        )
    filename = file.filename or "syllabus.pdf"
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type != "application/pdf" and not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="Upload the syllabus as a PDF")
    data = await file.read(RESOURCE_MAX_BYTES + 1)
    if not data or len(data) > RESOURCE_MAX_BYTES:
        raise HTTPException(status_code=413, detail="Syllabus PDF must be smaller than 10 MB")
    return await run_in_threadpool(
        syllabus_detect.detect_subject_candidates,
        db,
        raw_bytes=data,
        filename=filename,
        department_code=department_code,
        settings=get_settings(),
    )


@router.get("/classrooms")
def list_classrooms(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    if user.role is Role.FACULTY:
        rows = db.scalars(select(Classroom).where(
            Classroom.owner_id == user.id, Classroom.archived_at.is_(None),
        ).order_by(Classroom.created_at.desc())).all()
        return {"classrooms": [_classroom_out(db, row, reveal_code=True) for row in rows]}
    ids = select(ClassroomEnrollment.classroom_id).where(ClassroomEnrollment.student_id == user.id)
    rows = db.scalars(select(Classroom).where(
        Classroom.id.in_(ids), Classroom.archived_at.is_(None),
    ).order_by(Classroom.created_at.desc())).all()
    return {"classrooms": [_classroom_out(db, row, reveal_code=False) for row in rows]}


@router.post("/classrooms", status_code=201)
def create_classroom(body: ClassroomCreate, user: User = Depends(require_faculty),
                     db: Session = Depends(get_db)) -> dict:
    try:
        classroom = service.create_classroom(
            db, owner_id=user.id, subject_id=body.subject_id, term_id=body.term_id,
            section=body.section,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    db.refresh(classroom, attribute_names=["owner", "subject", "term"])
    return {"classroom": _classroom_out(db, classroom, reveal_code=True)}


@router.post("/classrooms/join")
def join_classroom(body: JoinClassroomIn, user: User = Depends(require_student),
                   db: Session = Depends(get_db)) -> dict:
    try:
        enrollment = service.join_classroom(db, student_id=user.id, code=body.code)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    classroom = db.get(Classroom, enrollment.classroom_id)
    db.refresh(classroom, attribute_names=["owner", "subject", "term"])
    return {"enrolled": True, "classroom": _classroom_out(db, classroom, reveal_code=False)}


@router.get("/classrooms/{classroom_id}")
def get_classroom(classroom_id: uuid.UUID, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id)
    return {"classroom": _classroom_out(db, classroom, reveal_code=user.id == classroom.owner_id)}


@router.post("/classrooms/{classroom_id}/join-code/regenerate")
def regenerate_code(classroom_id: uuid.UUID, user: User = Depends(require_faculty),
                    db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    classroom.join_code = service.new_join_code(db)
    classroom.join_code_active = True
    db.commit()
    return {"join_code": classroom.join_code, "join_code_active": True}


@router.patch("/classrooms/{classroom_id}/join-code")
def set_code_active(classroom_id: uuid.UUID, body: JoinCodeIn,
                    user: User = Depends(require_faculty), db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    classroom.join_code_active = body.active
    db.commit()
    return {"join_code_active": classroom.join_code_active}


@router.post("/classrooms/{classroom_id}/archive")
def archive_classroom(classroom_id: uuid.UUID, user: User = Depends(require_faculty),
                      db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    classroom.archived_at = datetime.now(timezone.utc)
    classroom.join_code_active = False
    db.commit()
    return {"archived": True}


@router.post("/classrooms/{classroom_id}/enrollments/import")
async def import_enrollments(classroom_id: uuid.UUID, file: UploadFile = File(...),
                             user: User = Depends(require_faculty), db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    data = await file.read(5 * 1024 * 1024 + 1)
    if not data or len(data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Choose a class list up to 5 MB")
    try:
        result = await run_in_threadpool(
            service.import_roll_list,
            db,
            classroom,
            actor_id=user.id,
            filename=file.filename or "class-list.csv",
            data=data,
        )
    except ImportError_ as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    return result


@router.get("/classrooms/roster-template/download")
def download_roster_template(_: User = Depends(require_faculty)):
    if not ROSTER_TEMPLATE.is_file():
        raise HTTPException(status_code=404, detail="Student roster template is unavailable")
    return FileResponse(
        ROSTER_TEMPLATE,
        filename=ROSTER_TEMPLATE.name,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.get("/classrooms/provided-roster/download")
def download_provided_roster(_: User = Depends(require_faculty)):
    if not PROVIDED_ROSTER.is_file():
        raise HTTPException(status_code=404, detail="Converted roster workbook is unavailable")
    return FileResponse(
        PROVIDED_ROSTER,
        filename=PROVIDED_ROSTER.name,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.get("/classrooms/{classroom_id}/stream")
def classroom_stream(classroom_id: uuid.UUID, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id)
    posts = db.scalars(select(ClassroomPost).where(
        ClassroomPost.classroom_id == classroom.id, ClassroomPost.published_at.is_not(None),
    ).order_by(ClassroomPost.published_at.desc(), ClassroomPost.created_at.desc())).all()
    return {"posts": [_post_out(db, post) for post in posts]}


@router.post("/classrooms/{classroom_id}/posts", status_code=201)
def create_post(classroom_id: uuid.UUID, body: PostIn, user: User = Depends(require_faculty),
                db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    post = ClassroomPost(
        classroom_id=classroom.id, author_id=user.id, kind=body.kind,
        title=body.title.strip(), body=body.body.strip(), attachment_ref=body.attachment_ref,
        due_at=body.due_at, published_at=datetime.now(timezone.utc),
    )
    db.add(post)
    db.commit()
    db.refresh(post)
    from app.services import rag as rag_service

    rag_service.ingest_classroom_post(db, post.id)
    db.commit()
    return {"post": _post_out(db, post)}


@router.get("/classrooms/{classroom_id}/classwork")
def classroom_classwork(classroom_id: uuid.UUID, user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id)
    units = db.scalars(select(SyllabusTopic).where(
        SyllabusTopic.subject_id == classroom.subject_id,
    ).order_by(SyllabusTopic.unit_no, SyllabusTopic.position, SyllabusTopic.id)).all()
    resources = db.scalars(select(ClassroomResource).where(
        ClassroomResource.classroom_id == classroom.id,
    ).order_by(ClassroomResource.created_at.desc())).all()
    topic_labels = {
        str(unit.id): f"Unit {unit.unit_no} · {unit.topic_title}"
        for unit in units
    }
    tests_query = select(PeriodicTest).where(PeriodicTest.classroom_id == classroom.id)
    if user.role is Role.STUDENT:
        # Targeted intervention tests are visible only to their scheduled audience.
        tests_query = tests_query.join(
            PeriodicTestResult, PeriodicTestResult.test_id == PeriodicTest.id
        ).where(PeriodicTestResult.student_id == user.id)
    tests = db.scalars(tests_query.order_by(PeriodicTest.scheduled_on)).all()
    from app.services import rag as rag_service

    availability = rag_service.topic_material_availability(
        db, classroom_id=classroom.id, subject_id=classroom.subject_id, topics=units,
    )
    return {
        "units": [
            {
                "id": str(unit.id),
                "unit_no": unit.unit_no,
                "kind": unit.kind.value,
                "title": unit.topic_title,
                "content": unit.content,
                "coverage_status": unit.coverage_status.value,
                **availability.get(
                    str(unit.id),
                    {"has_notes": False, "note_count": 0, "note_titles": []},
                ),
            }
            for unit in units
        ],
        "resources": [
            {
                "id": str(row.id),
                "kind": row.kind.value,
                "title": row.title,
                "url": row.url,
                "unit_ref": row.unit_ref,
                "unit_label": topic_labels.get(
                    row.unit_ref, f"Unit {row.unit_ref}" if row.unit_ref else None
                ),
                "material_meta": row.material_meta or {},
                "size": row.size,
                "download_url": (
                    f"/api/classrooms/{classroom.id}/resources/{row.id}/file"
                    if row.storage_path
                    else None
                ),
            }
            for row in resources
        ],
        "tests": [{"id": str(test.id), "title": test.title, "scheduled_on": test.scheduled_on.isoformat(),
                   "unit_from": test.unit_from, "unit_to": test.unit_to, "unit_ref": test.unit_ref,
                   "topic_id": str(test.topic_id) if test.topic_id else None,
                   "kind": test.kind.value, "syllabus_scope": test.syllabus_scope,
                   "max_marks": float(test.max_marks), "questions_count": len(test.questions or [])}
                  for test in tests],
    }


@router.post("/classrooms/{classroom_id}/resources", status_code=201)
def create_resource(classroom_id: uuid.UUID, body: ResourceIn,
                    user: User = Depends(require_faculty), db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    if body.kind is ClassroomResourceKind.LINK and not body.url:
        raise HTTPException(status_code=400, detail="A link resource needs a URL")
    _validate_unit_ref(db, classroom, body.unit_ref)
    resource = ClassroomResource(
        classroom_id=classroom.id, kind=body.kind, title=body.title.strip(),
        url=body.url, unit_ref=body.unit_ref, uploaded_by=user.id,
    )
    db.add(resource)
    db.flush()
    db.add(ClassroomPost(
        classroom_id=classroom.id, author_id=user.id, kind=ClassroomPostKind.MATERIAL,
        title=resource.title, body=body.url or "", attachment_ref=str(resource.id),
    ))
    db.commit()
    db.refresh(resource)
    from app.services import rag as rag_service

    try:
        _, indexed_chunks = rag_service.ingest_classroom_resource(db, resource.id)
        db.commit()
    except Exception:  # keep the uploaded resource even if indexing fails
        db.rollback()
        logger.exception("Resource %s uploaded but RAG indexing failed", resource.id)
        indexed_chunks = 0
        db.refresh(resource)
    return {"resource": {"id": str(resource.id), "title": resource.title, "kind": resource.kind.value,
                         "url": resource.url, "unit_ref": resource.unit_ref, "rag_chunks": indexed_chunks}}


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
        return True
    except ValueError:
        return False


def _unit_number(value: str) -> int:
    text = value.lower().replace("unit", "").strip()
    try:
        return int(text)
    except ValueError:
        return -1


def _validate_unit_ref(db: Session, classroom: Classroom, unit_ref: str | None) -> None:
    if not unit_ref:
        return
    if _is_uuid(unit_ref):
        valid_unit = db.scalar(select(SyllabusTopic.id).where(
            SyllabusTopic.id == uuid.UUID(unit_ref),
            SyllabusTopic.subject_id == classroom.subject_id,
        ))
        if valid_unit is None:
            raise HTTPException(status_code=400, detail="Choose a topic from this subject's R23 syllabus")
        return
    if _unit_number(unit_ref) not in {1, 2, 3, 4, 5}:
        raise HTTPException(status_code=400, detail="Choose a unit from 1 to 5")


@router.post("/classrooms/{classroom_id}/resources/upload", status_code=201)
async def upload_resource(classroom_id: uuid.UUID, file: UploadFile = File(...),
                          title: str = Form(...), kind: ClassroomResourceKind = Form(...),
                          unit_ref: str | None = Form(default=None),
                          confirm_index: bool = Form(default=True),
                          user: User = Depends(require_faculty),
                          db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    if kind is ClassroomResourceKind.LINK:
        raise HTTPException(status_code=400, detail="Use the link resource form for URLs")
    filename = (file.filename or "").lower()
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    is_pdf = content_type == "application/pdf" or filename.endswith(".pdf")
    is_text = content_type == "text/plain" or filename.endswith(".txt")
    if not (is_pdf or is_text):
        raise HTTPException(status_code=415, detail="Upload a PDF or plain text file")
    _validate_unit_ref(db, classroom, unit_ref)
    data = await file.read(RESOURCE_MAX_BYTES + 1)
    if not data or len(data) > RESOURCE_MAX_BYTES:
        raise HTTPException(status_code=413, detail="Resource must be smaller than 10 MB")
    ai_progress.emit_step(
        "resource_receive",
        f"Receiving uploaded file · {title.strip()[:80]}",
        detail=f"{len(data) / 1024:.1f} KB ({'PDF' if is_pdf else 'Text'})",
    )
    def _persist_and_ingest() -> tuple[ClassroomResource, int, dict]:
        from app.services import material_mapper, rag as rag_service, syllabus_outline

        RESOURCE_DIR.mkdir(parents=True, exist_ok=True)
        resource_id = uuid.uuid4()
        extension = ".pdf" if is_pdf else ".txt"
        path = RESOURCE_DIR / f"{resource_id}{extension}"

        clean_title = title.strip()[:200]
        mapping: dict = {}
        effective_unit_ref = unit_ref
        file_bytes = data
        if kind is ClassroomResourceKind.SYLLABUS:
            if is_pdf:
                subject = db.get(Subject, classroom.subject_id)
                if subject is not None:
                    sliced_bytes, selected_idxs, page_texts, orig_pages = syllabus_outline.extract_subject_pdf_slice(
                        data,
                        subject_code=subject.subject_code,
                        subject_name=subject.subject_name,
                    )
                    file_bytes = sliced_bytes
                    mapping = {
                        "kind": "SYLLABUS",
                        "subject_code": subject.subject_code,
                        "isolated_pages": [p + 1 for p in selected_idxs],
                        "original_page_count": orig_pages,
                        "slice_sha256": hashlib.sha256(sliced_bytes).hexdigest(),
                    }
                    det_outline = syllabus_outline.extract_outline_deterministic(
                        page_texts,
                        selected_idxs,
                        original_page_count=orig_pages,
                    )
                    if det_outline and len(det_outline.get("units") or []) == 5:
                        mapping["outline"] = {
                            "units": det_outline["units"],
                            "notes": det_outline.get("notes", ""),
                            "model": det_outline.get("model", "r23-unit-parser"),
                        }
            path.write_bytes(file_bytes)
        else:
            path.write_bytes(file_bytes)
            pdf_title, extracted_text = material_mapper.extract_material_metadata_and_text(
                file_bytes, filename=file.filename or clean_title, title=clean_title,
            )
            mapping = material_mapper.map_material_to_syllabus(
                db,
                classroom,
                title=clean_title,
                filename=file.filename or clean_title,
                pdf_title=pdf_title,
                text=extracted_text,
                explicit_unit_ref=unit_ref,
                settings=get_settings(),
            )
            if not effective_unit_ref and mapping.get("matched_unit_no") is not None:
                if mapping.get("scope") == "TOPICS" and len(mapping.get("covered_topic_ids") or []) == 1:
                    effective_unit_ref = mapping["covered_topic_ids"][0]
                else:
                    effective_unit_ref = str(mapping["matched_unit_no"])
            if not confirm_index:
                mapping["pending_index"] = True

        resource = ClassroomResource(
            id=resource_id,
            classroom_id=classroom.id,
            kind=kind,
            title=clean_title,
            storage_path=str(path),
            unit_ref=effective_unit_ref,
            size=len(file_bytes),
            uploaded_by=user.id,
            material_meta=mapping,
        )
        db.add(resource)
        db.add(ClassroomPost(
            classroom_id=classroom.id, author_id=user.id, kind=ClassroomPostKind.MATERIAL,
            title=resource.title, body="", attachment_ref=str(resource.id),
        ))
        db.commit()

        indexed_chunks = 0
        if kind is not ClassroomResourceKind.SYLLABUS and confirm_index:
            try:
                _, indexed_chunks = rag_service.ingest_classroom_resource(db, resource.id)
                db.commit()
            except Exception:  # keep the uploaded file even if indexing fails
                db.rollback()
                logger.exception("Resource %s uploaded but RAG indexing failed", resource.id)
                db.refresh(resource)
        return resource, indexed_chunks, mapping

    resource, indexed_chunks, mapping = await run_in_threadpool(_persist_and_ingest)
    if kind is ClassroomResourceKind.SYLLABUS:
        pages_label = ", ".join(str(p) for p in (mapping.get("isolated_pages") or []))
        orig = mapping.get("original_page_count")
        detail_msg = (
            f" · isolated page(s) {pages_label} of {orig}"
            if pages_label and orig and len(mapping.get("isolated_pages") or []) < orig
            else ""
        )
        ai_progress.finish_operation(
            f'Saved syllabus "{resource.title}"{detail_msg} (0 embedding tokens used)'
        )
    elif not confirm_index:
        match_note = f" · {mapping['match_reason']}" if mapping.get("match_reason") else ""
        ai_progress.finish_operation(
            f'Detected syllabus match for "{resource.title}"{match_note} — awaiting your confirmation before indexing.'
        )
    else:
        match_note = f" · {mapping['match_reason']}" if mapping.get("match_reason") else ""
        ai_progress.finish_operation(
            f'Uploaded "{resource.title}" and indexed {indexed_chunks} searchable knowledge chunk(s){match_note}'
        )
    return {
        "id": str(resource.id),
        "title": resource.title,
        "size": resource.size,
        "unit_ref": resource.unit_ref,
        "rag_chunks": indexed_chunks,
        "pending_approval": bool(mapping.get("pending_index")),
        "topic_match": mapping or None,
    }


def _apply_resource_update(
    db: Session,
    classroom: Classroom,
    resource: ClassroomResource,
    *,
    title: str | None = None,
    topic_id: uuid.UUID | None = None,
    unit_ref: str | None = None,
    update_scope: bool = True,
    confirm_index: bool = True,
) -> tuple[str | None, int]:
    """Update a classroom resource's title and/or unit/topic mapping and sync RAG if confirmed."""
    from app.services import material_mapper, rag as rag_service

    if title is not None:
        clean_title = title.strip()[:200]
        if not clean_title:
            raise HTTPException(status_code=400, detail="Material title cannot be empty")
        resource.title = clean_title
        post = db.scalar(select(ClassroomPost).where(
            ClassroomPost.classroom_id == classroom.id,
            ClassroomPost.attachment_ref == str(resource.id),
        ))
        if post is not None:
            post.title = clean_title

    unit_label = None
    if resource.kind is ClassroomResourceKind.SYLLABUS:
        if update_scope and (topic_id is not None or unit_ref is not None):
            raise HTTPException(status_code=400, detail="The syllabus PDF defines structure only; map uploaded notes or PDFs instead")
        db.commit()
        return None, 0

    existing_meta = dict(getattr(resource, "material_meta", None) or {})
    if update_scope:
        if topic_id is not None:
            topic = db.scalar(select(SyllabusTopic).where(
                SyllabusTopic.id == topic_id,
                SyllabusTopic.subject_id == classroom.subject_id,
                SyllabusTopic.kind == TopicKind.TOPIC,
            ))
            if topic is None:
                raise HTTPException(status_code=400, detail="Choose a topic from this classroom's registered syllabus")
            resource.unit_ref = str(topic.id)
            mapping = material_mapper.map_material_to_syllabus(
                db, classroom, title=resource.title, explicit_unit_ref=str(topic.id),
            )
            unit_label = f"Unit {topic.unit_no} · {topic.topic_title}"
        elif unit_ref:
            _validate_unit_ref(db, classroom, unit_ref)
            resource.unit_ref = unit_ref
            mapping = material_mapper.map_material_to_syllabus(
                db, classroom, title=resource.title, explicit_unit_ref=unit_ref,
            )
            unit_label = f"Unit {_unit_number(unit_ref)}"
        else:
            resource.unit_ref = None
            mapping = {"mapping_status": "UNMAPPED", "scope": "CLASSROOM", "match_reason": "Classroom-wide material"}
    else:
        mapping = existing_meta
        if resource.unit_ref:
            try:
                topic = db.get(SyllabusTopic, uuid.UUID(resource.unit_ref))
                if topic is not None:
                    unit_label = f"Unit {topic.unit_no} · {topic.topic_title}"
            except ValueError:
                unit_no = _unit_number(resource.unit_ref)
                if unit_no is not None:
                    unit_label = f"Unit {unit_no}"

    if confirm_index:
        mapping.pop("pending_index", None)
    resource.material_meta = mapping
    db.flush()

    chunks = 0
    if confirm_index and not mapping.get("pending_index"):
        _, chunks = rag_service.ingest_classroom_resource(db, resource.id)
    db.commit()
    return unit_label, chunks


@router.patch("/classrooms/{classroom_id}/resources/{resource_id}/topic")
def set_resource_topic(classroom_id: uuid.UUID, resource_id: uuid.UUID,
                       body: ResourceTopicIn, user: User = Depends(require_faculty),
                       db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    resource = db.scalar(select(ClassroomResource).where(
        ClassroomResource.id == resource_id, ClassroomResource.classroom_id == classroom.id,
    ))
    if resource is None:
        raise HTTPException(status_code=404, detail="Classroom resource not found")
    unit_label, chunks = _apply_resource_update(
        db, classroom, resource,
        topic_id=body.topic_id,
        unit_ref=body.unit_ref,
        update_scope=True,
        confirm_index=True,
    )
    return {
        "saved": True,
        "unit_ref": resource.unit_ref,
        "unit_label": unit_label,
        "rag_chunks": chunks,
    }


@router.patch("/classrooms/{classroom_id}/resources/{resource_id}")
def update_resource(classroom_id: uuid.UUID, resource_id: uuid.UUID,
                    body: ResourceUpdateIn, user: User = Depends(require_faculty),
                    db: Session = Depends(get_db)) -> dict:
    """Update an uploaded material's title and/or unit/topic mapping, confirming RAG indexing if requested."""
    classroom = _scope(db, user, classroom_id, write=True)
    resource = db.scalar(select(ClassroomResource).where(
        ClassroomResource.id == resource_id, ClassroomResource.classroom_id == classroom.id,
    ))
    if resource is None:
        raise HTTPException(status_code=404, detail="Classroom resource not found")
    fields = body.model_fields_set
    update_scope = ("topic_id" in fields) or ("unit_ref" in fields)
    unit_label, chunks = _apply_resource_update(
        db,
        classroom,
        resource,
        title=body.title if "title" in fields else None,
        topic_id=body.topic_id,
        unit_ref=body.unit_ref,
        update_scope=update_scope,
        confirm_index=body.confirm_index,
    )
    ai_progress.finish_operation(
        f'Saved "{resource.title}" and indexed {chunks} searchable knowledge chunk(s).'
        if body.confirm_index and resource.kind is not ClassroomResourceKind.SYLLABUS
        else f'Updated "{resource.title}".'
    )
    return {
        "saved": True,
        "id": str(resource.id),
        "title": resource.title,
        "unit_ref": resource.unit_ref,
        "unit_label": unit_label,
        "material_meta": resource.material_meta or {},
        "rag_chunks": chunks,
    }


@router.delete("/classrooms/{classroom_id}/resources/{resource_id}")
def delete_resource(classroom_id: uuid.UUID, resource_id: uuid.UUID,
                    user: User = Depends(require_faculty),
                    db: Session = Depends(get_db)) -> dict:
    """Delete an uploaded classroom material, its stream post, its stored file, and its RAG index."""
    classroom = _scope(db, user, classroom_id, write=True)
    resource = db.scalar(select(ClassroomResource).where(
        ClassroomResource.id == resource_id, ClassroomResource.classroom_id == classroom.id,
    ))
    if resource is None:
        raise HTTPException(status_code=404, detail="Classroom resource not found")
    from app.services import rag as rag_service

    title = resource.title
    storage_path = resource.storage_path
    rag_service.delete_document_by_ref(db, f"resource:{resource.id}")
    db.execute(delete(ClassroomPost).where(
        ClassroomPost.classroom_id == classroom.id,
        ClassroomPost.attachment_ref == str(resource.id),
    ))
    db.delete(resource)
    db.commit()
    if storage_path:
        try:
            Path(storage_path).unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not remove deleted resource file %s", storage_path)
    return {"deleted": True, "id": str(resource_id), "title": title}


@router.post("/classrooms/{classroom_id}/syllabus/scan", status_code=201)
async def scan_syllabus(classroom_id: uuid.UUID,
                        file: UploadFile | None = File(default=None),
                        resource_id: uuid.UUID | None = Form(default=None),
                        title: str = Form(default=""),
                        force: bool = Form(default=False),
                        subject_code: str = Form(...), subject_name: str = Form(...),
                        user: User = Depends(require_faculty),
                        db: Session = Depends(get_db)) -> dict:
    """Extract a five-unit syllabus outline from the relevant subject page(s), reusing cached outlines."""
    classroom = _scope(db, user, classroom_id, write=True)
    subject = db.get(Subject, classroom.subject_id)
    if subject is None:
        raise HTTPException(status_code=400, detail="Choose a catalogue subject before uploading its syllabus")
    if (subject_code.strip().casefold() != subject.subject_code.strip().casefold()
            or subject_name.strip().casefold() != subject.subject_name.strip().casefold()):
        raise HTTPException(status_code=400, detail="The subject code and name must match this classroom's selected subject")

    existing_resource = None
    if resource_id is not None:
        existing_resource = db.scalar(select(ClassroomResource).where(
            ClassroomResource.id == resource_id,
            ClassroomResource.classroom_id == classroom.id,
        ))
        if (existing_resource is None or not existing_resource.storage_path
                or not Path(existing_resource.storage_path).is_file()):
            raise HTTPException(status_code=404, detail="The selected classroom file was not found")
        if Path(existing_resource.storage_path).suffix.lower() != ".pdf":
            raise HTTPException(status_code=415, detail="Choose an uploaded PDF syllabus file")
        data = Path(existing_resource.storage_path).read_bytes()
        if not data or len(data) > RESOURCE_MAX_BYTES:
            raise HTTPException(status_code=413, detail="Syllabus PDF must be smaller than 10 MB")
        resource = existing_resource
    else:
        if file is None or not (file.filename or "").strip():
            raise HTTPException(status_code=400, detail="Choose an already uploaded PDF syllabus or upload a new PDF")
        if not (file.filename or "").lower().endswith(".pdf"):
            raise HTTPException(status_code=415, detail="Upload the syllabus as a PDF")
        data = await file.read(RESOURCE_MAX_BYTES + 1)
        if not data or len(data) > RESOURCE_MAX_BYTES:
            raise HTTPException(status_code=413, detail="Syllabus PDF must be smaller than 10 MB")

    ai_progress.emit_step(
        "syllabus_receive",
        "Receiving syllabus document",
        detail=f"{subject.subject_code} · {subject.subject_name}",
    )
    from app.services import rag as rag_service
    from app.services.syllabus_outline import SyllabusOutlineError, extract_outline, extract_subject_pdf_slice

    sliced_data, selected_idxs, _, detected_pages = await run_in_threadpool(
        extract_subject_pdf_slice,
        data,
        subject_code=subject.subject_code,
        subject_name=subject.subject_name,
    )
    existing_meta = dict(getattr(existing_resource, "material_meta", None) or {}) if existing_resource else {}
    if existing_meta.get("isolated_pages") and existing_meta.get("original_page_count") and len(sliced_data) == len(data):
        isolated_pages_1based = [int(p) for p in existing_meta["isolated_pages"]]
        orig_pages = int(existing_meta["original_page_count"])
    else:
        isolated_pages_1based = [p + 1 for p in selected_idxs]
        orig_pages = detected_pages
    slice_hash = hashlib.sha256(sliced_data).hexdigest()

    # Check if this exact subject syllabus slice already has an extracted 5-unit outline cached.
    cached_outline_payload = None
    if not force:
        candidate_resources = db.scalars(
            select(ClassroomResource)
            .join(Classroom, Classroom.id == ClassroomResource.classroom_id)
            .where(
                Classroom.subject_id == subject.id,
                ClassroomResource.kind == ClassroomResourceKind.SYLLABUS,
            )
            .order_by(ClassroomResource.created_at.desc())
        ).all()
        for res_row in candidate_resources:
            rmeta = res_row.material_meta or {}
            cached_candidate = rmeta.get("outline")
            if (
                rmeta.get("slice_sha256") == slice_hash
                and isinstance(cached_candidate, dict)
                and len(cached_candidate.get("units") or []) == 5
            ):
                cached_outline_payload = cached_candidate
                break

    def _persist_syllabus_slice(outline_data: dict | None) -> ClassroomResource:
        nonlocal resource
        new_meta = {
            "kind": "SYLLABUS",
            "subject_code": subject.subject_code,
            "isolated_pages": isolated_pages_1based,
            "original_page_count": orig_pages,
            "slice_sha256": slice_hash,
        }
        if isinstance(outline_data, dict) and outline_data.get("units"):
            new_meta["outline"] = {
                "units": outline_data["units"],
                "notes": outline_data.get("notes", ""),
            }
        if existing_resource is None:
            RESOURCE_DIR.mkdir(parents=True, exist_ok=True)
            new_resource_id = uuid.uuid4()
            path = RESOURCE_DIR / f"{new_resource_id}.pdf"
            path.write_bytes(sliced_data)
            resource = ClassroomResource(
                id=new_resource_id, classroom_id=classroom.id, kind=ClassroomResourceKind.SYLLABUS,
                title=(title.strip() or Path(file.filename or "Syllabus.pdf").stem)[:200],
                storage_path=str(path), size=len(sliced_data), uploaded_by=user.id,
                material_meta=new_meta,
            )
            db.add(resource)
            db.add(ClassroomPost(
                classroom_id=classroom.id, author_id=user.id, kind=ClassroomPostKind.MATERIAL,
                title=resource.title, body="", attachment_ref=str(resource.id),
            ))
        else:
            if not (resource.title or "").strip():
                resource.title = (title.strip() or "Syllabus")[:200]
            if resource.storage_path and len(sliced_data) < len(data):
                Path(resource.storage_path).write_bytes(sliced_data)
                resource.size = len(sliced_data)
            resource.material_meta = new_meta
        rag_service.delete_document_by_ref(db, f"resource:{resource.id}")
        db.commit()
        return resource

    if cached_outline_payload is not None:
        ai_progress.emit_step(
            "syllabus_cached",
            "Reused cached 5-unit syllabus outline",
            status="done",
            detail=f"Page(s) {', '.join(str(p) for p in isolated_pages_1based) or '1'} of {orig_pages} · 0 AI tokens spent",
        )
        normalized_cached_units = [
            {
                "unit_no": unit.get("unit_no"),
                "title": unit.get("title", ""),
                "summary": "",
                "topics": [
                    {"title": topic.get("title", ""), "summary": ""}
                    for topic in (unit.get("topics") or [])
                ],
            }
            for unit in (cached_outline_payload.get("units") or [])
        ]
        cached_clean = {
            "units": normalized_cached_units,
            "notes": cached_outline_payload.get("notes", ""),
        }
        resource = await run_in_threadpool(_persist_syllabus_slice, cached_clean)
        topic_count = sum(len(unit.get("topics") or []) for unit in normalized_cached_units)
        outline = {
            "units": normalized_cached_units,
            "notes": cached_clean["notes"],
            "model": cached_outline_payload.get("model") or "cached",
            "extraction_mode": "cached",
            "cached": True,
            "page_count": orig_pages,
            "source_pages": isolated_pages_1based,
            "resource_id": str(resource.id),
            "resource_title": resource.title,
            "subject_code": subject.subject_code,
            "subject_name": subject.subject_name,
            "rag_chunks": 0,
            "review_required": True,
        }
        ai_progress.finish_operation(
            f"Loaded cached 5 units and {topic_count} topics from page(s) "
            f"{', '.join(str(p) for p in isolated_pages_1based) or '1'} (0 AI tokens used)."
        )
        return outline

    try:
        outline = await run_in_threadpool(
            extract_outline,
            raw_bytes=sliced_data,
            subject_code=subject.subject_code,
            subject_name=subject.subject_name,
            settings=get_settings(),
            original_page_count=orig_pages,
            isolated_pages_1based=isolated_pages_1based,
        )
    except SyllabusOutlineError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None

    outline.pop("_source_text", None)
    resource = await run_in_threadpool(_persist_syllabus_slice, outline)
    outline["cached"] = False
    outline["resource_id"] = str(resource.id)
    outline["resource_title"] = resource.title
    outline["subject_code"] = subject.subject_code
    outline["subject_name"] = subject.subject_name
    outline["rag_chunks"] = 0
    outline["review_required"] = True
    topic_count = sum(len(unit["topics"]) for unit in outline.get("units") or [])
    ai_progress.finish_operation(
        f"Extracted 5 units and {topic_count} topics from page(s) "
        f"{', '.join(str(p) for p in outline.get('source_pages') or [1])} of {orig_pages}. Ready for final review."
    )
    return outline


@router.post("/classrooms/{classroom_id}/syllabus/register")
def register_syllabus(classroom_id: uuid.UUID, body: SyllabusRegisterIn,
                      user: User = Depends(require_faculty), db: Session = Depends(get_db)) -> dict:
    """Save the faculty-approved topic map and refresh the syllabus RAG index."""
    classroom = _scope(db, user, classroom_id, write=True)
    subject = db.get(Subject, classroom.subject_id)
    if subject is None or subject.subject_code.casefold() != body.subject_code.strip().casefold() \
            or subject.subject_name.casefold() != body.subject_name.strip().casefold():
        raise HTTPException(status_code=400, detail="This outline belongs to a different subject")
    resource = db.scalar(select(ClassroomResource).where(
        ClassroomResource.id == body.resource_id,
        ClassroomResource.classroom_id == classroom.id,
        ClassroomResource.kind == ClassroomResourceKind.SYLLABUS,
    ))
    if resource is None:
        raise HTTPException(status_code=404, detail="Scanned syllabus upload was not found in this classroom")

    existing = db.scalars(select(SyllabusTopic).where(
        SyllabusTopic.subject_id == subject.id,
    )).all()
    if existing and not body.replace_existing:
        raise HTTPException(status_code=409, detail="This subject already has a registered syllabus. Confirm replacement to update its topic map.")
    if existing:
        from app.services import rag as rag_service
        for unit_no in range(1, 6):
            rag_service.delete_document_by_ref(db, f"syllabus:{subject.id}:unit:{unit_no}")
        for old_topic in existing:
            if old_topic.kind == TopicKind.TOPIC:
                rag_service.delete_document_by_ref(db, f"syllabus:{subject.id}:topic:{old_topic.id}")
        db.execute(delete(SyllabusTopic).where(SyllabusTopic.subject_id == subject.id))
        db.flush()

    ai_progress.emit_step(
        "syllabus_register_save",
        "Saving approved 5-unit syllabus map",
        detail=f"{subject.subject_code} · {sum(len(u.topics) for u in body.units)} topics",
    )
    for unit in sorted(body.units, key=lambda item: item.unit_no):
        from app.services.rag import sanitize_text

        unit_title = sanitize_text(unit.title).strip()
        db.add(SyllabusTopic(
            subject_id=subject.id, kind=TopicKind.UNIT, unit_no=unit.unit_no,
            topic_title=unit_title, content="",
            position=0,
        ))
        for position, topic in enumerate(unit.topics, start=1):
            topic_title = sanitize_text(topic.title).strip()
            db.add(SyllabusTopic(
                subject_id=subject.id, kind=TopicKind.TOPIC, unit_no=unit.unit_no,
                topic_title=topic_title, content="",
                position=position,
            ))
    db.flush()
    indexed_documents, chunk_count = 0, 0
    db.commit()
    topic_total = sum(len(unit.topics) for unit in body.units)
    ai_progress.finish_operation(
        f"Registered 5 syllabus units and {topic_total} topics (structure only — upload notes to index study content)."
    )
    return {
        "registered": True,
        "subject_code": subject.subject_code,
        "subject_name": subject.subject_name,
        "units": len(body.units),
        "topics": topic_total,
        "indexed_documents": indexed_documents,
        "rag_chunks": chunk_count,
    }


@router.patch("/classrooms/{classroom_id}/syllabus/coverage")
def update_syllabus_coverage(classroom_id: uuid.UUID, body: TopicCoverageIn,
                             user: User = Depends(require_faculty),
                             db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    topic = db.scalar(select(SyllabusTopic).where(
        SyllabusTopic.id == body.topic_id,
        SyllabusTopic.subject_id == classroom.subject_id,
    ))
    if topic is None:
        raise HTTPException(status_code=404, detail="Syllabus topic not found")
    target = CoverageStatus.COVERED if body.covered else CoverageStatus.NOT_STARTED
    unit_topics = db.scalars(select(SyllabusTopic).where(
        SyllabusTopic.subject_id == classroom.subject_id,
        SyllabusTopic.unit_no == topic.unit_no,
        SyllabusTopic.kind == TopicKind.TOPIC,
    )).all()
    if topic.kind is TopicKind.UNIT:
        topic.coverage_status = target
        for row in unit_topics:
            row.coverage_status = target
        unit_covered = body.covered
        updated_topics = len(unit_topics)
    else:
        topic.coverage_status = target
        unit = db.scalar(select(SyllabusTopic).where(
            SyllabusTopic.subject_id == classroom.subject_id,
            SyllabusTopic.unit_no == topic.unit_no,
            SyllabusTopic.kind == TopicKind.UNIT,
        ))
        unit_covered = bool(unit_topics) and all(
            row.coverage_status is CoverageStatus.COVERED for row in unit_topics
        )
        if unit is not None:
            unit.coverage_status = CoverageStatus.COVERED if unit_covered else CoverageStatus.NOT_STARTED
        updated_topics = 1
    db.commit()
    return {"topic_id": str(topic.id), "covered": body.covered, "unit_no": topic.unit_no,
            "unit_covered": unit_covered, "updated_topics": updated_topics}


@router.post("/classrooms/{classroom_id}/topics/{topic_id}/study-sheet")
def create_topic_study_sheet(classroom_id: uuid.UUID, topic_id: uuid.UUID,
                             user: User = Depends(get_current_user),
                             db: Session = Depends(get_db)) -> Response:
    classroom = _scope(db, user, classroom_id)
    from app.services.revision_guides import RevisionGuideError, create_topic_study_sheet as build_sheet
    try:
        content, model, title = build_sheet(db, classroom, topic_id)
    except RevisionGuideError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    slug = "".join(char.lower() if char.isalnum() else "-" for char in title).strip("-")[:72]
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="axiom-{slug or "topic"}-study-sheet.pdf"',
                 "X-Axiom-Model": model[:160]},
    )


@router.post("/classrooms/{classroom_id}/topic-quizzes", status_code=201)
def create_ai_topic_quiz(classroom_id: uuid.UUID, body: AIQuizIn,
                         user: User = Depends(require_faculty),
                         db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    from app.services.quizzes import (
        QuizError, generate_resource_quiz, generate_topic_quiz,
    )
    try:
        if body.resource_id is not None:
            return generate_resource_quiz(db, classroom, faculty_id=user.id,
                                          resource_id=body.resource_id, title=body.title)
        if body.topic_id is None:
            raise QuizError("Choose a syllabus topic or an uploaded file for the quiz")
        return generate_topic_quiz(db, classroom, faculty_id=user.id,
                                   topic_id=body.topic_id, title=body.title)
    except QuizError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None


@router.post("/classrooms/{classroom_id}/critical-students/evaluate")
def evaluate_critical_students(classroom_id: uuid.UUID, body: ClassificationMethodIn,
                               user: User = Depends(require_faculty),
                               db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    from app.services.quizzes import QuizError, evaluate_classroom
    try:
        return evaluate_classroom(db, classroom, method=body.method)
    except QuizError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None


@router.get("/classrooms/{classroom_id}/tests/{test_id}/quiz")
def get_classroom_quiz(classroom_id: uuid.UUID, test_id: uuid.UUID,
                       user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id)
    test = db.get(PeriodicTest, test_id)
    if test is None or test.classroom_id != classroom.id or not test.questions:
        raise HTTPException(status_code=404, detail="Online quiz not found")
    result = db.scalar(select(PeriodicTestResult).where(
        PeriodicTestResult.test_id == test.id,
        PeriodicTestResult.student_id == user.id,
    )) if user.role is Role.STUDENT else None
    if user.role is Role.STUDENT and result is None:
        raise HTTPException(status_code=404, detail="Online quiz not found")
    from app.services.quizzes import public_question
    attempted = result is not None and result.marks is not None
    return {
        "id": str(test.id), "title": test.title, "kind": test.kind.value,
        "syllabus_scope": test.syllabus_scope, "max_marks": float(test.max_marks),
        "attempted": attempted,
        "questions": [public_question(question, reveal_answer=user.role is Role.FACULTY or attempted)
                      for question in test.questions],
        "result": {"marks": float(result.marks), "max_marks": float(test.max_marks),
                   "answers": result.answers or []} if attempted else None,
    }


@router.post("/classrooms/{classroom_id}/tests/{test_id}/attempt")
def submit_classroom_quiz(classroom_id: uuid.UUID, test_id: uuid.UUID, body: QuizAttemptIn,
                          user: User = Depends(require_student), db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id)
    test = db.get(PeriodicTest, test_id)
    if test is None or test.classroom_id != classroom.id:
        raise HTTPException(status_code=404, detail="Quiz not found")
    from app.services.quizzes import QuizError, submit_quiz_attempt
    try:
        return submit_quiz_attempt(db, test, user.id,
                                   [answer.model_dump() for answer in body.answers])
    except QuizError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None


@router.get("/classrooms/{classroom_id}/resources/{resource_id}/file")
def download_resource(classroom_id: uuid.UUID, resource_id: uuid.UUID,
                      user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    classroom = _scope(db, user, classroom_id)
    resource = db.scalar(select(ClassroomResource).where(
        ClassroomResource.id == resource_id, ClassroomResource.classroom_id == classroom.id,
    ))
    if resource is None or not resource.storage_path or not Path(resource.storage_path).is_file():
        raise HTTPException(status_code=404, detail="Resource not found")
    return FileResponse(resource.storage_path, filename=Path(resource.storage_path).name)


@router.get("/classrooms/{classroom_id}/people")
def classroom_people(classroom_id: uuid.UUID, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id)
    owner = db.get(User, classroom.owner_id)
    rows = db.execute(
        select(User, StudentProfile)
        .join(ClassroomEnrollment, ClassroomEnrollment.student_id == User.id)
        .join(StudentProfile, StudentProfile.user_id == User.id)
        .where(ClassroomEnrollment.classroom_id == classroom.id)
        .order_by(StudentProfile.roll_number)
    ).all()
    classifications = {
        row.student_id: row for row in db.scalars(select(StudentClassification).where(
            StudentClassification.classroom_id == classroom.id,
            StudentClassification.is_current.is_(True),
        )).all()
    }
    students = [{"id": str(person.id), "full_name": person.full_name,
                 "roll_number": profile.roll_number,
                 "band": (classifications[person.id].band.value
                          if person.id in classifications
                          and (user.role is Role.FACULTY or person.id == user.id) else None)}
                for person, profile in rows]
    return {"faculty": {"id": str(owner.id), "full_name": owner.full_name} if owner else None,
            "students": students}


@router.get("/classrooms/{classroom_id}/marks")
def classroom_marks(classroom_id: uuid.UUID, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id)
    enrollments = db.scalars(select(ClassroomEnrollment.student_id).where(
        ClassroomEnrollment.classroom_id == classroom.id,
    )).all()
    term = db.get(AcademicTerm, classroom.term_id)
    student_ids = enrollments if user.role is Role.FACULTY else [user.id]
    rows = db.execute(
        select(AcademicRecord, StudentProfile, User)
        .join(StudentProfile, StudentProfile.user_id == AcademicRecord.student_id)
        .join(User, User.id == AcademicRecord.student_id)
        .where(AcademicRecord.student_id.in_(student_ids),
               AcademicRecord.subject_id == classroom.subject_id,
               AcademicRecord.term == (term.name if term else ""))
        .order_by(StudentProfile.roll_number, AcademicRecord.assessment_type)
    ).all()
    marks = [{"student_id": str(person.id), "student_name": person.full_name,
              "roll_number": profile.roll_number,
              "assessment": record.assessment_type.value,
              "marks": float(record.marks) if record.marks is not None else None,
              "max_marks": float(record.max_marks) if record.max_marks is not None else None}
             for record, profile, person in rows]
    grouped: dict[str, list[float]] = {}
    for row in marks:
        if row["marks"] is not None and row["max_marks"]:
            grouped.setdefault(row["assessment"], []).append(row["marks"] * 100 / row["max_marks"])
    distribution = [{"assessment": name, "count": len(values),
                     "average_percent": round(sum(values) / len(values), 2),
                     "minimum_percent": round(min(values), 2), "maximum_percent": round(max(values), 2)}
                    for name, values in sorted(grouped.items())]
    return {"marks": marks, "distribution": distribution, "student_view": user.role is Role.STUDENT}


@router.get("/classrooms/{classroom_id}/marks/template")
def download_classroom_marks_template(
    classroom_id: uuid.UUID,
    format: Literal["csv", "xlsx"] = Query(default="csv"),
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> Response:
    """Download a pre-filled marks list that can be edited and uploaded manually."""
    classroom = _scope(db, user, classroom_id)
    subject = db.get(Subject, classroom.subject_id)
    term = db.get(AcademicTerm, classroom.term_id)
    if subject is None or term is None:
        raise HTTPException(status_code=409, detail="Classroom subject or term is unavailable")
    student_rows = db.execute(
        select(StudentProfile.roll_number, User.full_name, StudentProfile.user_id)
        .join(User, User.id == StudentProfile.user_id)
        .join(ClassroomEnrollment, ClassroomEnrollment.student_id == StudentProfile.user_id)
        .where(ClassroomEnrollment.classroom_id == classroom.id)
        .order_by(StudentProfile.roll_number, User.full_name)
    ).all()
    if not student_rows:
        raise HTTPException(
            status_code=409,
            detail="Import the classroom roster before downloading a marks list",
        )
    from app.services import marks_export
    from app.services.assessment import scheme_for

    scheme = scheme_for(db, subject.course_type, subject.regulation)
    existing_marks = {
        (record.student_id, record.assessment_type): (record.marks, record.max_marks)
        for record in db.scalars(select(AcademicRecord).where(
            AcademicRecord.subject_id == subject.id,
            AcademicRecord.term == term.name,
            AcademicRecord.student_id.in_([row[2] for row in student_rows]),
        )).all()
        if record.marks is not None
    }
    headers, rows = marks_export.build_marks_sheet(
        classroom_id=classroom.id,
        subject_code=subject.subject_code,
        subject_name=subject.subject_name,
        term=term.name,
        students=[(roll_number, full_name, student_id)
                  for roll_number, full_name, student_id in student_rows],
        scheme=scheme,
        existing_marks=existing_marks,
    )
    safe_name = "".join(
        char if char.isalnum() or char in "-_" else "-"
        for char in f"{subject.subject_code}-{classroom.section}"
    )
    if format == "xlsx":
        content = marks_export.render_xlsx(headers, rows)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        content = marks_export.render_csv(headers, rows)
        media_type = "text/csv; charset=utf-8"
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="axiom-{safe_name}-marks.{format}"'
        },
    )


@router.post("/classrooms/{classroom_id}/baseline", status_code=201)
def schedule_classroom_baseline(classroom_id: uuid.UUID, body: BaselineIn,
                                user: User = Depends(require_faculty),
                                db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    term = db.get(AcademicTerm, classroom.term_id)
    if term is None:
        raise HTTPException(status_code=409, detail="The classroom term is unavailable")
    student_ids = db.scalars(select(ClassroomEnrollment.student_id).where(
        ClassroomEnrollment.classroom_id == classroom.id,
    )).all()
    if not student_ids:
        raise HTTPException(status_code=409, detail="Import or enroll the classroom roster before scheduling a baseline")
    max_unit = db.scalar(select(func.max(SyllabusTopic.unit_no)).where(
        SyllabusTopic.subject_id == classroom.subject_id,
        SyllabusTopic.unit_no.is_not(None),
    )) or 0
    test = PeriodicTest(
        subject_id=classroom.subject_id, classroom_id=classroom.id, term=term.name,
        title=body.title.strip(), syllabus_scope=(
            f"Baseline across Units 1-{max_unit}" if max_unit else "Baseline across the available syllabus"
        ),
        unit_from=1 if max_unit else 0, unit_to=int(max_unit), unit_ref=(
            f"1-{max_unit}" if max_unit else None
        ), kind=PeriodicTestKind.BASELINE, scheduled_on=body.scheduled_on,
        max_marks=body.max_marks, audience=TestAudience.ALL,
        rationale="Scheduled for every enrolled student across the classroom syllabus.",
        created_by=user.id,
    )
    db.add(test)
    db.flush()
    for student_id in student_ids:
        db.add(PeriodicTestResult(test_id=test.id, student_id=student_id, baseline_percent=None))
    db.add(ClassroomPost(
        classroom_id=classroom.id, author_id=user.id, kind=ClassroomPostKind.TEST,
        title=test.title,
        body=f"Baseline assessment scheduled for {body.scheduled_on.isoformat()} across the available syllabus.",
    ))
    db.commit()
    return {"id": str(test.id), "title": test.title, "kind": test.kind.value,
            "scheduled_on": test.scheduled_on.isoformat(), "unit_from": test.unit_from,
            "unit_to": test.unit_to, "max_marks": float(test.max_marks),
            "students_scheduled": len(student_ids), "assessment_type": AssessmentType.BASELINE.value}


@router.get("/classrooms/{classroom_id}/classification")
def read_classification(classroom_id: uuid.UUID, user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id)
    if user.role is Role.STUDENT:
        row = db.scalar(select(StudentClassification).where(
            StudentClassification.classroom_id == classroom.id,
            StudentClassification.student_id == user.id,
            StudentClassification.is_current.is_(True),
        ).order_by(StudentClassification.computed_at.desc()).limit(1))
        if row is None:
            return {"classification": None, "computed": False}
        evidence = row.contributions or {}
        quantile = get_settings().critical_quantile
        bottom_count = int((row.cohort_size * quantile) + 0.999999)
        cutoff = row.cohort_size - bottom_count + 1 if bottom_count else row.cohort_size + 1
        rank_band = (
            "Not ranked yet: insufficient assessment data"
            if row.rank is None or row.band is ClassificationBand.INSUFFICIENT_DATA
            else f"Bottom {quantile * 100:g}%" if row.rank >= cutoff
            else f"Above the bottom {quantile * 100:g}%"
        )
        return {"computed": True, "classification": {
            "band": row.band.value, "score": float(row.score) if row.score is not None else None,
            "rank_band": rank_band, "reason": evidence.get("reason", ""),
            "assessment_count": evidence.get("assessment_count", 0),
            "required_assessments": evidence.get("required_assessments", 2),
            "trend_signal": evidence.get("trend_signal"),
            "contributions": evidence.get("subjects", []),
            "computed_at": row.computed_at.isoformat(),
        }}

    joined = db.execute(
        select(StudentClassification, StudentProfile, User)
        .join(StudentProfile, StudentProfile.user_id == StudentClassification.student_id)
        .join(User, User.id == StudentClassification.student_id)
        .where(StudentClassification.classroom_id == classroom.id,
               StudentClassification.is_current.is_(True))
    ).all()
    joined.sort(key=lambda item: (item[0].rank is None, item[0].rank or 0, item[1].roll_number))
    distribution = {band.value: 0 for band in ClassificationBand}
    students = []
    for row, profile, person in joined:
        distribution[row.band.value] += 1
        evidence = row.contributions or {}
        subject = (evidence.get("subjects") or [{}])[0]
        students.append({
            "student_id": str(person.id), "full_name": person.full_name,
            "roll_number": profile.roll_number, "subject_code": subject.get("subject_code", ""),
            "score": float(row.score) if row.score is not None else None,
            "band": row.band.value, "rank": row.rank, "cohort_size": row.cohort_size,
            "assessment_count": evidence.get("assessment_count", 0),
            "reason": evidence.get("reason", ""), "trend_percent": subject.get("trend_percent"),
            "trend_signal": evidence.get("trend_signal"),
            "contributions": evidence.get("subjects", []),
        })
    return {"computed": bool(joined), "classroom_id": str(classroom.id),
            "cohort_size": len(joined), "distribution": distribution, "students": students}


@router.post("/classrooms/{classroom_id}/classification/recompute")
def recompute_classification(classroom_id: uuid.UUID, user: User = Depends(require_faculty),
                             db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    from app.services.quizzes import QuizError, evaluate_classroom

    try:
        return evaluate_classroom(db, classroom, method="TEST_AND_MARKS")
    except QuizError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None


@router.post("/classrooms/{classroom_id}/intervention-plans")
def create_critical_plans(classroom_id: uuid.UUID, user: User = Depends(require_faculty),
                          db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    from app.services import planner

    ai_progress.emit_step(
        "plans_load",
        "Loading critical cohort evidence",
        detail="Reading quiz outcomes, weak syllabus areas, and marks",
    )
    critical = db.scalars(select(StudentClassification).where(
        StudentClassification.classroom_id == classroom.id,
        StudentClassification.is_current.is_(True),
        StudentClassification.band == ClassificationBand.CRITICAL,
    ).order_by(StudentClassification.rank)).all()
    if not critical:
        ai_progress.finish_operation("No students are currently classified as critical.")
        return {"created": 0, "plans": [], "message": "No students are currently classified CRITICAL."}
    plans = []
    ai_progress.emit_step(
        "plans_build",
        f"Generating intervention plans for {len(critical)} critical student(s)",
        detail="Prioritizing weak syllabus units and actionable study steps",
    )
    for row in critical:
        try:
            plan = planner.generate_classroom_plan(
                db, classroom, row.student_id, actor_id=user.id,
                trigger=RevisionTrigger.MANUAL,
            )
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error)) from None
        person = db.get(User, row.student_id)
        plans.append({"student_id": str(row.student_id), "full_name": person.full_name if person else "Student",
                      "plan_id": str(plan.id), "version": plan.version, "engine": "rules",
                      "classroom_id": str(classroom.id)})
    ai_progress.finish_operation(
        f"Created {len(plans)} intervention plan(s) for critical students in this classroom."
    )
    return {"created": len(plans), "plans": plans}


def _classroom_student(
    db: Session, user: User, classroom_id: uuid.UUID, student_id: uuid.UUID,
    *, write: bool = False,
) -> Classroom:
    classroom = _scope(db, user, classroom_id, write=write and user.role is Role.FACULTY)
    if user.role is Role.STUDENT and student_id != user.id:
        raise HTTPException(status_code=404, detail="Student not found in this classroom")
    if db.get(ClassroomEnrollment, (classroom.id, student_id)) is None:
        raise HTTPException(status_code=404, detail="Student not found in this classroom")
    return classroom


def _current_classification(db: Session, classroom_id: uuid.UUID, student_id: uuid.UUID):
    return db.scalar(select(StudentClassification).where(
        StudentClassification.classroom_id == classroom_id,
        StudentClassification.student_id == student_id,
        StudentClassification.is_current.is_(True),
    ))


def _intervention_out(db: Session, classroom: Classroom, student_id: uuid.UUID) -> dict:
    classification = _current_classification(db, classroom.id, student_id)
    critical = classification is not None and classification.band is ClassificationBand.CRITICAL
    if not critical:
        return {"critical": False, "classification_band": classification.band.value if classification else None,
                "plan": None}
    plan = db.scalar(select(InterventionPlan).where(
        InterventionPlan.classroom_id == classroom.id,
        InterventionPlan.student_id == student_id,
    ).order_by(InterventionPlan.version.desc()).limit(1))
    if plan is None:
        return {"critical": True, "classification_band": "CRITICAL", "plan": None}
    priorities = db.execute(
        select(PlanPriority, Subject, SyllabusTopic)
        .join(Subject, Subject.id == PlanPriority.subject_id)
        .outerjoin(SyllabusTopic, SyllabusTopic.id == PlanPriority.topic_id)
        .where(PlanPriority.plan_id == plan.id)
        .order_by(PlanPriority.priority_rank)
    ).all()
    history = db.scalars(select(InterventionPlan).where(
        InterventionPlan.classroom_id == classroom.id,
        InterventionPlan.student_id == student_id,
    ).order_by(InterventionPlan.version.desc()).limit(8)).all()
    return {"critical": True, "classification_band": "CRITICAL", "plan": {
        "id": str(plan.id), "version": plan.version, "status": plan.status.value,
        "engine": "deterministic rules", "model_name": plan.model_name,
        "generated_at": plan.generated_at.isoformat(),
        "evidence_summary": plan.evidence_summary, "explanation": plan.explanation,
        "priorities": [{
            "rank": item.priority_rank, "subject_code": subject.subject_code,
            "subject": subject.subject_name, "focus_kind": item.focus_kind,
            "unit_ref": item.unit_ref, "topic": topic.topic_title if topic else None,
            "reason": item.reason, "recommended_actions": list(item.recommended_actions or []),
        } for item, subject, topic in priorities],
        "history": [{"id": str(row.id), "version": row.version, "status": row.status.value,
                     "generated_at": row.generated_at.isoformat()} for row in history],
    }}


@router.get("/classrooms/{classroom_id}/students/{student_id}/intervention")
def classroom_student_intervention(
    classroom_id: uuid.UUID, student_id: uuid.UUID,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict:
    classroom = _classroom_student(db, user, classroom_id, student_id)
    return _intervention_out(db, classroom, student_id)


@router.post("/classrooms/{classroom_id}/students/{student_id}/intervention")
def create_student_intervention(
    classroom_id: uuid.UUID, student_id: uuid.UUID,
    user: User = Depends(require_faculty), db: Session = Depends(get_db),
) -> dict:
    classroom = _classroom_student(db, user, classroom_id, student_id, write=True)
    from app.services import planner
    try:
        planner.generate_classroom_plan(db, classroom, student_id, actor_id=user.id)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    return _intervention_out(db, classroom, student_id)


@router.get("/classrooms/{classroom_id}/students/{student_id}/study-week")
def classroom_student_week(
    classroom_id: uuid.UUID, student_id: uuid.UUID,
    week_start: date | None = Query(default=None),
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict:
    classroom = _classroom_student(db, user, classroom_id, student_id)
    classification = _current_classification(db, classroom.id, student_id)
    if classification is None or classification.band is not ClassificationBand.CRITICAL:
        return {"critical": False, "week": None}
    from app.services import study_plan
    return {"critical": True, "week": study_plan.read_week(db, student_id, week_start, classroom.id)}


@router.post("/classrooms/{classroom_id}/students/{student_id}/study-week")
def create_classroom_student_week(
    classroom_id: uuid.UUID, student_id: uuid.UUID, body: StudyWeekIn | None = None,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict:
    classroom = _classroom_student(db, user, classroom_id, student_id, write=True)
    classification = _current_classification(db, classroom.id, student_id)
    if classification is None or classification.band is not ClassificationBand.CRITICAL:
        raise HTTPException(status_code=409, detail="A study week is available only for a currently critical student")
    from app.services import study_plan
    try:
        study_plan.generate_classroom_week(db, classroom, student_id, body.week_start if body else None)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    return {"critical": True, "week": study_plan.read_week(
        db, student_id, body.week_start if body else None, classroom.id
    )}


@router.get("/classrooms/{classroom_id}/students/{student_id}/progress")
def classroom_student_progress(
    classroom_id: uuid.UUID, student_id: uuid.UUID,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict:
    classroom = _classroom_student(db, user, classroom_id, student_id)
    classification = _current_classification(db, classroom.id, student_id)
    if classification is None or classification.band is not ClassificationBand.CRITICAL:
        return {"critical": False, "progress": None}
    from app.services import study_tasks
    return {"critical": True, "progress": study_tasks.classroom_progress(db, student_id, classroom.id)}


def _classroom_task(
    db: Session,
    user: User,
    classroom_id: uuid.UUID,
    student_id: uuid.UUID,
    task_id: uuid.UUID,
    *,
    write: bool = False,
) -> tuple[Classroom, StudyTask]:
    classroom = _classroom_student(db, user, classroom_id, student_id, write=write)
    classification = _current_classification(db, classroom.id, student_id)
    if classification is None or classification.band is not ClassificationBand.CRITICAL:
        raise HTTPException(status_code=404, detail="Task not found")
    task = db.get(StudyTask, task_id)
    if task is None or task.student_id != student_id:
        raise HTTPException(status_code=404, detail="Task not found")
    plan = db.get(InterventionPlan, task.plan_id)
    if plan is None or plan.classroom_id != classroom.id:
        raise HTTPException(status_code=404, detail="Task not found in this classroom")
    return classroom, task


@router.get("/classrooms/{classroom_id}/students/{student_id}/tasks/{task_id}/classwork")
def read_classroom_task_classwork(
    classroom_id: uuid.UUID,
    student_id: uuid.UUID,
    task_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _classroom, task = _classroom_task(db, user, classroom_id, student_id, task_id)
    from app.services.classwork import get_task_classwork

    return get_task_classwork(task, is_faculty=user.role in {Role.FACULTY, Role.ADMIN})


@router.post("/classrooms/{classroom_id}/students/{student_id}/tasks/{task_id}/classwork/generate")
def generate_classroom_task_classwork(
    classroom_id: uuid.UUID,
    student_id: uuid.UUID,
    task_id: uuid.UUID,
    body: GenerateClassworkIn | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    classroom, task = _classroom_task(db, user, classroom_id, student_id, task_id)
    from app.services.classwork import ClassworkError, generate_task_classwork

    try:
        return generate_task_classwork(
            db, classroom, task, actor=user, force=bool(body and body.force),
        )
    except ClassworkError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None


@router.post("/classrooms/{classroom_id}/students/{student_id}/tasks/{task_id}/classwork/mastery-check")
def submit_classroom_task_mastery(
    classroom_id: uuid.UUID,
    student_id: uuid.UUID,
    task_id: uuid.UUID,
    body: MasteryCheckIn,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> dict:
    _classroom, task = _classroom_task(db, user, classroom_id, student_id, task_id)
    from app.services.classwork import ClassworkError, submit_mastery_check

    try:
        return submit_mastery_check(
            db, task, user.id, [row.model_dump() for row in body.answers],
        )
    except ClassworkError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None


@router.post("/classrooms/{classroom_id}/students/{student_id}/tasks/{task_id}/check-in")
def classroom_task_check_in(
    classroom_id: uuid.UUID, student_id: uuid.UUID, task_id: uuid.UUID,
    body: ClassroomCheckInIn, user: User = Depends(require_student), db: Session = Depends(get_db),
) -> dict:
    classroom, task = _classroom_task(db, user, classroom_id, student_id, task_id)
    from app.services import study_tasks
    try:
        _task, row = study_tasks.check_in(
            db, user.id, task.id, body.status, difficulty=body.difficulty,
            note=body.note, minutes_spent=body.minutes_spent,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    return {"task": row, "progress": study_tasks.classroom_progress(db, user.id, classroom.id)}


@router.post("/classrooms/{classroom_id}/students/{student_id}/recover-tasks")
def recover_classroom_tasks(
    classroom_id: uuid.UUID, student_id: uuid.UUID, week_start: date | None = None,
    user: User = Depends(require_student), db: Session = Depends(get_db),
) -> dict:
    classroom = _classroom_student(db, user, classroom_id, student_id)
    classification = _current_classification(db, classroom.id, student_id)
    if classification is None or classification.band is not ClassificationBand.CRITICAL:
        raise HTTPException(status_code=404, detail="Tasks not found")
    from app.services import study_tasks
    try:
        return study_tasks.recover_missed(db, student_id, week_start, classroom_id=classroom.id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None


@router.post("/classrooms/{classroom_id}/topic-tests", status_code=201)
def create_classroom_topic_test(
    classroom_id: uuid.UUID, body: TopicTestIn,
    user: User = Depends(require_faculty), db: Session = Depends(get_db),
) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    from app.services.periodic_tests import TestError, create_classroom_topic_test as schedule_test
    try:
        return schedule_test(
            db, classroom, faculty_id=user.id, title=body.title,
            scheduled_on=body.scheduled_on, max_marks=body.max_marks, kind=body.kind,
            topic_id=body.topic_id, unit_ref=body.unit_ref,
        )
    except TestError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None


@router.get("/classrooms/{classroom_id}/tests/{test_id}")
def classroom_test_detail(
    classroom_id: uuid.UUID, test_id: uuid.UUID,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict:
    classroom = _scope(db, user, classroom_id)
    test = db.get(PeriodicTest, test_id)
    if test is None or test.classroom_id != classroom.id:
        raise HTTPException(status_code=404, detail="Test not found")
    if user.role is Role.STUDENT and db.scalar(select(PeriodicTestResult.id).where(
        PeriodicTestResult.test_id == test.id,
        PeriodicTestResult.student_id == user.id,
    )) is None:
        raise HTTPException(status_code=404, detail="Test not found")
    from app.services.periodic_tests import TestError, test_detail
    try:
        return test_detail(
            db, test.id, faculty_id=user.id if user.role is Role.FACULTY else None,
            student_id=user.id if user.role is Role.STUDENT else None,
        )
    except TestError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None


@router.post("/classrooms/{classroom_id}/tests/{test_id}/results")
def record_classroom_test_results(
    classroom_id: uuid.UUID, test_id: uuid.UUID, body: TestResultsIn,
    user: User = Depends(require_faculty), db: Session = Depends(get_db),
) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    test = db.get(PeriodicTest, test_id)
    if test is None or test.classroom_id != classroom.id:
        raise HTTPException(status_code=404, detail="Test not found")
    from app.services.periodic_tests import TestError, record_results
    try:
        return record_results(db, test.id, [row.model_dump() for row in body.results], faculty_id=user.id)
    except TestError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None


@router.patch("/classrooms/{classroom_id}/tests/{test_id}/marks")
def update_classroom_quiz_marks(
    classroom_id: uuid.UUID, test_id: uuid.UUID, body: QuizMarksIn,
    user: User = Depends(require_faculty), db: Session = Depends(get_db),
) -> dict:
    """Online quiz marks are automatic; faculty cannot edit them here."""
    classroom = _scope(db, user, classroom_id, write=True)
    test = db.get(PeriodicTest, test_id)
    if test is None or test.classroom_id != classroom.id:
        raise HTTPException(status_code=404, detail="Quiz not found")
    if test.questions:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Quiz marks are recorded automatically from student attempts and "
                "cannot be edited by faculty."
            ),
        )
    from app.services.quizzes import QuizError, update_quiz_marks
    try:
        return update_quiz_marks(
            db, test, [row.model_dump() for row in body.results],
            faculty_id=user.id, max_marks=body.max_marks,
        )
    except QuizError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None


@router.get("/classrooms/{classroom_id}/follow-up-reports")
def classroom_follow_up_reports(
    classroom_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict:
    classroom = _scope(db, user, classroom_id)
    from app.services.classroom_reports import list_classroom_reports
    reports = list_classroom_reports(db, classroom, shared_only=user.role is Role.STUDENT)
    if user.role is Role.STUDENT:
        reports = [{key: report[key] for key in ("id", "period", "generated_at", "summary", "shared_at")}
                   for report in reports]
    return {"reports": reports}


@router.post("/classrooms/{classroom_id}/follow-up-reports")
def generate_classroom_follow_up_report(
    classroom_id: uuid.UUID, body: FollowUpReportIn | None = None,
    user: User = Depends(require_faculty), db: Session = Depends(get_db),
) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    from app.services.classroom_reports import generate_classroom_report
    try:
        return generate_classroom_report(db, classroom, period=body.period if body else None)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None


@router.post("/classrooms/{classroom_id}/follow-up-reports/{report_id}/share")
def share_classroom_follow_up_report(
    classroom_id: uuid.UUID, report_id: uuid.UUID,
    user: User = Depends(require_faculty), db: Session = Depends(get_db),
) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    from app.services.classroom_reports import share_classroom_report
    try:
        return share_classroom_report(db, classroom, report_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None


@router.get("/classrooms/{classroom_id}/follow-up-reports/{report_id}/pdf")
def classroom_follow_up_report_pdf(
    classroom_id: uuid.UUID,
    report_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    classroom = _scope(db, user, classroom_id)
    from app.services import pdf_export
    from app.services.classroom_reports import list_classroom_reports

    reports = list_classroom_reports(db, classroom, shared_only=user.role is Role.STUDENT)
    match = next((row for row in reports if row["id"] == str(report_id)), None)
    if match is None:
        raise HTTPException(status_code=404, detail="Follow-up report not found")
    summary = _classroom_out(db, classroom, reveal_code=False)
    pdf_bytes = pdf_export.render_classroom_follow_up_pdf(summary, match)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="axiom-followup-{report_id}.pdf"'},
    )


@router.post("/classrooms/{classroom_id}/marks/import")
async def import_class_marks(classroom_id: uuid.UUID, file: UploadFile = File(...),
                             mapping: str = Form("{}"), user: User = Depends(require_faculty),
                             db: Session = Depends(get_db)) -> dict:
    classroom = _scope(db, user, classroom_id, write=True)
    data = await file.read(5 * 1024 * 1024 + 1)
    if not data or len(data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Marks file must be smaller than 5 MB")
    try:
        parsed = json.loads(mapping or "{}")
        if not isinstance(parsed, dict):
            raise ValueError("Column mapping must be an object")

        def _do_import_marks() -> dict:
            ids = set(db.scalars(select(ClassroomEnrollment.student_id).where(
                ClassroomEnrollment.classroom_id == classroom.id,
            )).all())
            term = db.get(AcademicTerm, classroom.term_id)
            result = import_service.run_import(
                db, uploaded_by=user.id, filename=file.filename or "classroom-marks.csv",
                data=data, mapping=parsed, term=term.name if term else "", kind="MARKS",
                dry_run=False, permitted_student_ids=ids, subject_id=classroom.subject_id,
            )
            if result.get("valid_rows", 0):
                subject = db.get(Subject, classroom.subject_id)
                db.add(ClassroomPost(
                    classroom_id=classroom.id, author_id=user.id, kind=ClassroomPostKind.MARKS,
                    title=f"Marks updated · {subject.subject_code if subject else 'classroom subject'}",
                    body=f"{result['valid_rows']} mark rows were imported for {term.name if term else 'this term'}.",
                ))
                db.commit()
            return result

        return await run_in_threadpool(_do_import_marks)
    except (ImportError_, json.JSONDecodeError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from None


@router.post("/classrooms/{classroom_id}/marks/import/inspect")
async def inspect_class_marks(classroom_id: uuid.UUID, file: UploadFile = File(...),
                              user: User = Depends(require_faculty), db: Session = Depends(get_db)) -> dict:
    _scope(db, user, classroom_id, write=True)
    data = await file.read(5 * 1024 * 1024 + 1)
    if not data or len(data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Marks file must be smaller than 5 MB")
    try:
        return await run_in_threadpool(
            import_service.inspect_file,
            file.filename or "classroom-marks.csv",
            data,
        )
    except ImportError_ as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
