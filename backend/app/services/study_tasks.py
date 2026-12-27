"""Module 8 - daily tasks, check-ins, progress and missed-task recovery.

A task is one session from the weekly plan, on one day, with a subject, an
activity and an estimate. Everything a student does with it is recorded:

* a check-in writes the new status, the difficulty the student felt, how long it
  actually took and an optional note, and it appends a `task_check_ins` row, so
  the history is never rewritten;
* a task whose day passed without a check-in is marked MISSED, with a check-in
  row saying it was the calendar that closed it, not the student;
* recovery moves a missed task to the next day with room left in the week. The
  original date is kept on the task, so a recovered task never pretends it was
  done on time;
* a missed task that the student then completes becomes RECOVERED: the work was
  done, late, and the record says so.

Completion is reported against the tasks that were due, not against the whole
plan: a week that has not happened yet is not a week the student failed.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import (
    Difficulty, InterventionPlan, PeriodicTest, PeriodicTestKind, PeriodicTestResult,
    StudyTask, Subject, SyllabusTopic, TaskCheckIn, TaskStatus, TopicKind,
)
from app.services.study_plan import week_start_for

OPEN = (TaskStatus.PENDING,)
FINISHED = (TaskStatus.DONE, TaskStatus.RECOVERED)


def _subjects(db: Session, tasks: list[StudyTask]) -> dict[uuid.UUID, Subject]:
    ids = {task.subject_id for task in tasks}
    if not ids:
        return {}
    return {
        subject.id: subject
        for subject in db.scalars(select(Subject).where(Subject.id.in_(ids))).all()
    }


def has_completed_topic_quiz(db: Session, student_id: uuid.UUID,
                             classroom_id: uuid.UUID, topic_id: uuid.UUID) -> bool:
    """A topic task requires a submitted AI quiz attempt for that same topic."""
    attempt_id = db.scalar(
        select(PeriodicTestResult.id)
        .join(PeriodicTest, PeriodicTest.id == PeriodicTestResult.test_id)
        .where(
            PeriodicTest.classroom_id == classroom_id,
            PeriodicTest.kind == PeriodicTestKind.TOPIC,
            PeriodicTest.topic_id == topic_id,
            func.jsonb_array_length(PeriodicTest.questions) > 0,
            PeriodicTestResult.student_id == student_id,
            PeriodicTestResult.marks.is_not(None),
        )
        .limit(1)
    )
    return attempt_id is not None


def task_rows(db: Session, tasks: list[StudyTask]) -> list[dict]:
    subjects = _subjects(db, tasks)
    topic_ids = {task.topic_id for task in tasks if task.topic_id is not None}
    topics = {
        topic.id: topic for topic in db.scalars(
            select(SyllabusTopic).where(SyllabusTopic.id.in_(topic_ids))
        ).all()
    } if topic_ids else {}
    task_ids = [task.id for task in tasks]
    topic_quizzes_done: set[tuple[uuid.UUID, uuid.UUID]] = set()
    published_topic_quizzes: dict[uuid.UUID, uuid.UUID] = {}
    student_ids = {task.student_id for task in tasks}
    if topic_ids and task_ids:
        classroom_ids_stmt = select(InterventionPlan.classroom_id).where(
            InterventionPlan.id.in_(select(StudyTask.plan_id).where(StudyTask.id.in_(task_ids))),
            InterventionPlan.classroom_id.is_not(None),
        )
        for quiz_id, q_topic_id in db.execute(
            select(PeriodicTest.id, PeriodicTest.topic_id)
            .where(
                PeriodicTest.classroom_id.in_(classroom_ids_stmt),
                PeriodicTest.kind == PeriodicTestKind.TOPIC,
                PeriodicTest.topic_id.in_(topic_ids),
                func.jsonb_array_length(PeriodicTest.questions) > 0,
            )
            .order_by(PeriodicTest.created_at.desc())
        ).all():
            if q_topic_id is not None:
                published_topic_quizzes.setdefault(q_topic_id, quiz_id)
        if student_ids:
            topic_quizzes_done = set(db.execute(
                select(PeriodicTestResult.student_id, PeriodicTest.topic_id)
                .join(PeriodicTest, PeriodicTest.id == PeriodicTestResult.test_id)
                .where(
                    PeriodicTest.classroom_id.in_(classroom_ids_stmt),
                    PeriodicTest.kind == PeriodicTestKind.TOPIC,
                    PeriodicTest.topic_id.in_(topic_ids),
                    func.jsonb_array_length(PeriodicTest.questions) > 0,
                    PeriodicTestResult.student_id.in_(student_ids),
                    PeriodicTestResult.marks.is_not(None),
                )
            ).all())
    minutes_spent: dict[uuid.UUID, int | None] = {}
    if task_ids:
        for checkin in db.scalars(
            select(TaskCheckIn)
            .where(TaskCheckIn.task_id.in_(task_ids))
            .order_by(TaskCheckIn.created_at.desc(), TaskCheckIn.id.desc())
        ).all():
            minutes_spent.setdefault(checkin.task_id, checkin.minutes_spent)
    rows = []
    for task in tasks:
        topic_obj = topics.get(task.topic_id) if task.topic_id is not None else None
        is_unit_fallback = topic_obj is not None and topic_obj.kind is TopicKind.UNIT
        quiz_id = None if is_unit_fallback else published_topic_quizzes.get(task.topic_id)
        quiz_required = bool(quiz_id is not None)
        payload = getattr(task, "classwork_payload", None)
        payload_dict = payload if isinstance(payload, dict) else {}
        attempt = payload_dict.get("attempt") if isinstance(payload_dict.get("attempt"), dict) else None
        rows.append({
            "id": task.id,
            "subject_code": subjects[task.subject_id].subject_code if task.subject_id in subjects else "",
            "subject": subjects[task.subject_id].subject_name if task.subject_id in subjects else "",
            "topic": topic_obj.topic_title if topic_obj else None,
            "topic_id": task.topic_id,
            "topic_kind": topic_obj.kind.value if topic_obj else None,
            "topic_quiz_id": quiz_id,
            "topic_quiz_required": quiz_required,
            "topic_quiz_complete": (
                ((task.student_id, task.topic_id) in topic_quizzes_done)
                if quiz_required else None
            ),
            "has_classwork": bool(payload_dict.get("lesson")),
            "mastery_passed": bool(attempt and attempt.get("passed")),
            "mastery_percent": attempt.get("percent") if attempt else None,
            "unit_ref": task.unit_ref,
            "activity": task.activity,
            "estimated_minutes": task.estimated_minutes,
            "status": task.status.value,
            "difficulty": task.difficulty.value if task.difficulty else None,
            "task_date": task.task_date,
            "completed_at": task.completed_at,
            "check_in_note": task.check_in_note,
            "minutes_spent": minutes_spent.get(task.id),
            "rescheduled_from": task.rescheduled_from_date,
        })
    return rows


# --------------------------------------------------------------------------- #
# The calendar
# --------------------------------------------------------------------------- #
def sweep_overdue(
    db: Session, student_id: uuid.UUID, today: date | None = None,
    classroom_id: uuid.UUID | None = None,
) -> int:
    """Close out days that have passed without a check-in."""
    today = today or date.today()
    query = select(StudyTask)
    if classroom_id is not None:
        query = query.join(InterventionPlan, InterventionPlan.id == StudyTask.plan_id).where(
            InterventionPlan.classroom_id == classroom_id
        )
    rows = list(
        db.scalars(
            query.where(
                StudyTask.student_id == student_id,
                StudyTask.status == TaskStatus.PENDING,
                StudyTask.task_date < today,
            )
        ).all()
    )
    for task in rows:
        task.status = TaskStatus.MISSED
        task.completed_at = None
        db.add(
            TaskCheckIn(
                task_id=task.id,
                student_id=student_id,
                status=TaskStatus.MISSED,
                note="The day passed without a check-in, so the task was marked missed.",
            )
        )
    if rows:
        db.commit()
    return len(rows)


def list_tasks(
    db: Session,
    student_id: uuid.UUID,
    start: date | None = None,
    end: date | None = None,
    today: date | None = None,
) -> dict:
    today = today or date.today()
    sweep_overdue(db, student_id, today)
    start = start or week_start_for(today)
    end = end or start + timedelta(days=6)

    tasks = list(
        db.scalars(
            select(StudyTask)
            .where(
                StudyTask.student_id == student_id,
                StudyTask.task_date >= start,
                StudyTask.task_date <= end,
            )
            .order_by(StudyTask.task_date, StudyTask.created_at)
        ).all()
    )
    rows = task_rows(db, tasks)
    counts = {"pending": 0, "done": 0, "missed": 0, "recovered": 0}
    for task in tasks:
        key = task.status.value.lower()
        counts[key] = counts.get(key, 0) + 1

    overdue = [row for row in rows if row["status"] == "MISSED" and row["task_date"] <= today]
    return {
        "start": start,
        "end": end,
        "today": today,
        "tasks": rows,
        "today_tasks": [row for row in rows if row["task_date"] == today],
        "overdue": overdue,
        "counts": counts,
        "planned_minutes": sum(task.estimated_minutes for task in tasks),
        "completed_minutes": sum(
            task.estimated_minutes for task in tasks if task.status in FINISHED
        ),
    }


# --------------------------------------------------------------------------- #
# Check-in
# --------------------------------------------------------------------------- #
def check_in(
    db: Session,
    student_id: uuid.UUID,
    task_id: uuid.UUID,
    status: str,
    difficulty: str | None = None,
    note: str | None = None,
    minutes_spent: int | None = None,
    today: date | None = None,
) -> tuple[StudyTask, dict]:
    today = today or date.today()
    task = db.get(StudyTask, task_id)
    if task is None or task.student_id != student_id:
        raise LookupError("Task not found")

    try:
        wanted = TaskStatus(status.upper())
    except ValueError:
        raise ValueError("A check-in is either DONE or MISSED") from None
    if wanted not in (TaskStatus.DONE, TaskStatus.MISSED):
        raise ValueError("A check-in is either DONE or MISSED")
    if wanted is TaskStatus.DONE and task.topic_id is not None:
        topic_row = db.get(SyllabusTopic, task.topic_id)
        is_unit_task = topic_row is not None and topic_row.kind is TopicKind.UNIT
        if not is_unit_task:
            plan = db.get(InterventionPlan, task.plan_id)
            if (plan is not None and plan.classroom_id is not None
                    and not has_completed_topic_quiz(db, student_id, plan.classroom_id, task.topic_id)):
                quiz_exists = True if topic_row is None else (
                    db.scalar(
                        select(PeriodicTest.id).where(
                            PeriodicTest.classroom_id == plan.classroom_id,
                            PeriodicTest.kind == PeriodicTestKind.TOPIC,
                            PeriodicTest.topic_id == task.topic_id,
                            func.jsonb_array_length(PeriodicTest.questions) > 0,
                        ).limit(1)
                    )
                    is not None
                )
                if quiz_exists:
                    raise ValueError("Complete the AI quiz for this topic before marking the study task done")

    difficulty_value = None
    if difficulty:
        try:
            difficulty_value = Difficulty(difficulty.upper())
        except ValueError:
            raise ValueError("Difficulty is EASY, MODERATE or DIFFICULT") from None

    previous = task.status
    if wanted is TaskStatus.DONE:
        task.status = TaskStatus.RECOVERED if previous is TaskStatus.MISSED else TaskStatus.DONE
        task.completed_at = _now()
    else:
        task.status = TaskStatus.MISSED
        task.completed_at = None
    if difficulty_value is not None:
        task.difficulty = difficulty_value
    if note is not None:
        task.check_in_note = note.strip() or None

    db.add(
        TaskCheckIn(
            task_id=task.id,
            student_id=student_id,
            status=task.status,
            difficulty=difficulty_value,
            note=note.strip() if note and note.strip() else None,
            minutes_spent=minutes_spent,
        )
    )
    db.commit()
    db.refresh(task)
    row = task_rows(db, [task])[0]
    row["previous_status"] = previous.value
    return task, row


def _now():
    from datetime import datetime, timezone

    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- #
# Missed-task recovery
# --------------------------------------------------------------------------- #
def recover_missed(
    db: Session,
    student_id: uuid.UUID,
    week_start: date | None = None,
    today: date | None = None,
    settings: Settings | None = None,
    classroom_id: uuid.UUID | None = None,
) -> dict:
    """Move missed work into the days that still have room this week."""
    settings = settings or get_settings()
    today = today or date.today()
    week_start = week_start or week_start_for(today)
    week_end = week_start + timedelta(days=6)
    if week_end < today:
        raise ValueError("That week is already over")

    sweep_overdue(db, student_id, today, classroom_id)

    days = [
        week_start + timedelta(days=offset)
        for offset in range(7)
        if week_start + timedelta(days=offset) >= today
    ]
    planned = {day: 0 for day in days}
    planned_query = select(StudyTask)
    if classroom_id is not None:
        planned_query = planned_query.join(InterventionPlan, InterventionPlan.id == StudyTask.plan_id).where(
            InterventionPlan.classroom_id == classroom_id
        )
    for task in db.scalars(
        planned_query.where(
            StudyTask.student_id == student_id,
            StudyTask.status == TaskStatus.PENDING,
            StudyTask.task_date >= week_start,
            StudyTask.task_date <= week_end,
        )
    ).all():
        planned[task.task_date] = planned.get(task.task_date, 0) + task.estimated_minutes

    missed_query = select(StudyTask)
    if classroom_id is not None:
        missed_query = missed_query.join(InterventionPlan, InterventionPlan.id == StudyTask.plan_id).where(
            InterventionPlan.classroom_id == classroom_id
        )
    missed = list(
        db.scalars(
            missed_query.where(
                StudyTask.student_id == student_id,
                StudyTask.status == TaskStatus.MISSED,
                StudyTask.task_date >= week_start - timedelta(days=14),
                # Only work that is actually overdue. A task cannot be moved out
                # of a day that has not happened yet.
                StudyTask.task_date <= today,
            )
            .order_by(StudyTask.task_date, StudyTask.created_at)
        ).all()
    )

    moved: list[dict] = []
    unplaced: list[dict] = []
    for task in missed:
        original = task.task_date
        target = next(
            (
                day
                for day in days
                if planned.get(day, 0) + task.estimated_minutes <= settings.max_minutes_per_day
            ),
            None,
        )
        if target is None:
            unplaced.append(
                {
                    "id": task.id,
                    "activity": task.activity,
                    "task_date": task.task_date,
                    "reason": (
                        f"The rest of this week is at the {settings.max_minutes_per_day}-minute "
                        "limit, so there is no honest slot for it."
                    ),
                }
            )
            continue
        task.task_date = target
        task.status = TaskStatus.PENDING
        task.rescheduled_from_date = original
        planned[target] = planned.get(target, 0) + task.estimated_minutes
        db.add(
            TaskCheckIn(
                task_id=task.id,
                student_id=student_id,
                status=TaskStatus.PENDING,
                note=(
                    f"Recovered: moved from {original.isoformat()} to {target.isoformat()} "
                    "after it was missed."
                ),
            )
        )
        moved.append(
            {
                "id": task.id,
                "activity": task.activity,
                "from": original,
                "to": target,
            }
        )

    if moved or unplaced:
        db.commit()

    return {
        "week_start": week_start,
        "week_end": week_end,
        "moved": moved,
        "unplaced": unplaced,
        "remaining": [{"date": day, "planned_minutes": planned.get(day, 0)} for day in days],
    }


def classroom_progress(
    db: Session, student_id: uuid.UUID, classroom_id: uuid.UUID,
    today: date | None = None,
) -> dict:
    """Progress rollup restricted to one classroom's intervention plans."""
    today = today or date.today()
    start = week_start_for(today)
    end = start + timedelta(days=6)
    sweep_overdue(db, student_id, today, classroom_id)
    tasks = list(db.scalars(
        select(StudyTask)
        .join(InterventionPlan, InterventionPlan.id == StudyTask.plan_id)
        .where(
            StudyTask.student_id == student_id,
            InterventionPlan.classroom_id == classroom_id,
        )
        .order_by(StudyTask.task_date, StudyTask.created_at)
    ).all())
    counts = {status.value.lower(): 0 for status in TaskStatus}
    by_subject: dict[uuid.UUID, dict] = {}
    difficulty: dict[str, int] = {}
    for task in tasks:
        counts[task.status.value.lower()] += 1
        row = by_subject.setdefault(task.subject_id, {"done": 0, "total": 0})
        row["total"] += 1
        if task.status in FINISHED:
            row["done"] += 1
        if task.difficulty:
            difficulty[task.difficulty.value] = difficulty.get(task.difficulty.value, 0) + 1
    subjects = _subjects(db, tasks)
    week_tasks = [task for task in tasks if start <= task.task_date <= end]
    due = [task for task in tasks if task.task_date <= today]
    done_due = [task for task in due if task.status in FINISHED]
    return {
        "today": today,
        "week_start": start,
        "week_end": end,
        "counts": counts,
        "due": len(due),
        "completion_rate": round(len(done_due) / len(due) * 100, 1) if due else None,
        "week": {
            "tasks": len(week_tasks),
            "done": sum(task.status in FINISHED for task in week_tasks),
            "planned_minutes": sum(task.estimated_minutes for task in week_tasks),
            "completed_minutes": sum(task.estimated_minutes for task in week_tasks if task.status in FINISHED),
        },
        "streak_days": 0,
        "per_subject": [
            {"subject_code": subjects[sid].subject_code, "subject": subjects[sid].subject_name,
             **values}
            for sid, values in by_subject.items() if sid in subjects
        ],
        "difficulty": difficulty,
    }


