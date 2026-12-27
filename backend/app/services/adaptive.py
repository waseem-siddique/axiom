"""Module 10 - adaptive recommendations.

The plan is generated from marks. This layer looks at what actually happened
after the plan was handed over: which sessions were finished, which were marked
missed, how hard the student said they were, and what the student thought of the
plan. From that it proposes a small, explainable change to the next week and,
when it is applied, writes a new plan revision and a new week.

Nothing here invents a number. Every adjustment names the evidence behind it.
"""
import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    Difficulty, InterventionPlan, PeriodicTest, PeriodicTestResult, RevisionTrigger, StudentProfile,
    StudyTask, Subject, TaskCheckIn, TaskStatus, User,
)
from app.services import feedback as feedback_service
from app.services import planner, study_plan
from app.services.analysis import analyse_student

LOOKBACK_DAYS = 28


class AdaptiveError(Exception):
    """An adaptive request that cannot be carried out."""


def _evidence(db: Session, student_id: uuid.UUID, term: str) -> dict:
    today = date.today()
    since = today - timedelta(days=LOOKBACK_DAYS)
    tasks = db.scalars(
        select(StudyTask).where(
            StudyTask.student_id == student_id,
            StudyTask.task_date >= since,
            StudyTask.task_date <= today,
        )
    ).all()

    per_subject: dict[uuid.UUID, dict] = {}
    for task in tasks:
        entry = per_subject.setdefault(
            task.subject_id,
            {"due": 0, "done": 0, "missed": 0, "difficult": 0, "recovered": 0, "minutes": 0},
        )
        entry["due"] += 1
        if task.status in (TaskStatus.DONE, TaskStatus.RECOVERED):
            entry["done"] += 1
            if task.status is TaskStatus.RECOVERED:
                entry["recovered"] += 1
            entry["minutes"] += task.estimated_minutes or 0
        elif task.status is TaskStatus.MISSED:
            entry["missed"] += 1
        if task.difficulty is Difficulty.DIFFICULT:
            entry["difficult"] += 1

    subjects = {
        subject.id: subject
        for subject in db.scalars(select(Subject).where(Subject.id.in_(list(per_subject))))
    } if per_subject else {}

    test_rows = db.execute(
        select(PeriodicTest, PeriodicTestResult)
        .join(PeriodicTestResult, PeriodicTestResult.test_id == PeriodicTest.id)
        .where(PeriodicTestResult.student_id == student_id, PeriodicTestResult.marks.isnot(None))
        .order_by(PeriodicTest.scheduled_on.desc())
        .limit(6)
    ).all()
    test_changes: list[dict] = []
    for test, result in test_rows:
        if result.baseline_percent is None:
            continue
        percent = float(result.marks) / float(test.max_marks) * 100
        test_changes.append(
            {
                "test_id": str(test.id),
                "title": test.title,
                "subject_id": str(test.subject_id),
                "subject_code": subjects[test.subject_id].subject_code
                if test.subject_id in subjects
                else "",
                "change": round(percent - float(result.baseline_percent), 1),
            }
        )

    plan = db.scalar(
        select(InterventionPlan)
        .where(InterventionPlan.student_id == student_id, InterventionPlan.term == term)
        .order_by(InterventionPlan.version.desc())
        .limit(1)
    )
    ratings = feedback_service.recent_ratings(db, student_id)
    return {
        "tasks": tasks,
        "per_subject": per_subject,
        "subjects": subjects,
        "test_changes": test_changes,
        "plan": plan,
        "ratings": ratings,
        "since": since,
        "today": today,
    }


def _due_rate(entry: dict) -> float | None:
    return (entry["done"] / entry["due"]) if entry["due"] else None


