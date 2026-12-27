"""Module 10 - data quality.

An intervention is only as good as the marks under it. This service looks for
the gaps that make an analysis wrong: marks outside the component's range, an
attendance count that cannot be true, a student with nothing imported, a subject
missing one of its components, attendance that has not been refreshed in weeks.

Findings are stored so they can be worked through and resolved, and a scan does
not raise the same finding twice while the first one is still open.
"""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from app.services.faculty_scope import student_ids
from sqlalchemy.orm import Session

from app.models import (
    AcademicRecord, AttendanceRecord, DataQualityIssue, IssueType, StudentProfile, Subject, User,
)
from app.services.assessment import scheme_for

STALE_DAYS = 45


class QualityError(Exception):
    """A data-quality request that cannot be carried out."""


def _issue_student():
    legacy_record_owner = select(AcademicRecord.student_id).where(
        AcademicRecord.id == DataQualityIssue.record_id,
    ).scalar_subquery()
    return func.coalesce(DataQualityIssue.student_id, legacy_record_owner)


def _scoped(faculty_id):
    return _issue_student().in_(student_ids(faculty_id))


def scan(db: Session, term: str, *, faculty_id: uuid.UUID) -> dict:
    """Walk the term's marks and attendance and record what does not add up."""
    permitted = list(db.scalars(student_ids(faculty_id).order_by(StudentProfile.user_id).with_for_update(read=True)))
    open_rows = db.execute(select(DataQualityIssue, _issue_student()).where(
        DataQualityIssue.resolved_at.is_(None), _scoped(faculty_id),
    )).all()
    existing = {(owner, row.record_id, row.issue_type, row.issue_detail) for row, owner in open_rows}
    created: list[DataQualityIssue] = []
    now = datetime.now(timezone.utc)
    stale_before = now - timedelta(days=STALE_DAYS)

    def add(owner: uuid.UUID, record_id: uuid.UUID | None, issue_type: IssueType, detail: str) -> None:
        key = (owner, record_id, issue_type, detail)
        if key in existing:
            return
        row = DataQualityIssue(
            student_id=owner, record_id=record_id, issue_type=issue_type, issue_detail=detail, detected_at=now
        )
        db.add(row)
        existing.add(key)
        created.append(row)

    subjects = {subject.id: subject for subject in db.scalars(select(Subject))}
    records = db.scalars(select(AcademicRecord).where(AcademicRecord.term == term, AcademicRecord.student_id.in_(permitted))).all()
    for record in records:
        subject = subjects.get(record.subject_id)
        label = subject.subject_code if subject else "unknown subject"
        if record.marks is None:
            add(record.student_id, record.id, IssueType.MISSING, f"{label}: {record.assessment_type.value} has no mark recorded")
            continue
        if record.max_marks is not None and record.max_marks > 0:
            if record.marks < 0:
                add(record.student_id, record.id, IssueType.OUT_OF_RANGE, f"{label}: a mark of {record.marks} is negative")
            elif Decimal(record.marks) > Decimal(record.max_marks):
                add(
                    record.student_id, record.id,
                    IssueType.OUT_OF_RANGE,
                    f"{label}: {record.marks} is more than the {record.max_marks} this component is out of",
                )
        if record.captured_at is not None and record.captured_at < stale_before:
            add(
                record.student_id, record.id,
                IssueType.STALE,
                f"{label}: {record.assessment_type.value} was last captured on "
                f"{record.captured_at.date().isoformat()}, more than {STALE_DAYS} days ago",
            )

    attendance = db.scalars(select(AttendanceRecord).where(AttendanceRecord.term == term, AttendanceRecord.student_id.in_(permitted))).all()
    for row in attendance:
        subject = subjects.get(row.subject_id)
        label = subject.subject_code if subject else "unknown subject"
        if row.conducted_classes is None or row.conducted_classes <= 0:
            add(row.student_id, None, IssueType.MISSING, f"{label}: no classes conducted recorded, so attendance cannot be read")
            continue
        if row.attended_classes is None or row.attended_classes < 0:
            add(row.student_id, None, IssueType.OUT_OF_RANGE, f"{label}: attended classes is negative or missing")
        elif row.attended_classes > row.conducted_classes:
            add(
                row.student_id, None,
                IssueType.OUT_OF_RANGE,
                f"{label}: attended {row.attended_classes} of {row.conducted_classes} classes, which cannot be right",
            )
        if row.captured_at is not None and row.captured_at < stale_before:
            add(
                row.student_id, None,
                IssueType.STALE,
                f"{label}: attendance was last captured on {row.captured_at.date().isoformat()}, "
                f"more than {STALE_DAYS} days ago",
            )

    # Per student: a subject with no marks at all, and components still empty.
    students = db.execute(
        select(StudentProfile, User).join(User, User.id == StudentProfile.user_id)
        .where(StudentProfile.user_id.in_(permitted))
    ).all()
    by_student: dict[uuid.UUID, list[AcademicRecord]] = {}
    for record in records:
        by_student.setdefault(record.student_id, []).append(record)

    for profile, user in students:
        theirs = by_student.get(profile.user_id, [])
        if not theirs:
            add(
                profile.user_id, None,
                IssueType.MISSING,
                f"{profile.roll_number} {user.full_name}: no marks imported for {term}",
            )
            continue
        semester_subjects = [s for s in subjects.values() if s.semester == profile.semester and s.programme_id == profile.programme_id]
        recorded = {(record.subject_id, record.assessment_type) for record in theirs}
        for subject in semester_subjects:
            scheme = scheme_for(db, subject.course_type, subject.regulation)
            if scheme is None:
                continue
            missing = [
                component.name
                for component in scheme.components
                if component.weight
                and component.weight > 0
                and (subject.id, component.assessment_type) not in recorded
            ]
            if missing:
                add(
                    profile.user_id, None,
                    IssueType.MISSING,
                    f"{profile.roll_number}: {subject.subject_code} is missing "
                    f"{', '.join(missing[:4])}{' and more' if len(missing) > 4 else ''}",
                )
    db.commit()

    return {
        "term": term,
        "created": len(created),
        "open": open_issue_count(db, faculty_id),
        "summary": stats(db, faculty_id),
        "issues": [issue_out(row, subjects, None) for row in created],
    }


