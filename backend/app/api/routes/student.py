"""Student portal endpoints. Every query is scoped to the signed-in student."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_student
from app.db.session import get_db
from app.models import (
    Notification, Programme, StudentProfile, StudyTask, Subject, TaskStatus, User,
)
from app.schemas.dashboard import StudentDashboardOut, StudentHeaderOut, TaskOut
from app.services import academics

router = APIRouter(prefix="/student", tags=["student"])


def _header(db: Session, student: StudentProfile, user: User) -> StudentHeaderOut:
    programme = db.get(Programme, student.programme_id)
    mentor = db.get(User, student.mentor_id) if student.mentor_id else None
    return StudentHeaderOut(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        roll_number=student.roll_number,
        semester=student.semester,
        programme=programme.name if programme else "",
        mentor_name=mentor.full_name if mentor else None,
    )


def _task_out(task: StudyTask, subject: Subject | None) -> TaskOut:
    return TaskOut(
        id=task.id,
        subject=subject.subject_name if subject else "",
        activity=task.activity,
        estimated_minutes=task.estimated_minutes,
        status=task.status.value,
        difficulty=task.difficulty.value if task.difficulty else None,
        task_date=task.task_date.isoformat(),
    )


@router.get("/dashboard", response_model=StudentDashboardOut)
def dashboard(
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> StudentDashboardOut:
    student = db.get(StudentProfile, user.id)
    if student is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not set up for this account"
        )

    term = academics.current_term(db, student.semester)
    term_name = term.name if term else None

    today = date.today()
    today_rows = db.execute(
        select(StudyTask, Subject)
        .outerjoin(Subject, Subject.id == StudyTask.subject_id)
        .where(StudyTask.student_id == user.id, StudyTask.task_date == today)
        .order_by(StudyTask.created_at)
    ).all()
    if not today_rows:
        # Nothing planned for today: show the next tasks that are still open.
        today_rows = db.execute(
            select(StudyTask, Subject)
            .outerjoin(Subject, Subject.id == StudyTask.subject_id)
            .where(StudyTask.student_id == user.id, StudyTask.status == TaskStatus.PENDING)
            .order_by(StudyTask.task_date)
            .limit(5)
        ).all()

    unread = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.recipient_id == user.id, Notification.read_at.is_(None))
    )

    return StudentDashboardOut(
        term=term_name,
        student=_header(db, student, user),
        attention=academics.attention_for(db, user.id, term_name),
        target_percentage=academics.target_for(db, user.id, term_name),
        courses=academics.course_rows(db, user.id, term_name, student.semester),
        today_tasks=[_task_out(task, subject) for task, subject in today_rows],
        task_summary=academics.task_counts(db, user.id),
        unread_notifications=unread or 0,
    )
