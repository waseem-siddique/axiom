"""Faculty notes and periodic tests, for both roles."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_faculty, require_student
from app.db.session import get_db
from app.models import Subject, User
from app.schemas.reports import NoteIn, NoteUpdate, PublishIn, TestIn, TestResultsIn
from app.services import notes as notes_service
from app.services import periodic_tests
from app.services import rag
from app.services.notes import NoteError
from app.services.periodic_tests import TestError

router = APIRouter(tags=["teaching"])


def _bad(error: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


# --------------------------------------------------------------------------- #
# Notes
# --------------------------------------------------------------------------- #
@router.get("/catalog/subjects/{subject_id}/units")
def subject_units(
    subject_id: uuid.UUID,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return {"units": notes_service.units_for_subject(db, subject_id)}
    except NoteError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from None


@router.get("/faculty/notes")
def list_notes(
    subject_id: uuid.UUID | None = None,
    mine: bool = False,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    return notes_service.list_notes(
        db, subject_id=subject_id, author_id=user.id if mine else None
    )


@router.post("/faculty/notes")
def create_note(
    body: NoteIn,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    try:
        result = notes_service.create_note(
            db,
            faculty_id=user.id,
            subject_id=body.subject_id,
            title=body.title,
            body=body.body,
            unit_no=body.unit_no,
            topic_id=body.topic_id,
            published=body.published,
        )
        note_id = (result.get("note") or result).get("id")
        if note_id:
            rag.ingest_note(db, uuid.UUID(str(note_id)))
            db.commit()
        return result
    except NoteError as error:
        raise _bad(error) from None


@router.put("/faculty/notes/{note_id}")
def update_note(
    note_id: uuid.UUID,
    body: NoteUpdate,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    try:
        result = notes_service.update_note(
            db,
            note_id,
            actor_id=user.id,
            title=body.title,
            body=body.body,
            unit_no=body.unit_no,
            topic_id=body.topic_id,
            published=body.published,
            move_scope=body.move_scope,
        )
        rag.ingest_note(db, note_id)
        db.commit()
        return result
    except NoteError as error:
        raise _bad(error) from None


@router.post("/faculty/notes/{note_id}/publish")
def publish_note(
    note_id: uuid.UUID,
    body: PublishIn,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    try:
        result = notes_service.update_note(
            db, note_id, actor_id=user.id, published=body.published
        )
        rag.ingest_note(db, note_id)
        db.commit()
        return result
    except NoteError as error:
        raise _bad(error) from None


@router.delete("/faculty/notes/{note_id}")
def delete_note(
    note_id: uuid.UUID,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    try:
        notes_service.delete_note(db, note_id, actor_id=user.id)
        rag.delete_document_by_ref(db, f"note:{note_id}")
        db.commit()
    except NoteError as error:
        raise _bad(error) from None
    return {"deleted": True}


@router.get("/student/notes")
def my_notes(
    user: User = Depends(require_student), db: Session = Depends(get_db)
) -> dict:
    try:
        return notes_service.student_feed(db, user.id)
    except NoteError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from None


# --------------------------------------------------------------------------- #
# Periodic tests
# --------------------------------------------------------------------------- #
@router.get("/faculty/tests")
def list_tests(
    subject_id: uuid.UUID | None = None,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    return periodic_tests.list_tests(db, subject_id=subject_id, faculty_id=user.id)


@router.get("/faculty/tests/subject/{subject_id}/snapshot")
def subject_snapshot(
    subject_id: uuid.UUID,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    """Who is losing this subject, so a test can be aimed at them."""
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found")
    try:
        term = periodic_tests.term_for_subject(db, subject)
        rows = periodic_tests.subject_snapshot(db, subject_id, term.name, faculty_id=user.id)
    except TestError as error:
        raise _bad(error) from None
    return {
        "subject_id": str(subject_id),
        "subject_code": subject.subject_code if subject else "",
        "subject_name": subject.subject_name if subject else "",
        "term": term.name,
        "lacking_count": sum(1 for row in rows if row["lacking"]),
        "students": rows,
    }


@router.post("/faculty/tests")
def create_test(
    body: TestIn,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return periodic_tests.create_test(
            db,
            faculty_id=user.id,
            subject_id=body.subject_id,
            title=body.title,
            scheduled_on=body.scheduled_on,
            max_marks=body.max_marks,
            unit_from=body.unit_from,
            unit_to=body.unit_to,
            syllabus_scope=body.syllabus_scope,
            audience=body.audience,
            student_ids=body.student_ids,
        )
    except TestError as error:
        raise _bad(error) from None


@router.get("/faculty/tests/{test_id}")
def test_detail(
    test_id: uuid.UUID,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return periodic_tests.test_detail(db, test_id, faculty_id=user.id)
    except TestError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from None


@router.post("/faculty/tests/{test_id}/results")
def record_results(
    test_id: uuid.UUID,
    body: TestResultsIn,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return periodic_tests.record_results(
            db, test_id, [row.model_dump() for row in body.results], faculty_id=user.id
        )
    except TestError as error:
        raise _bad(error) from None


@router.delete("/faculty/tests/{test_id}")
def delete_test(
    test_id: uuid.UUID,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    try:
        periodic_tests.delete_test(db, test_id, faculty_id=user.id)
    except TestError as error:
        raise _bad(error) from None
    return {"deleted": True}


@router.get("/student/tests")
def my_tests(
    user: User = Depends(require_student), db: Session = Depends(get_db)
) -> dict:
    return periodic_tests.list_tests(db, student_id=user.id)