# --------------------------------------------------------------------------- #
# Progress
# --------------------------------------------------------------------------- #
def progress(
    db: Session, student_id: uuid.UUID, today: date | None = None
) -> dict:
    today = today or date.today()
    sweep_overdue(db, student_id, today)
    tasks = list(
        db.scalars(
            select(StudyTask)
            .where(StudyTask.student_id == student_id)
            .order_by(StudyTask.task_date)
        ).all()
    )
    week_start = week_start_for(today)
    week_end = week_start + timedelta(days=6)

    counts = {"pending": 0, "done": 0, "missed": 0, "recovered": 0}
    for task in tasks:
        key = task.status.value.lower()
        counts[key] = counts.get(key, 0) + 1

    due = [task for task in tasks if task.task_date <= today]
    finished = [task for task in due if task.status in FINISHED]
    completion_rate = round(len(finished) / len(due) * 100, 1) if due else None

    week = [task for task in tasks if week_start <= task.task_date <= week_end]
    week_done = [task for task in week if task.status in FINISHED]

    streak = 0
    for offset in range(0, 30):
        day = today - timedelta(days=offset)
        day_tasks = [task for task in tasks if task.task_date == day]
        if not day_tasks:
            continue
        if all(task.status in FINISHED for task in day_tasks):
            streak += 1
        else:
            break

    subjects = _subjects(db, tasks)
    per_subject: dict[uuid.UUID, dict] = {}
    for task in week:
        entry = per_subject.setdefault(
            task.subject_id,
            {
                "subject_code": subjects[task.subject_id].subject_code if task.subject_id in subjects else "",
                "subject": subjects[task.subject_id].subject_name if task.subject_id in subjects else "",
                "done": 0,
                "total": 0,
            },
        )
        entry["total"] += 1
        if task.status in FINISHED:
            entry["done"] += 1

    difficulty_counts = {"EASY": 0, "MODERATE": 0, "DIFFICULT": 0}
    for task in tasks:
        if task.difficulty is not None:
            difficulty_counts[task.difficulty.value] = difficulty_counts.get(task.difficulty.value, 0) + 1

    return {
        "today": today,
        "week_start": week_start,
        "week_end": week_end,
        "counts": counts,
        "due": len(due),
        "completion_rate": completion_rate,
        "week": {
            "tasks": len(week),
            "done": len(week_done),
            "planned_minutes": sum(task.estimated_minutes for task in week),
            "completed_minutes": sum(task.estimated_minutes for task in week_done),
        },
        "streak_days": streak,
        "per_subject": sorted(per_subject.values(), key=lambda item: item["subject_code"]),
        "difficulty": difficulty_counts,
    }


def history(db: Session, student_id: uuid.UUID, limit: int = 40) -> list[dict]:
    rows = db.execute(
        select(TaskCheckIn, StudyTask, Subject)
        .join(StudyTask, StudyTask.id == TaskCheckIn.task_id)
        .outerjoin(Subject, Subject.id == StudyTask.subject_id)
        .where(TaskCheckIn.student_id == student_id)
        .order_by(TaskCheckIn.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": check_in.id,
            "task_id": task.id,
            "subject_code": subject.subject_code if subject else "",
            "subject": subject.subject_name if subject else "",
            "activity": task.activity,
            "task_date": task.task_date,
            "status": check_in.status.value,
            "difficulty": check_in.difficulty.value if check_in.difficulty else None,
            "note": check_in.note,
            "minutes_spent": check_in.minutes_spent,
            "at": check_in.created_at,
        }
        for check_in, task, subject in rows
    ]
