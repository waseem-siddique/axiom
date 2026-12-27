"""Role- and classroom-scoped global search across subjects, students, classrooms, and notes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import (
    AcademicTerm,
    Classroom,
    ClassroomEnrollment,
    ClassroomPost,
    ClassroomPostKind,
    Role,
    StudentProfile,
    Subject,
    SubjectNote,
    User,
)
from app.services.faculty_scope import student_ids

router = APIRouter(tags=["search"])


@router.get("/search")
def global_search(
    q: str = Query(min_length=1, max_length=120),
    limit: int = Query(default=8, ge=1, le=25),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    needle = q.strip()
    like = f"%{needle.lower()}%"

    # 1. R23 Subjects
    subjects = list(
        db.scalars(
            select(Subject)
            .where(
                or_(
                    func.lower(Subject.subject_code).like(like),
                    func.lower(Subject.subject_name).like(like),
                )
            )
            .order_by(Subject.semester, Subject.subject_code)
            .limit(limit)
        ).all()
    )

    # 2. Scoped Classrooms
    room_stmt = (
        select(Classroom, Subject, AcademicTerm)
        .join(Subject, Subject.id == Classroom.subject_id)
        .join(AcademicTerm, AcademicTerm.id == Classroom.term_id)
        .where(
            or_(
                func.lower(Subject.subject_code).like(like),
                func.lower(Subject.subject_name).like(like),
                func.lower(Classroom.section).like(like),
                func.lower(Classroom.join_code).like(like),
            )
        )
    )
    if user.role is Role.STUDENT:
        enrolled_ids = select(ClassroomEnrollment.classroom_id).where(
            ClassroomEnrollment.student_id == user.id
        )
        room_stmt = room_stmt.where(Classroom.id.in_(enrolled_ids))
    elif user.role is Role.FACULTY:
        room_stmt = room_stmt.where(Classroom.owner_id == user.id)

    rooms = db.execute(room_stmt.order_by(Classroom.created_at.desc()).limit(limit)).all()

    # 3. Scoped Students (never returned to STUDENT callers)
    students_out = []
    if user.role in (Role.FACULTY, Role.ADMIN):
        stu_stmt = (
            select(StudentProfile, User)
            .join(User, User.id == StudentProfile.user_id)
            .where(
                or_(
                    func.lower(User.full_name).like(like),
                    func.lower(StudentProfile.roll_number).like(like),
                    func.lower(User.email).like(like),
                )
            )
        )
        if user.role is Role.FACULTY:
            owned_enrolled = (
                select(ClassroomEnrollment.student_id)
                .join(Classroom, Classroom.id == ClassroomEnrollment.classroom_id)
                .where(Classroom.owner_id == user.id)
            )
            stu_stmt = stu_stmt.where(
                or_(
                    StudentProfile.user_id.in_(student_ids(user.id)),
                    StudentProfile.user_id.in_(owned_enrolled),
                )
            )
        stu_rows = db.execute(stu_stmt.order_by(StudentProfile.roll_number).limit(limit)).all()
        students_out = [
            {
                "id": str(sp.user_id),
                "full_name": u.full_name,
                "roll_number": sp.roll_number,
                "semester": sp.semester,
            }
            for sp, u in stu_rows
        ]

    # 4. Scoped Notes (published SubjectNotes + scoped ClassroomPost NOTE/ANNOUNCEMENT)
    notes_stmt = (
        select(SubjectNote, Subject)
        .join(Subject, Subject.id == SubjectNote.subject_id)
        .where(
            or_(
                func.lower(SubjectNote.title).like(like),
                func.lower(SubjectNote.body).like(like),
                func.lower(Subject.subject_code).like(like),
            )
        )
    )
    if user.role is Role.STUDENT:
        notes_stmt = notes_stmt.where(SubjectNote.published.is_(True))
    elif user.role is Role.FACULTY:
        notes_stmt = notes_stmt.where(
            or_(SubjectNote.published.is_(True), SubjectNote.created_by == user.id)
        )
    subject_notes = db.execute(notes_stmt.order_by(SubjectNote.updated_at.desc()).limit(limit)).all()

    notes_out = [
        {
            "id": str(note.id),
            "kind": "SUBJECT_NOTE",
            "title": note.title,
            "subject_id": str(note.subject_id),
            "subject_code": subj.subject_code,
            "unit_no": note.unit_no,
            "snippet": (note.body or "")[:160],
        }
        for note, subj in subject_notes
    ]

    if len(notes_out) < limit:
        post_stmt = (
            select(ClassroomPost, Classroom, Subject)
            .join(Classroom, Classroom.id == ClassroomPost.classroom_id)
            .join(Subject, Subject.id == Classroom.subject_id)
            .where(
                ClassroomPost.kind.in_([ClassroomPostKind.NOTE, ClassroomPostKind.ANNOUNCEMENT]),
                or_(
                    func.lower(ClassroomPost.title).like(like),
                    func.lower(ClassroomPost.body).like(like),
                ),
            )
        )
        if user.role is Role.STUDENT:
            enrolled_ids = select(ClassroomEnrollment.classroom_id).where(
                ClassroomEnrollment.student_id == user.id
            )
            post_stmt = post_stmt.where(Classroom.id.in_(enrolled_ids))
        elif user.role is Role.FACULTY:
            post_stmt = post_stmt.where(Classroom.owner_id == user.id)

        for post, room, subj in db.execute(
            post_stmt.order_by(ClassroomPost.created_at.desc()).limit(limit - len(notes_out))
        ).all():
            notes_out.append(
                {
                    "id": str(post.id),
                    "kind": f"CLASSROOM_{post.kind.value}",
                    "title": post.title,
                    "classroom_id": str(room.id),
                    "subject_code": subj.subject_code,
                    "unit_no": None,
                    "snippet": (post.body or "")[:160],
                }
            )

    return {
        "query": needle,
        "subjects": [
            {
                "id": str(s.id),
                "code": s.subject_code,
                "name": s.subject_name,
                "semester": s.semester,
            }
            for s in subjects
        ],
        "classrooms": [
            {
                "id": str(c.id),
                "subject_code": s.subject_code,
                "subject_name": s.subject_name,
                "section": c.section,
                "semester": c.semester,
                "term": t.name,
            }
            for c, s, t in rooms
        ],
        "students": students_out,
        "notes": notes_out,
    }