def recommendation(db: Session, student_id: uuid.UUID, term: str) -> dict:
    settings = get_settings()
    evidence = _evidence(db, student_id, term)
    plan = evidence["plan"]
    if plan is None:
        raise AdaptiveError(
            "There is no plan to adapt yet. Generate the plan first, then this screen can read "
            "the check-ins against it."
        )

    # The same risk scores the week is built from, so the weight shown here is the
    # weight the planner will actually use.
    profile = db.get(StudentProfile, student_id)
    analysis = analyse_student(db, student_id, term, profile.semester if profile else None)
    risk_by_id = {subject.subject_id: subject.risk for subject in analysis.subjects}

    adjustments: list[dict] = []
    scale: dict[uuid.UUID, float] = {}

    for priority in plan.priorities:
        subject = evidence["subjects"].get(priority.subject_id) or db.get(Subject, priority.subject_id)
        if subject is None:
            continue
        entry = evidence["per_subject"].get(priority.subject_id)
        weight = max(10.0, float(risk_by_id.get(priority.subject_id, 50.0)))
        factor = 1.0
        reason = ""
        if entry and entry["due"] >= 2:
            rate = _due_rate(entry) or 0.0
            difficult_share = entry["difficult"] / entry["due"]
            if rate < 0.5:
                factor = 0.7
                reason = (
                    f"{entry['done']} of {entry['due']} sessions were finished in the last "
                    f"{LOOKBACK_DAYS} days, so the week is asking for more than is happening"
                )
            elif rate >= 0.9 and difficult_share >= 0.5:
                factor = 0.85
                reason = (
                    f"every session was finished but {entry['difficult']} of {entry['due']} were "
                    "reported difficult, so the load is too high to grow"
                )
            elif rate >= 0.9:
                factor = 1.2
                reason = f"every one of the {entry['due']} sessions was finished, so this subject can carry more"
        tests = [row for row in evidence["test_changes"] if row["subject_id"] == str(subject.id)]
        if tests:
            change = tests[0]["change"]
            if change <= -5:
                factor *= 0.85
                reason = (
                    (reason + "; " if reason else "")
                    + f"the periodic test in this subject came back {abs(change):.0f} points below the "
                    "average that was there before it"
                )
            elif change >= 5:
                factor *= 1.1
                reason = (
                    (reason + "; " if reason else "")
                    + f"the periodic test came back {change:.0f} points above the earlier average"
                )
        if factor != 1.0:
            scale[subject.id] = round(factor, 2)
            adjustments.append(
                {
                    "subject_id": str(subject.id),
                    "subject_code": subject.subject_code,
                    "subject_name": subject.subject_name,
                    "from_weight": round(weight, 1),
                    "to_weight": round(weight * factor, 1),
                    "factor": round(factor, 2),
                    "reason": reason,
                }
            )

    minutes = settings.weekly_study_minutes
    minutes_reason = ""
    finished = [task for task in evidence["tasks"] if task.status in (TaskStatus.DONE, TaskStatus.RECOVERED)]
    missed = [task for task in evidence["tasks"] if task.status is TaskStatus.MISSED]
    due = len(evidence["tasks"])
    completion = (len(finished) / due * 100) if due else None

    if completion is not None and completion < 50 and due >= 3:
        minutes = max(120, int(settings.weekly_study_minutes * 0.75))
        minutes_reason = (
            f"only {completion:.0f}% of the last {due} sessions were finished, so the week shrinks "
            f"from {settings.weekly_study_minutes} to {minutes} minutes"
        )
    elif completion is not None and completion >= 85 and len(missed) == 0:
        minutes = min(settings.weekly_study_minutes + 60, settings.max_minutes_per_day * settings.study_days_per_week)
        minutes_reason = (
            f"{completion:.0f}% of the last {due} sessions were finished with nothing missed, so the "
            f"week grows from {settings.weekly_study_minutes} to {minutes} minutes"
        )

    ratings = evidence["ratings"]
    average_rating = round(sum(ratings) / len(ratings), 2) if ratings else None
    notes: list[str] = []
    if average_rating is not None and average_rating <= 2.0:
        minutes = max(120, int(minutes * 0.9))
        minutes_reason = (
            (minutes_reason + "; " if minutes_reason else "")
            + f"the student rated the last plan {average_rating:g} out of 5, so the week is cut to {minutes} minutes"
        )
        notes.append(
            "A low rating on the plan is evidence about the plan, not about the student. The week "
            "gets smaller before it gets harder."
        )
    if not adjustments and minutes == settings.weekly_study_minutes:
        notes.append(
            "Nothing in the check-ins justifies a change this week. The plan stays as it is."
        )

    return {
        "student_id": str(student_id),
        "term": term,
        "plan_id": str(plan.id),
        "plan_version": plan.version,
        "lookback_days": LOOKBACK_DAYS,
        "evidence": {
            "sessions_due": due,
            "sessions_finished": len(finished),
            "sessions_missed": len(missed),
            "completion_rate": round(completion, 1) if completion is not None else None,
            "average_rating": average_rating,
            "ratings": ratings,
            "periodic_tests": evidence["test_changes"],
        },
        "minutes": {
            "from": settings.weekly_study_minutes,
            "to": minutes,
            "reason": minutes_reason,
        },
        "adjustments": adjustments,
        "notes": notes,
    }


def apply(db: Session, student_id: uuid.UUID, term: str, *, actor_id: uuid.UUID) -> dict:
    """Write the recommendation into a new plan revision and a new week."""
    plan = recommendation(db, student_id, term)
    settings = get_settings()
    scale = {
        uuid.UUID(row["subject_id"]): row["factor"] for row in plan["adjustments"]
    }
    adjusted = settings.model_copy(update={"weekly_study_minutes": plan["minutes"]["to"]})

    profile = db.get(StudentProfile, student_id)
    if profile is None:
        raise AdaptiveError("Student profile not found")

    new_plan, _draft, _analysis = planner.generate_plan(
        db, student_id, term, actor_id=actor_id, use_llm=False, trigger=RevisionTrigger.FEEDBACK
    )
    week, week_draft, _analysis = study_plan.generate_week(
        db, student_id, term, None, actor_id=actor_id, settings=adjusted, weight_scale=scale
    )
    return {
        "plan_id": str(new_plan.id),
        "plan_version": new_plan.version,
        "week_id": str(week.id),
        "week_revision": week_draft.revision_no,
        "sessions": len(week_draft.sessions),
        "weekly_minutes": adjusted.weekly_study_minutes,
        "adjustments": plan["adjustments"],
        "minutes": plan["minutes"],
        "basis": plan["evidence"],
    }
