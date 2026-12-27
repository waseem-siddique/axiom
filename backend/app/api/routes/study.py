"""Modules 7 and 8 - targets, the weekly study plan, daily tasks and check-ins.

A student reads and writes only their own rows: the student routes never take an
id. Faculty read and plan for the students they mentor. Both use the same
services, so a week a mentor builds and a week the student builds are the same
object.
"""
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import require_faculty, require_student, require_assigned_student
from app.db.session import get_db
from app.models import StudentProfile, User
from app.schemas.study import (
    CheckInIn, CheckInOut, HistoryItemOut, ProgressOut, RecoverOut, TargetIn, TargetOut,
    TaskListOut, WeekOut, WeekRequest,
)
from app.services import academics, study_plan, study_tasks, targets
from app.services.targets import gap_analysis

router = APIRouter(tags=["study"])


def _current_term(db: Session, semester: int | None = None) -> str:
    term = academics.current_term(db, semester)
    if term is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="No academic term is set up yet"
        )
    return term.name


def _profile(db: Session, student_id: uuid.UUID) -> StudentProfile:
    profile = db.get(StudentProfile, student_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    return profile


def _target_out(db: Session, student_id: uuid.UUID, term: str, semester: int) -> TargetOut:
    gap = gap_analysis(db, student_id, term, semester)
    row = targets.stored_target(db, student_id, term)
    return TargetOut(
        term=gap.term,
        target_percentage=gap.target_percentage,
        target_gpa=gap.target_gpa,
        note=gap.note,
        is_explicit=gap.is_explicit,
        default_target_percent=gap.default_target_percent,
        current_percent=gap.current_percent,
        current_gpa=gap.current_gpa,
        gap_points=gap.gap_points,
        credits=gap.credits,
        weighted_points_needed=gap.weighted_points_needed,
        weighted_room=gap.weighted_room,
        grade_now=gap.grade_now,
        grade_at_target=gap.grade_at_target,
        single_subject_enough=gap.single_subject_enough,
        routes=[route.__dict__ for route in gap.routes],
        blockers=gap.blockers,
        statement=gap.statement,
        updated_at=row.updated_at if row else None,
    )


def _week_out(payload: dict | None) -> WeekOut | None:
    return WeekOut(**payload) if payload else None


def _week_start_or_400(value: date | None) -> date:
    today = date.today()
    week_start = (
        study_plan.week_start_for(value)
        if value is not None
        else study_plan.planning_week_start(today)
    )
    if week_start + timedelta(days=6) < today:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That week is already over. Build this week or a later one.",
        )
    return week_start


# --------------------------------------------------------------------------- #
# Student
# --------------------------------------------------------------------------- #
@router.get("/student/target", response_model=TargetOut)
def my_target(
    user: User = Depends(require_student), db: Session = Depends(get_db)
) -> TargetOut:
    profile = _profile(db, user.id)
    term = _current_term(db, profile.semester)
    return _target_out(db, user.id, term, profile.semester)