def issue_out(row: DataQualityIssue, subjects: dict, students: dict | None = None) -> dict:
    return {
        "id": str(row.id),
        "record_id": str(row.record_id) if row.record_id else None,
        "issue_type": row.issue_type.value,
        "detail": row.issue_detail,
        "detected_at": row.detected_at.isoformat() if row.detected_at else None,
        "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
    }


def open_issue_count(db: Session, faculty_id: uuid.UUID) -> int:
    return len(
        db.scalars(select(DataQualityIssue.id).where(DataQualityIssue.resolved_at.is_(None), _scoped(faculty_id))).all()
    )


def stats(db: Session, faculty_id: uuid.UUID) -> dict:
    rows = db.scalars(select(DataQualityIssue).where(_scoped(faculty_id))).all()
    by_type: dict[str, int] = {}
    open_count = 0
    for row in rows:
        by_type[row.issue_type.value] = by_type.get(row.issue_type.value, 0) + 1
        if row.resolved_at is None:
            open_count += 1
    return {
        "total": len(rows),
        "open": open_count,
        "resolved": len(rows) - open_count,
        "by_type": by_type,
    }


def list_issues(db: Session, *, faculty_id: uuid.UUID, resolved: bool | None = None, limit: int = 200) -> dict:
    query = select(DataQualityIssue).where(_scoped(faculty_id))
    if resolved is True:
        query = query.where(DataQualityIssue.resolved_at.isnot(None))
    elif resolved is False:
        query = query.where(DataQualityIssue.resolved_at.is_(None))
    rows = db.scalars(
        query.order_by(DataQualityIssue.resolved_at.nulls_first(), DataQualityIssue.detected_at.desc())
        .limit(limit)
    ).all()
    return {
        "count": len(rows),
        "summary": stats(db, faculty_id),
        "issues": [issue_out(row, {}) for row in rows],
    }


def resolve(db: Session, issue_id: uuid.UUID, *, actor_id: uuid.UUID) -> dict:
    row = db.scalar(select(DataQualityIssue).where(DataQualityIssue.id == issue_id, _scoped(actor_id)))
    if row is None:
        raise QualityError("That issue no longer exists.")
    if row.resolved_at is None:
        row.resolved_at = datetime.now(timezone.utc)
        row.resolved_by = actor_id
        db.commit()
    return issue_out(row, {})


def resolve_all(db: Session, *, actor_id: uuid.UUID) -> int:
    rows = db.scalars(
        select(DataQualityIssue).where(DataQualityIssue.resolved_at.is_(None), _scoped(actor_id))
    ).all()
    now = datetime.now(timezone.utc)
    for row in rows:
        row.resolved_at = now
        row.resolved_by = actor_id
    db.commit()
    return len(rows)
