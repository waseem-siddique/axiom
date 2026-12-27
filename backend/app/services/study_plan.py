"""Module 7 - the weekly study plan.

The intervention plan says which subjects matter and why. This service turns it
into a week: which subject on which day, for how long, starting at which
syllabus unit, and one task per session that the student can tick off.

The rules are stated rather than hidden:

* only the subjects the intervention plan ranked are planned, in its order;
* a subject's share of the week follows its risk score, with a floor of one
  session so no priority is planned away;
* sessions are spread across the study days instead of stacked on one day, and
  no day takes more than `MAX_MINUTES_PER_DAY`;
* a session points at a syllabus unit, walking forward through the units as the
  week goes on. AXIOM still does not track how far the class has reached, so the
  unit is a starting point, not a measurement;
* generating a second time for the same week stores a new revision and leaves
  the first one archived. Tasks already checked off are kept; open ones from the
  old revision are withdrawn, because they were replaced.

Everything is deterministic: the same evidence and the same week produce the
same plan.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import (
    Classroom, ClassroomEnrollment, InterventionPlan, PlanPriority, RevisionTrigger,
    StudentProfile, StudyPlan, StudyPlanItem, StudyPlanStatus, StudyTask, Subject,
    SyllabusTopic, TaskStatus, TopicKind,
)
from app.services import planner
from app.services.analysis import StudentAnalysis, SubjectAnalysis, analyse_student

MAX_SUBJECTS = 3
GAP_WEIGHT = 20.0  # below the 35 risk floor, so plan priorities always outrank it

WEEKDAY_LABELS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


def week_start_for(day: date) -> date:
    """The Monday of the week that contains `day`."""
    return day - timedelta(days=day.weekday())


def planning_week_start(today: date | None = None, settings: Settings | None = None) -> date:
    """The week a new plan should be built for.

    On the last day of the study week (the rest day) there is nothing left to
    plan, so the next week is the useful target instead of a single Sunday
    session.
    """
    settings = settings or get_settings()
    today = today or date.today()
    week_start = week_start_for(today)
    last_study_day = min(6, max(0, settings.study_days_per_week - 1))
    if today.weekday() > last_study_day:
        return week_start + timedelta(days=7)
    return week_start


@dataclass
class SessionDraft:
    subject_id: uuid.UUID
    subject_code: str
    subject_name: str
    topic_id: uuid.UUID | None
    topic_title: str | None
    unit_ref: str | None
    day_of_week: int
    minutes: int
    activity: str
    focus_note: str
    priority_rank: int


@dataclass
class WeekDraft:
    week_start: date
    week_end: date
    revision_no: int
    sessions: list[SessionDraft] = field(default_factory=list)
    basis: str = ""
    notes: list[str] = field(default_factory=list)
    plan_id: uuid.UUID | None = None

    @property
    def total_minutes(self) -> int:
        return sum(session.minutes for session in self.sessions)

    @property
    def subject_count(self) -> int:
        return len({session.subject_id for session in self.sessions})


# --------------------------------------------------------------------------- #
# Choosing what to study
# --------------------------------------------------------------------------- #
@dataclass
class Candidate:
    subject: Subject
    subject_code: str
    subject_name: str
    topic_id: uuid.UUID | None
    units: list[SyllabusTopic]
    start_index: int
    weight: float
    rank: int
    source: str = "plan"  # "plan" (the intervention plan ranked it) or "gap"
    risk: float = 0.0


def _units(db: Session, subject_id: uuid.UUID) -> list[SyllabusTopic]:
    return list(
        db.scalars(
            select(SyllabusTopic)
            .where(SyllabusTopic.subject_id == subject_id, SyllabusTopic.kind == TopicKind.UNIT)
            .order_by(SyllabusTopic.unit_no, SyllabusTopic.position)
        ).all()
    )


def _candidates(
    db: Session,
    analysis: StudentAnalysis,
    plan: InterventionPlan,
    weight_scale: dict[uuid.UUID, float] | None = None,
) -> list[Candidate]:
    """Subjects for the week, with the weight each one gets.

    ``weight_scale`` is how Module 10's adaptive recommendations nudge a subject
    up or down after the check-ins: the risk score stays the base, and the scale
    is the evidence from what actually happened.
    """
    weight_scale = weight_scale or {}
    by_id = {subject.subject_id: subject for subject in analysis.subjects}
    candidates: list[Candidate] = []

    for priority in plan.priorities:
        subject = priority.subject
        if subject is None:
            continue
        analysed = by_id.get(subject.id)
        units = _units(db, subject.id)
        start = 0
        if priority.topic_id:
            for index, unit in enumerate(units):
                if unit.id == priority.topic_id:
                    start = index
                    break
        elif len(units) > 1:
            start = 1  # skip the opening unit, usually prerequisite revision
        candidates.append(
            Candidate(
                subject=subject,
                subject_code=subject.subject_code,
                subject_name=subject.subject_name,
                topic_id=units[start].id if units else priority.topic_id,
                units=units,
                start_index=start,
                weight=max(10.0, analysed.risk if analysed else 50.0)
                * weight_scale.get(subject.id, 1.0),
                rank=priority.priority_rank,
                source="plan",
                risk=analysed.risk if analysed else 0.0,
            )
        )

    # The plan only ranks subjects above the risk floor. When the student's own
    # target is still out of reach, the subjects with the most room to close that
    # gap join the week at a lower weight, so the target is not decorative.
    if candidates and len(candidates) < MAX_SUBJECTS and analysis.credit_weighted_percent is not None:
        gap = analysis.target_percentage - analysis.credit_weighted_percent
        if gap > 0:
            chosen = {candidate.subject.id for candidate in candidates}
            extra = sorted(
                [
                    subject
                    for subject in analysis.subjects
                    if subject.has_data and subject.subject_id not in chosen
                ],
                key=lambda subject: (100.0 - subject.percent) * (subject.credits or 1.0),
                reverse=True,
            )[: MAX_SUBJECTS - len(candidates)]
            for analysed in extra:
                subject = db.get(Subject, analysed.subject_id)
                if subject is None:
                    continue
                units = _units(db, subject.id)
                candidates.append(
                    Candidate(
                        subject=subject,
                        subject_code=subject.subject_code,
                        subject_name=subject.subject_name,
                        topic_id=units[1].id if len(units) > 1 else (units[0].id if units else None),
                        units=units,
                        start_index=1 if len(units) > 1 else 0,
                        weight=GAP_WEIGHT * weight_scale.get(subject.id, 1.0),
                        rank=len(candidates) + 1,
                        source="gap",
                        risk=analysed.risk,
                    )
                )

    if candidates:
        return candidates

    # Nothing was flagged: a maintenance week on the weakest subjects, so the
    # student still has a week and the screen is never empty.
    weakest = sorted(
        [subject for subject in analysis.subjects if subject.has_data],
        key=lambda item: item.percent,
    )[:3]
    for rank, analysed in enumerate(weakest, start=1):
        subject = db.get(Subject, analysed.subject_id)
        if subject is None:
            continue
        units = _units(db, subject.id)
        candidates.append(
            Candidate(
                subject=subject,
                subject_code=subject.subject_code,
                subject_name=subject.subject_name,
                topic_id=units[1].id if len(units) > 1 else (units[0].id if units else None),
                units=units,
                start_index=1 if len(units) > 1 else 0,
                weight=1.0 * weight_scale.get(subject.id, 1.0),
                rank=rank,
            )
        )
    return candidates


def _allocate(total: int, weights: list[float]) -> list[int]:
    """Largest-remainder split with a floor of one session each."""
    if not weights:
        return []
    total = max(total, len(weights))
    share = sum(weights) or float(len(weights))
    raw = [total * weight / share for weight in weights]
    counts = [max(1, int(value)) for value in raw]
    guard = 0
    while sum(counts) > total and guard < 200:
        guard += 1
        index = max(
            (i for i in range(len(counts)) if counts[i] > 1),
            key=lambda i: (counts[i] - raw[i], counts[i]),
            default=None,
        )
        if index is None:
            break
        counts[index] -= 1
    while sum(counts) < total and guard < 400:
        guard += 1
        index = max(range(len(counts)), key=lambda i: (raw[i] - counts[i], weights[i]))
        counts[index] += 1
    return counts


def _study_days(today: date, week_start: date, settings: Settings) -> list[int]:
    """The weekdays still available: Monday to Saturday, never in the past."""
    days = list(range(max(0, min(6, settings.study_days_per_week - 1)) + 1))
    if week_start + timedelta(days=6) < today:
        return []
    days = [day for day in days if week_start + timedelta(days=day) >= today]
    if not days:
        # Mid-week start on the rest day: plan the rest of today rather than
        # hand back an empty week.
        days = [today.weekday()]
    return days


def _preferred_days(count: int, days: list[int], offset: int) -> list[int]:
    """`count` days spread evenly across the available days, starting at offset."""
    if count <= 0 or not days:
        return []
    if count == 1:
        return [days[offset % len(days)]]
    span = len(days) - 1
    picks: list[int] = []
    for step in range(count):
        index = round(step * span / (count - 1)) if count > 1 else 0
        picks.append(days[(offset + index) % len(days)])
    # Remove collisions from the wrap-around, keeping the order.
    seen: list[int] = []
    for day in picks:
        if day in seen:
            continue
        seen.append(day)
    missing = count - len(seen)
    for day in days:
        if missing <= 0:
            break
        if day not in seen:
            seen.append(day)
            missing -= 1
    return seen[:count]


def _activity(index: int, unit: SyllabusTopic | None, subject_name: str) -> str:
    if unit is None:
        if index == 0:
            return f"Work through {subject_name} notes and list the topics you cannot explain"
        return f"Redo the {subject_name} questions you got wrong last time"
    title = unit.topic_title
    if index == 0:
        return f"Study {title} and write the unit back from memory"
    if index == 1:
        return f"Revise {title} and answer the unit-end questions"
    return f"Work the {title} problems again, then summarise the unit in half a page"


def _basis(
    analysis: StudentAnalysis,
    candidates: list[Candidate],
    counts: list[int],
    sessions: list[SessionDraft],
    settings: Settings,
    plan: InterventionPlan,
) -> str:
    parts = [
        f"Built from plan version {plan.version} for {analysis.term}."
    ]
    flagged = [(candidate, count) for candidate, count in zip(candidates, counts) if candidate.source == "plan"]
    added = [(candidate, count) for candidate, count in zip(candidates, counts) if candidate.source == "gap"]
    if flagged:
        detail = ", ".join(
            f"{candidate.subject_name} {count} session{'s' if count != 1 else ''} "
            f"(risk {candidate.risk:.0f}/100)"
            for candidate, count in flagged
        )
        parts.append(f"The plan's priorities take the time: {detail}.")
    else:
        parts.append(
            "Nothing is flagged this week, so the week is a maintenance plan on the weakest "
            "subjects."
        )
    if added:
        detail = ", ".join(
            f"{candidate.subject_name} {count}" for candidate, count in added
        )
        parts.append(
            f"The average is {analysis.target_percentage - (analysis.credit_weighted_percent or 0):.0f} "
            f"points under the target of {analysis.target_percentage:.0f}%, so the subjects with the "
            f"most room join at a lower weight: {detail}."
        )
    days = sorted({session.day_of_week for session in sessions})
    parts.append(
        f"{len(sessions)} sessions of {settings.session_minutes} minutes across "
        f"{len(days)} day{'s' if len(days) != 1 else ''}, {sum(s.minutes for s in sessions)} "
        f"minutes in total, no day above {settings.max_minutes_per_day} minutes."
    )
    return " ".join(parts)


def draft_week(
    db: Session,
    student_id: uuid.UUID,
    term: str,
    week_start: date,
    today: date | None = None,
    settings: Settings | None = None,
    weight_scale: dict[uuid.UUID, float] | None = None,
) -> tuple[WeekDraft, StudentAnalysis, InterventionPlan]:
    settings = settings or get_settings()
    today = today or date.today()
    profile = db.get(StudentProfile, student_id)
    if profile is None:
        raise ValueError("Student profile not found")

    analysis = analyse_student(db, student_id, term, profile.semester)
    plan = planner.latest_plan(db, student_id, term)
    if plan is None:
        plan, _draft, analysis = planner.generate_plan(
            db,
            student_id,
            term,
            actor_id=None,
            use_llm=False,
            trigger=RevisionTrigger.MANUAL,
        )

    candidates = _candidates(db, analysis, plan, weight_scale)
    days = _study_days(today, week_start, settings)
    notes: list[str] = []

    previous = db.scalar(
        select(StudyPlan)
        .join(InterventionPlan, InterventionPlan.id == StudyPlan.plan_id)
        .where(
            StudyPlan.student_id == student_id,
            StudyPlan.week_start == week_start,
            InterventionPlan.classroom_id.is_(None),
        )
        .order_by(StudyPlan.revision_no.desc())
        .limit(1)
    )
    revision_no = (previous.revision_no + 1) if previous else 1

    sessions: list[SessionDraft] = []
    counts: list[int] = []
    if candidates and days:
        capacity = len(days) * settings.sessions_per_day
        wanted = max(1, round(settings.weekly_study_minutes / settings.session_minutes))
        total = min(max(wanted, len(candidates)), capacity)
        counts = _allocate(total, [candidate.weight for candidate in candidates])

        day_minutes = {day: 0 for day in days}
        for candidate, count in zip(candidates, counts):
            preferred = _preferred_days(count, days, candidate.rank - 1)
            for index in range(count):
                target_day = preferred[index] if index < len(preferred) else preferred[-1]
                if day_minutes.get(target_day, settings.max_minutes_per_day) + settings.session_minutes > settings.max_minutes_per_day:
                    target_day = next(
                        (
                            day
                            for day in sorted(days, key=lambda d: (day_minutes[d], abs(d - target_day), d))
                            if day_minutes[day] + settings.session_minutes <= settings.max_minutes_per_day
                        ),
                        None,
                    )
                if target_day is None:
                    notes.append(
                        f"{candidate.subject_name} lost a session: every study day is at the "
                        f"{settings.max_minutes_per_day}-minute limit."
                    )
                    continue
                day_minutes[target_day] += settings.session_minutes
                unit = (
                    candidate.units[(candidate.start_index + index) % len(candidate.units)]
                    if candidate.units
                    else None
                )
                sessions.append(
                    SessionDraft(
                        subject_id=candidate.subject.id,
                        subject_code=candidate.subject_code,
                        subject_name=candidate.subject_name,
                        topic_id=unit.id if unit else candidate.topic_id,
                        topic_title=unit.topic_title if unit else None,
                        unit_ref=str(unit.unit_no) if unit and unit.unit_no else None,
                        day_of_week=target_day,
                        minutes=settings.session_minutes,
                        activity=_activity(index, unit, candidate.subject_name),
                        focus_note=(
                            unit.topic_title
                            if unit
                            else f"Revision session {index + 1} for {candidate.subject_code}"
                        ),
                        priority_rank=candidate.rank,
                    )
                )
    else:
        notes.append(
            "No subjects have marks yet, so there is nothing to plan a week from. Import marks "
            "and the week builds itself."
        )

    sessions.sort(key=lambda session: (session.day_of_week, session.priority_rank))
    draft = WeekDraft(
        week_start=week_start,
        week_end=week_start + timedelta(days=6),
        revision_no=revision_no,
        sessions=sessions,
        basis=_basis(analysis, candidates, counts, sessions, settings, plan),
        notes=notes,
        plan_id=plan.id,
    )
    return draft, analysis, plan


# --------------------------------------------------------------------------- #
# Storing the week
# --------------------------------------------------------------------------- #
def generate_week(
    db: Session,
    student_id: uuid.UUID,
    term: str,
    week_start: date | None = None,
    *,
    actor_id: uuid.UUID | None = None,
    today: date | None = None,
    settings: Settings | None = None,
    weight_scale: dict[uuid.UUID, float] | None = None,
) -> tuple[StudyPlan, WeekDraft, StudentAnalysis]:
    settings = settings or get_settings()
    today = today or date.today()
    week_start = week_start_for(week_start or today)
    if week_start + timedelta(days=6) < today:
        raise ValueError("That week is already over")

    draft, analysis, plan = draft_week(
        db, student_id, term, week_start, today, settings, weight_scale
    )

    previous = db.scalar(
        select(StudyPlan)
        .join(InterventionPlan, InterventionPlan.id == StudyPlan.plan_id)
        .where(
            StudyPlan.student_id == student_id,
            StudyPlan.week_start == week_start,
            InterventionPlan.classroom_id.is_(None),
        )
        .order_by(StudyPlan.revision_no.desc())
        .limit(1)
    )
    if previous is not None:
        previous.status = StudyPlanStatus.ARCHIVED
        # Open tasks from the old revision are replaced by the new one. Anything
        # already checked off stays as history.
        legacy_plan_ids = select(InterventionPlan.id).where(InterventionPlan.classroom_id.is_(None))
        for task in db.scalars(
            select(StudyTask).where(
                StudyTask.student_id == student_id,
                StudyTask.plan_id.in_(legacy_plan_ids),
                StudyTask.task_date >= week_start,
                StudyTask.task_date <= week_start + timedelta(days=6),
                StudyTask.status == TaskStatus.PENDING,
            )
        ).all():
            db.delete(task)
        db.flush()

    study_plan = StudyPlan(
        plan_id=plan.id,
        student_id=student_id,
        week_start=week_start,
        week_end=week_start + timedelta(days=6),
        revision_no=draft.revision_no,
        status=StudyPlanStatus.ACTIVE,
    )
    db.add(study_plan)
    db.flush()

    for session in draft.sessions:
        item = StudyPlanItem(
            study_plan_id=study_plan.id,
            subject_id=session.subject_id,
            topic_id=session.topic_id,
            unit_ref=session.unit_ref,
            day_of_week=session.day_of_week,
            planned_minutes=session.minutes,
            focus_note=session.focus_note,
        )
        db.add(item)
        db.flush()
        db.add(
            StudyTask(
                plan_id=plan.id,
                study_plan_item_id=item.id,
                student_id=student_id,
                subject_id=session.subject_id,
                topic_id=session.topic_id,
                unit_ref=session.unit_ref,
                task_date=week_start + timedelta(days=session.day_of_week),
                activity=session.activity,
                estimated_minutes=session.minutes,
                status=TaskStatus.PENDING,
            )
        )
    db.commit()
    db.refresh(study_plan)
    return study_plan, draft, analysis


def generate_classroom_week(
    db: Session,
    classroom: Classroom,
    student_id: uuid.UUID,
    week_start: date | None = None,
    *,
    today: date | None = None,
    settings: Settings | None = None,
) -> StudyPlan:
    """Create a capped, classroom-owned topic/unit week from the latest plan version."""
    settings = settings or get_settings()
    today = today or date.today()
    week_start = week_start_for(week_start or today)
    week_end = week_start + timedelta(days=6)
    if week_end < today:
        raise ValueError("That week is already over")
    if db.get(ClassroomEnrollment, (classroom.id, student_id)) is None:
        raise ValueError("The student is not enrolled in this classroom")

    plan = db.scalar(
        select(InterventionPlan)
        .where(
            InterventionPlan.classroom_id == classroom.id,
            InterventionPlan.student_id == student_id,
        )
        .order_by(InterventionPlan.version.desc())
        .limit(1)
    )
    if plan is None:
        raise ValueError("Create an intervention plan before scheduling its study week")
    priorities = db.scalars(
        select(PlanPriority)
        .where(PlanPriority.plan_id == plan.id)
        .order_by(PlanPriority.priority_rank)
    ).all()
    subject = db.get(Subject, classroom.subject_id)
    if subject is None:
        raise ValueError("Classroom subject is unavailable")
    units = _units(db, subject.id)
    if not units:
        raise ValueError("There are no R23 syllabus units available for this classroom subject")

    # Specific unit/topic results take priority. Subject-only plans use the
    # syllabus order and state that no fine-grained weakness was evidenced.
    focuses: list[SyllabusTopic] = []
    for priority in priorities:
        focus = None
        if priority.focus_kind == "TOPIC" and priority.topic_id:
            candidate = db.get(SyllabusTopic, priority.topic_id)
            if candidate and candidate.subject_id == subject.id:
                focus = candidate
        if focus is None and priority.unit_ref:
            focus = next((unit for unit in units if str(unit.unit_no) == str(priority.unit_ref)), None)
        if focus is None and priority.focus_kind == "SUBJECT":
            focus = units[0]
        if focus and focus not in focuses:
            focuses.append(focus)
    if not focuses:
        focuses = units[:1]

    days = _study_days(today, week_start, settings)
    if not days:
        raise ValueError("There are no study days left in that week")
    session_minutes = min(settings.session_minutes, settings.weekly_study_minutes)
    wanted = max(1, settings.weekly_study_minutes // session_minutes)
    per_day = max(1, settings.max_minutes_per_day // session_minutes)
    session_count = min(wanted, len(days) * per_day)
    slots = [(day, slot) for slot in range(per_day) for day in days][:session_count]
    revision = db.scalar(
        select(StudyPlan.revision_no)
        .join(InterventionPlan, InterventionPlan.id == StudyPlan.plan_id)
        .where(
            StudyPlan.student_id == student_id,
            StudyPlan.week_start == week_start,
            InterventionPlan.classroom_id == classroom.id,
        )
        .order_by(StudyPlan.revision_no.desc())
        .limit(1)
    )
    revision_no = (revision or 0) + 1
    previous_plans = select(InterventionPlan.id).where(InterventionPlan.classroom_id == classroom.id)
    previous_weeks = db.scalars(
        select(StudyPlan).join(InterventionPlan, InterventionPlan.id == StudyPlan.plan_id).where(
            StudyPlan.student_id == student_id,
            StudyPlan.week_start == week_start,
            InterventionPlan.classroom_id == classroom.id,
            StudyPlan.status == StudyPlanStatus.ACTIVE,
        )
    ).all()
    for old_week in previous_weeks:
        old_week.status = StudyPlanStatus.ARCHIVED
    for task in db.scalars(
        select(StudyTask).where(
            StudyTask.student_id == student_id,
            StudyTask.plan_id.in_(previous_plans),
            StudyTask.task_date >= week_start,
            StudyTask.task_date <= week_end,
            StudyTask.status == TaskStatus.PENDING,
        )
    ).all():
        db.delete(task)
    db.flush()

    study_plan = StudyPlan(
        plan_id=plan.id,
        student_id=student_id,
        week_start=week_start,
        week_end=week_end,
        revision_no=revision_no,
        status=StudyPlanStatus.ACTIVE,
    )
    db.add(study_plan)
    db.flush()
    for index, (day_offset, _slot) in enumerate(slots):
        focus = focuses[index % len(focuses)]
        title = focus.topic_title
        unit_ref = str(focus.unit_no) if focus.unit_no else None
        unit_text = f"Unit {unit_ref}: " if unit_ref else ""
        action = (
            f"Review {unit_text}{title}, then solve two questions without notes"
            if index % 2 == 0 else
            f"Recall {unit_text}{title} from memory and correct it using the classroom material"
        )
        item = StudyPlanItem(
            study_plan_id=study_plan.id,
            subject_id=subject.id,
            topic_id=focus.id if focus.kind is TopicKind.TOPIC else None,
            unit_ref=unit_ref,
            day_of_week=day_offset,
            planned_minutes=session_minutes,
            focus_note=f"{unit_text}{title}",
        )
        db.add(item)
        db.flush()
        db.add(StudyTask(
            plan_id=plan.id,
            study_plan_item_id=item.id,
            student_id=student_id,
            subject_id=subject.id,
            topic_id=focus.id if focus.kind is TopicKind.TOPIC else None,
            unit_ref=unit_ref,
            task_date=week_start + timedelta(days=day_offset),
            activity=action,
            estimated_minutes=session_minutes,
            status=TaskStatus.PENDING,
        ))
    db.commit()
    db.refresh(study_plan)
    return study_plan


def latest_week(
    db: Session, student_id: uuid.UUID, week_start: date | None = None,
    classroom_id: uuid.UUID | None = None,
) -> StudyPlan | None:
    """The week to show when none is named: this week, then the next, then the last."""
    def scoped_query():
        base = select(StudyPlan).join(InterventionPlan, InterventionPlan.id == StudyPlan.plan_id)
        if classroom_id is not None:
            return base.where(InterventionPlan.classroom_id == classroom_id)
        return base.where(InterventionPlan.classroom_id.is_(None))

    if week_start is not None:
        week_start = week_start_for(week_start)
        return db.scalar(
            scoped_query()
            .where(StudyPlan.student_id == student_id, StudyPlan.week_start == week_start)
            .order_by(StudyPlan.revision_no.desc())
            .limit(1)
        )
    current = week_start_for(date.today())
    row = db.scalar(
        scoped_query()
        .where(StudyPlan.student_id == student_id, StudyPlan.week_start == current)
        .order_by(StudyPlan.revision_no.desc())
        .limit(1)
    )
    if row is not None:
        return row
    row = db.scalar(
        scoped_query()
        .where(StudyPlan.student_id == student_id, StudyPlan.week_start > current)
        .order_by(StudyPlan.week_start, StudyPlan.revision_no.desc())
        .limit(1)
    )
    if row is not None:
        return row
    return db.scalar(
        scoped_query()
        .where(StudyPlan.student_id == student_id)
        .order_by(StudyPlan.week_start.desc(), StudyPlan.revision_no.desc())
        .limit(1)
    )


def read_week(
    db: Session, student_id: uuid.UUID, week_start: date | None = None,
    classroom_id: uuid.UUID | None = None,
) -> dict | None:
    """One week as the screens need it: sessions per day, the tasks, the counts."""
    plan = latest_week(db, student_id, week_start, classroom_id)
    if plan is None:
        return None

    intervention = db.get(InterventionPlan, plan.plan_id)
    rows = db.execute(
        select(StudyPlanItem, Subject, SyllabusTopic)
        .join(Subject, Subject.id == StudyPlanItem.subject_id)
        .outerjoin(SyllabusTopic, SyllabusTopic.id == StudyPlanItem.topic_id)
        .where(StudyPlanItem.study_plan_id == plan.id)
        .order_by(StudyPlanItem.day_of_week)
    ).all()

    task_query = select(StudyTask, Subject).join(
        InterventionPlan, InterventionPlan.id == StudyTask.plan_id
    )
    if classroom_id is not None:
        task_query = task_query.outerjoin(
            StudyPlanItem, StudyPlanItem.id == StudyTask.study_plan_item_id
        ).where(
            InterventionPlan.classroom_id == classroom_id,
            (StudyPlanItem.study_plan_id == plan.id) | (StudyTask.status != TaskStatus.PENDING),
        )
    else:
        task_query = task_query.where(InterventionPlan.classroom_id.is_(None))
    tasks = db.execute(
        task_query
        .join(Subject, Subject.id == StudyTask.subject_id)
        .where(
            StudyTask.student_id == student_id,
            StudyTask.task_date >= plan.week_start,
            StudyTask.task_date <= plan.week_end,
        )
        .order_by(StudyTask.task_date, StudyTask.created_at)
    ).all()
    from app.services.study_tasks import task_rows

    serialized_tasks = task_rows(db, [task for task, _subject in tasks])
    task_map = {str(row["id"]): row for row in serialized_tasks}

    days = []
    for offset in range(7):
        day = plan.week_start + timedelta(days=offset)
        day_items = [
            {
                "subject_code": subject.subject_code,
                "subject": subject.subject_name,
                "topic": topic.topic_title if topic else None,
                "unit_ref": item.unit_ref,
                "minutes": item.planned_minutes,
                "focus_note": item.focus_note,
            }
            for item, subject, topic in rows
            if item.day_of_week == offset
        ]
        day_tasks = [
            task_map[str(task.id)]
            for task, _subject in tasks
            if task.task_date == day and str(task.id) in task_map
        ]
        days.append(
            {
                "date": day,
                "day_of_week": offset,
                "label": WEEKDAY_LABELS[offset],
                "planned_minutes": sum(item["minutes"] for item in day_items),
                "sessions": day_items,
                "tasks": day_tasks,
            }
        )

    by_subject: dict[str, dict] = {}
    for item, subject, _topic in rows:
        entry = by_subject.setdefault(
            subject.subject_code,
            {"subject_code": subject.subject_code, "subject": subject.subject_name, "sessions": 0, "minutes": 0},
        )
        entry["sessions"] += 1
        entry["minutes"] += item.planned_minutes

    counts = {"pending": 0, "done": 0, "missed": 0, "recovered": 0}
    for task, _subject in tasks:
        counts[task.status.value.lower()] = counts.get(task.status.value.lower(), 0) + 1

    return {
        "id": plan.id,
        "week_start": plan.week_start,
        "week_end": plan.week_end,
        "revision_no": plan.revision_no,
        "status": plan.status.value,
        "plan_id": plan.plan_id,
        "plan_version": intervention.version if intervention else None,
        "basis": (
            f"{len(by_subject)} subject{'s' if len(by_subject) != 1 else ''} · "
            f"{len(rows)} sessions · {sum(item.planned_minutes for item, _s, _t in rows)} minutes · "
            f"written from plan version {intervention.version if intervention else '-'}"
        ),
        "total_minutes": sum(item.planned_minutes for item, _s, _t in rows),
        "sessions": len(rows),
        "days": days,
        "by_subject": list(by_subject.values()),
        "counts": counts,
    }


def _task_dict(task: StudyTask, subject: Subject | None, topic: SyllabusTopic | None = None) -> dict:
    return {
        "id": task.id,
        "subject_code": subject.subject_code if subject else "",
        "subject": subject.subject_name if subject else "",
        "topic": topic.topic_title if topic else None,
        "unit_ref": task.unit_ref,
        "activity": task.activity,
        "estimated_minutes": task.estimated_minutes,
        "status": task.status.value,
        "difficulty": task.difficulty.value if task.difficulty else None,
        "task_date": task.task_date,
        "completed_at": task.completed_at,
        "check_in_note": task.check_in_note,
        "rescheduled_from": task.rescheduled_from_date,
    }


def task_dict(db: Session, task: StudyTask) -> dict:
    subject = db.get(Subject, task.subject_id)
    return _task_dict(task, subject)