@router.put("/student/target", response_model=TargetOut)
def set_my_target(
    body: TargetIn,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> TargetOut:
    profile = _profile(db, user.id)
    term = _current_term(db, profile.semester)
    targets.set_target(
        db, user.id, term, body.target_percentage, body.target_gpa, body.note
    )
    return _target_out(db, user.id, term, profile.semester)


@router.get("/student/study-plan", response_model=WeekOut | None)
def my_week(
    week_start: date | None = Query(default=None),
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> WeekOut | None:
    return _week_out(study_plan.read_week(db, user.id, week_start))


@router.post("/student/study-plan", response_model=WeekOut)
def build_my_week(
    body: WeekRequest | None = None,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> WeekOut:
    profile = _profile(db, user.id)
    term = _current_term(db, profile.semester)
    week_start = _week_start_or_400(body.week_start if body else None)
    try:
        study_plan.generate_week(
            db, user.id, term, week_start, actor_id=user.id
        )
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from None
    payload = study_plan.read_week(db, user.id, week_start)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The week could not be built: there are no subjects with marks yet.",
        )
    return WeekOut(**payload)


@router.get("/student/tasks", response_model=TaskListOut)
def my_tasks(
    start: date | None = Query(default=None),
    end: date | None = Query(default=None),
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> TaskListOut:
    return TaskListOut(**study_tasks.list_tasks(db, user.id, start, end))


@router.post("/student/tasks/recover", response_model=RecoverOut)
def recover(
    body: WeekRequest | None = None,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> RecoverOut:
    # Recovery defaults to the week the task list defaults to, so a missed task
    # never jumps a week because of a default the student did not choose.
    today = date.today()
    requested = body.week_start if body else None
    week_start = study_plan.week_start_for(requested) if requested else study_plan.week_start_for(today)
    try:
        summary = study_tasks.recover_missed(db, user.id, week_start)
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from None
    return RecoverOut(
        week_start=summary["week_start"],
        week_end=summary["week_end"],
        moved=[
            {
                "id": item["id"],
                "activity": item["activity"],
                "from_date": item["from"],
                "to_date": item["to"],
            }
            for item in summary["moved"]
        ],
        unplaced=summary["unplaced"],
        remaining=summary["remaining"],
    )


@router.get("/student/tasks/history", response_model=list[HistoryItemOut])
def my_history(
    limit: int = Query(default=40, ge=1, le=200),
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> list[HistoryItemOut]:
    return [HistoryItemOut(**row) for row in study_tasks.history(db, user.id, limit)]


@router.post("/student/tasks/{task_id}/check-in", response_model=CheckInOut)
def check_in(
    task_id: uuid.UUID,
    body: CheckInIn,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> CheckInOut:
    try:
        task, row = study_tasks.check_in(
            db,
            user.id,
            task_id,
            body.status,
            difficulty=body.difficulty,
            note=body.note,
            minutes_spent=body.minutes_spent,
        )
    except LookupError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found") from None
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from None
    return CheckInOut(
        task=row,
        previous_status=row.get("previous_status"),
        progress=ProgressOut(**study_tasks.progress(db, user.id)),
    )


@router.get("/student/progress", response_model=ProgressOut)
def my_progress(
    user: User = Depends(require_student), db: Session = Depends(get_db)
) -> ProgressOut:
    return ProgressOut(**study_tasks.progress(db, user.id))


# --------------------------------------------------------------------------- #
# Faculty
# --------------------------------------------------------------------------- #
@router.get("/faculty/students/{student_id}/target", dependencies=[Depends(require_assigned_student)], response_model=TargetOut)
def student_target(
    student_id: uuid.UUID,
    _: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> TargetOut:
    profile = _profile(db, student_id)
    term = _current_term(db, profile.semester)
    return _target_out(db, student_id, term, profile.semester)


@router.put("/faculty/students/{student_id}/target", dependencies=[Depends(require_assigned_student)], response_model=TargetOut)
def set_student_target(
    student_id: uuid.UUID,
    body: TargetIn,
    _: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> TargetOut:
    profile = _profile(db, student_id)
    term = _current_term(db, profile.semester)
    targets.set_target(
        db, student_id, term, body.target_percentage, body.target_gpa, body.note
    )
    return _target_out(db, student_id, term, profile.semester)


@router.get("/faculty/students/{student_id}/study-plan", dependencies=[Depends(require_assigned_student)], response_model=WeekOut | None)
def student_week(
    student_id: uuid.UUID,
    week_start: date | None = Query(default=None),
    _: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> WeekOut | None:
    _profile(db, student_id)
    return _week_out(study_plan.read_week(db, student_id, week_start))


@router.post("/faculty/students/{student_id}/study-plan", dependencies=[Depends(require_assigned_student)], response_model=WeekOut)
def build_student_week(
    student_id: uuid.UUID,
    body: WeekRequest | None = None,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> WeekOut:
    profile = _profile(db, student_id)
    term = _current_term(db, profile.semester)
    week_start = _week_start_or_400(body.week_start if body else None)
    try:
        study_plan.generate_week(db, student_id, term, week_start, actor_id=user.id)
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from None
    payload = study_plan.read_week(db, student_id, week_start)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The week could not be built: there are no subjects with marks yet.",
        )
    return WeekOut(**payload)


@router.get("/faculty/students/{student_id}/tasks", dependencies=[Depends(require_assigned_student)], response_model=TaskListOut)
def student_tasks(
    student_id: uuid.UUID,
    start: date | None = Query(default=None),
    end: date | None = Query(default=None),
    _: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> TaskListOut:
    _profile(db, student_id)
    return TaskListOut(**study_tasks.list_tasks(db, student_id, start, end))


@router.get("/faculty/students/{student_id}/progress", dependencies=[Depends(require_assigned_student)], response_model=ProgressOut)
def student_progress(
    student_id: uuid.UUID,
    _: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> ProgressOut:
    _profile(db, student_id)
    return ProgressOut(**study_tasks.progress(db, student_id))
