"""Faculty notes, unit-wise or for a whole subject.

A faculty member writes a note against one unit of a subject, or against the
whole subject when it is a summary. Students see it once it is published; a
draft stays with the department until the author publishes it.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import StudentProfile, Subject, SubjectNote, SyllabusTopic, User


class NoteError(Exception):
    """A note request that cannot be carried out, with a message for the screen."""


def _subject_or_error(db: Session, subject_id: uuid.UUID) -> Subject:
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise NoteError("That subject is not in the R23 course structure.")
    return subject


def _topic_or_error(
    db: Session, subject: Subject, topic_id: uuid.UUID | None, unit_no: int | None
) -> SyllabusTopic | None:
    """Resolve the unit a note belongs to, from an id or a unit number."""
    if topic_id is None and unit_no is None:
        return None
    if topic_id is not None:
        topic = db.get(SyllabusTopic, topic_id)
        if topic is None or topic.subject_id != subject.id:
            raise NoteError("That unit does not belong to this subject.")
        return topic
    topic = db.scalar(
        select(SyllabusTopic)
        .where(
            SyllabusTopic.subject_id == subject.id,
            SyllabusTopic.unit_no == unit_no,
            SyllabusTopic.kind == "UNIT",
        )
        .order_by(SyllabusTopic.position)
        .limit(1)
    )
    if topic is None:
        raise NoteError(f"{subject.subject_code} has no unit {unit_no}.")
    return topic


def note_dict(note: SubjectNote, subject: Subject | None = None, author: User | None = None) -> dict:
    return {
        "id": str(note.id),
        "subject_id": str(note.subject_id),
        "subject_code": subject.subject_code if subject else "",
        "subject_name": subject.subject_name if subject else "",
        "semester": subject.semester if subject else None,
        "topic_id": str(note.topic_id) if note.topic_id else None,
        "unit_no": note.unit_no,
        "scope": note.scope_label,
        "title": note.title,
        "body": note.body,
        "published": note.published,
        "author_id": str(note.created_by),
        "author_name": author.full_name if author else "",
        "created_at": note.created_at.isoformat() if note.created_at else None,
        "updated_at": note.updated_at.isoformat() if note.updated_at else None,
        "published_at": note.published_at.isoformat() if note.published_at else None,
    }


def _attach(db: Session, notes: list[SubjectNote]) -> list[dict]:
    if not notes:
        return []
    subject_ids = {note.subject_id for note in notes}
    author_ids = {note.created_by for note in notes}
    subjects = {
        subject.id: subject for subject in db.scalars(select(Subject).where(Subject.id.in_(subject_ids)))
    }
    authors = {
        user.id: user for user in db.scalars(select(User).where(User.id.in_(author_ids)))
    }
    return [
        note_dict(note, subjects.get(note.subject_id), authors.get(note.created_by)) for note in notes
    ]


def create_note(
    db: Session,
    *,
    faculty_id: uuid.UUID,
    subject_id: uuid.UUID,
    title: str,
    body: str,
    unit_no: int | None = None,
    topic_id: uuid.UUID | None = None,
    published: bool = False,
) -> dict:
    subject = _subject_or_error(db, subject_id)
    if not (title or "").strip():
        raise NoteError("Give the note a title so students can find it.")
    if not (body or "").strip():
        raise NoteError("The note is empty.")
    topic = _topic_or_error(db, subject, topic_id, unit_no)
    note = SubjectNote(
        subject_id=subject.id,
        topic_id=topic.id if topic else None,
        unit_no=topic.unit_no if topic else unit_no,
        title=title.strip()[:200],
        body=body.strip(),
        published=bool(published),
        created_by=faculty_id,
        published_at=datetime.now(timezone.utc) if published else None,
    )
    db.add(note)
    db.commit()
    return note_dict(note, subject, db.get(User, faculty_id))


def update_note(
    db: Session,
    note_id: uuid.UUID,
    *,
    actor_id: uuid.UUID,
    title: str | None = None,
    body: str | None = None,
    unit_no: int | None = None,
    topic_id: uuid.UUID | None = None,
    published: bool | None = None,
    move_scope: bool = False,
) -> dict:
    note = db.get(SubjectNote, note_id)
    if note is None:
        raise NoteError("That note no longer exists.")
    if note.created_by != actor_id:
        raise NoteError("Only the faculty member who wrote this note can change it.")
    subject = _subject_or_error(db, note.subject_id)

    if title is not None:
        if not title.strip():
            raise NoteError("The title cannot be empty.")
        note.title = title.strip()[:200]
    if body is not None:
        if not body.strip():
            raise NoteError("The note body cannot be empty.")
        note.body = body.strip()
    if move_scope or topic_id is not None or unit_no is not None:
        topic = _topic_or_error(db, subject, topic_id, unit_no)
        note.topic_id = topic.id if topic else None
        note.unit_no = topic.unit_no if topic else unit_no
    if published is not None:
        note.published = bool(published)
        note.published_at = datetime.now(timezone.utc) if published else None
    db.commit()
    return note_dict(note, subject, db.get(User, note.created_by))


def delete_note(db: Session, note_id: uuid.UUID, *, actor_id: uuid.UUID) -> None:
    note = db.get(SubjectNote, note_id)
    if note is None:
        raise NoteError("That note no longer exists.")
    if note.created_by != actor_id:
        raise NoteError("Only the faculty member who wrote this note can delete it.")
    db.delete(note)
    db.commit()


def list_notes(
    db: Session,
    *,
    subject_id: uuid.UUID | None = None,
    published_only: bool = False,
    author_id: uuid.UUID | None = None,
    limit: int = 200,
) -> dict:
    query = select(SubjectNote)
    if subject_id is not None:
        query = query.where(SubjectNote.subject_id == subject_id)
    if published_only:
        query = query.where(SubjectNote.published.is_(True))
    if author_id is not None:
        query = query.where(SubjectNote.created_by == author_id)
    notes = list(
        db.scalars(
            query.order_by(SubjectNote.subject_id, SubjectNote.unit_no.nulls_last(), SubjectNote.created_at)
            .limit(limit)
        ).all()
    )
    rows = _attach(db, notes)
    return {
        "count": len(rows),
        "notes": rows,
        "published": sum(1 for row in rows if row["published"]),
        "drafts": sum(1 for row in rows if not row["published"]),
    }


def student_feed(db: Session, student_id: uuid.UUID) -> dict:
    """Published notes for the subjects the student is actually taking."""
    profile = db.get(StudentProfile, student_id)
    if profile is None:
        raise NoteError("Student profile not found")
    subjects = list(
        db.scalars(
            select(Subject).where(Subject.programme_id == profile.programme_id, Subject.semester == profile.semester).order_by(Subject.subject_code)
        ).all()
    )
    if not subjects:
        return {"count": 0, "subjects": []}
    by_id = {subject.id: subject for subject in subjects}
    notes = list(
        db.scalars(
            select(SubjectNote)
            .where(SubjectNote.subject_id.in_(list(by_id)), SubjectNote.published.is_(True))
            .order_by(SubjectNote.subject_id, SubjectNote.unit_no.nulls_last(), SubjectNote.created_at)
        ).all()
    )
    rows = _attach(db, notes)
    grouped: list[dict] = []
    for subject in subjects:
        subject_notes = [row for row in rows if row["subject_id"] == str(subject.id)]
        if not subject_notes:
            continue
        grouped.append(
            {
                "subject_id": str(subject.id),
                "subject_code": subject.subject_code,
                "subject_name": subject.subject_name,
                "units_covered": sorted({row["unit_no"] for row in subject_notes if row["unit_no"]}),
                "notes": subject_notes,
            }
        )
    return {"count": len(rows), "subjects": grouped}


def units_for_subject(db: Session, subject_id: uuid.UUID) -> list[dict]:
    """The units a faculty member can attach a note to."""
    subject = _subject_or_error(db, subject_id)
    topics = db.scalars(
        select(SyllabusTopic)
        .where(SyllabusTopic.subject_id == subject.id, SyllabusTopic.kind == "UNIT")
        .order_by(SyllabusTopic.unit_no, SyllabusTopic.position)
    ).all()
    units: list[dict] = []
    seen: set[int] = set()
    for topic in topics:
        if topic.unit_no in seen:
            continue
        seen.add(topic.unit_no)
        units.append(
            {
                "unit_no": topic.unit_no,
                "topic_id": str(topic.id),
                "title": topic.topic_title,
            }
        )
    return units
