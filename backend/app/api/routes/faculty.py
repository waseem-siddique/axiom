"""Faculty portal endpoints. Role-guarded; student accounts cannot reach these."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_faculty, require_assigned_student
from app.db.session import get_db
from app.models import (
    Department, FollowUpNote, Programme, StudentAttention, StudentProfile, User,
)
from app.schemas.dashboard import (
    FacultyStudentDetailOut, FacultyStudentListOut, FacultyStudentRow, FollowUpOut,
    StudentHeaderOut,
)
from app.services import academics
from app.services.assessment import course_assessments

router = APIRouter(prefix="/faculty", tags=["faculty"])


@router.get("/students", response_model=FacultyStudentListOut)
def list_students(
    q: str | None = None,
    attention: str | None = None,
    branch: str | None = None,
    faculty: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> FacultyStudentListOut:
    term = academics.current_term(db)
    term_name = term.name if term else None

    query = (select(StudentProfile, User, Department.code)
             .join(User, User.id == StudentProfile.user_id)
             .join(Programme, StudentProfile.programme_id == Programme.id)
             .join(Department, Programme.department_id == Department.id)
             .where(StudentProfile.mentor_id == faculty.id)
             .order_by(User.full_name))
    if branch:
        query = query.where(Department.code == branch.upper())
    rows = db.execute(query).all()

    student_ids = [user.id for _, user, _ in rows]
    terms_by_semester = {semester: academics.current_term(db, semester) for semester in {row[0].semester for row in rows}}
    term_names = {value.name for value in terms_by_semester.values() if value}
    if len(term_names) == 1:
        term_name = next(iter(term_names))
    attention_map = {}
    if term_names and student_ids:
        attention_map = {
            (row.student_id, row.term): row
            for row in db.scalars(
                select(StudentAttention).where(
                    StudentAttention.term.in_(term_names),
                    StudentAttention.student_id.in_(student_ids),
                )
            ).all()
        }
    from app.services.classification import current_classification_summaries

    classification_map = current_classification_summaries(
        db, student_ids=student_ids, term_names=term_names,
    )
    wanted_levels = None
    if attention and attention.strip():
        wanted = attention.strip().upper()
        if wanted in {"OK", "REGULAR"}:
            wanted_levels = {"OK", "REGULAR"}
        else:
            wanted_levels = {wanted}

    open_tasks = academics.open_task_count(db, student_ids)

    students: list[FacultyStudentRow] = []
    for student, user, branch_code in rows:
        if q and q.strip():
            needle = q.strip().lower()
            haystack = f"{user.full_name} {student.roll_number} {user.email}".lower()
            if needle not in haystack:
                continue

        student_term = terms_by_semester[student.semester]
        selected_term = student_term.name if student_term else None
        summary = classification_map.get((user.id, selected_term))
        flag = attention_map.get((user.id, selected_term))
        if summary is not None:
            level = summary["level"]
            score = summary["score"]
        else:
            level = flag.level.value if flag else "OK"
            score = float(flag.score) if flag else None
        if wanted_levels is not None and level not in wanted_levels:
            continue

        results = course_assessments(db, user.id, selected_term, student.semester) if selected_term else []
        scored = [result for result in results if result.has_data]
        marks = [result.percent for result in scored]
        att = [result.attendance_percent for result in scored if result.attendance_percent is not None]
        failed = sum(1 for result in scored if not result.is_pass)

        students.append(
            FacultyStudentRow(
                id=user.id,
                full_name=user.full_name,
                roll_number=student.roll_number,
                branch=branch_code,
                semester=student.semester,
                attention_level=level,
                attention_score=score,
                marks_percent=round(sum(marks) / len(marks), 2) if marks else None,
                attendance_percent=round(sum(att) / len(att), 2) if att else None,
                open_tasks=open_tasks.get(user.id, 0),
                failed_courses=failed,
            )
        )

    return FacultyStudentListOut(count=len(students), term=term_name, students=students)


@router.get("/students/{student_id}", dependencies=[Depends(require_assigned_student)], response_model=FacultyStudentDetailOut)
def student_detail(
    student_id: uuid.UUID,
    _: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> FacultyStudentDetailOut:
    student = db.get(StudentProfile, student_id)
    user = db.get(User, student_id)
    if student is None or user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    term = academics.current_term(db, student.semester)
    term_name = term.name if term else None
    programme = db.get(Programme, student.programme_id)
    mentor = db.get(User, student.mentor_id) if student.mentor_id else None

    notes = db.execute(
        select(FollowUpNote, User)
        .join(User, User.id == FollowUpNote.faculty_id)
        .where(FollowUpNote.student_id == student_id)
        .order_by(FollowUpNote.created_at.desc())
        .limit(10)
    ).all()

    return FacultyStudentDetailOut(
        student=StudentHeaderOut(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            roll_number=student.roll_number,
            semester=student.semester,
            programme=programme.name if programme else "",
            mentor_name=mentor.full_name if mentor else None,
        ),
        attention=academics.attention_for(db, student_id, term_name),
        target_percentage=academics.target_for(db, student_id, term_name),
        courses=academics.course_rows(db, student_id, term_name, student.semester),
        plan=academics.latest_plan(db, student_id, term_name),
        follow_up_notes=[
            FollowUpOut(
                note=note.note,
                faculty_name=faculty.full_name,
                created_at=note.created_at,
                next_review_on=note.next_review_on.isoformat() if note.next_review_on else None,
            )
            for note, faculty in notes
        ],
        task_summary=academics.task_counts(db, student_id),
    )
