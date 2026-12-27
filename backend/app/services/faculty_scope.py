"""Shared query scopes for faculty-owned student records."""
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import StudentProfile


def student_ids(faculty_id: uuid.UUID):
    """SQL subquery for filtering both reads and writes before touching student data."""
    return select(StudentProfile.user_id).where(StudentProfile.mentor_id == faculty_id)


def find_student(db: Session, faculty_id: uuid.UUID, student_id: uuid.UUID, *, lock: bool = False):
    query = select(StudentProfile).where(
        StudentProfile.mentor_id == faculty_id,
        StudentProfile.user_id == student_id,
    )
    return db.scalar(query.with_for_update(read=True) if lock else query)
