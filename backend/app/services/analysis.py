"""Module 5 - student performance analysis and attention detection.

The service turns stored marks and attendance into three things:

1. a per-subject analysis: percentage, grade, band, trend, a risk score and the
   list of signals that produced it;
2. a student-level attention level with the evidence written out in sentences;
3. persisted rows (`performance_snapshots`, `student_attention`) so a dashboard
   read never recomputes anything.

Everything here is arithmetic on numbers that were imported. No model is
involved, so the same marks always produce the same verdict, and every verdict
can be traced back to a component mark or an attendance register.

Policy numbers (attendance floor, pass mark, default target) come from settings,
so changing the college rule is an environment change, not a code change.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from math import ceil

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AttentionLevel, PerformanceBand, PerformanceSnapshot, StudentAttention, StudentProfile,
    StudentTarget, Subject, SyllabusTopic, TopicKind, Trend,
)
from app.services.assessment import CourseAssessment, course_assessments

# Risk bands. A subject is only worth an intervention above SUBJECT_RISK_FLOOR.
CRITICAL_RISK = 55.0
WATCH_RISK = 28.0
SUBJECT_RISK_FLOOR = 35.0

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


# --------------------------------------------------------------------------- #
# Value objects
# --------------------------------------------------------------------------- #
@dataclass
class Signal:
    """One fact from the data that moved the risk score, with its weight."""

    code: str
    severity: str
    detail: str
    points: float = 0.0


@dataclass
class SubjectAnalysis:
    subject_id: uuid.UUID
    subject_code: str
    subject_name: str
    course_type: str
    credits: float
    semester: int
    percent: float
    grade: str
    is_pass: bool
    band: str
    trend: str
    risk: float
    cie_percent: float
    see_percent: float
    attendance_percent: float | None
    attendance_short_by: int | None
    missing_components: list[str]
    signals: list[Signal]
    reasons: list[str]
    next_step: str | None
    has_data: bool
    topic_id: uuid.UUID | None = None
    topic: str | None = None
    units: list[str] = field(default_factory=list)

    @property
    def ranked_signals(self) -> list[Signal]:
        return sorted(self.signals, key=lambda signal: (SEVERITY_ORDER[signal.severity], -signal.points))


@dataclass
class StudentAnalysis:
    student_id: uuid.UUID
    full_name: str
    roll_number: str
    term: str
    semester: int
    target_percentage: float
    average_percent: float | None
    credit_weighted_percent: float | None
    attendance_percent: float | None
    risk: float
    score: float
    level: str
    reasons: list[str]
    subjects: list[SubjectAnalysis]
    coverage: dict
    computed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def scored_subjects(self) -> list[SubjectAnalysis]:
        return [subject for subject in self.subjects if subject.has_data]

    @property
    def failing_subjects(self) -> list[SubjectAnalysis]:
        return [subject for subject in self.scored_subjects if not subject.is_pass]

    @property
    def attendance_risk_subjects(self) -> list[SubjectAnalysis]:
        floor = get_settings().attendance_floor_percent
        return [
            subject
            for subject in self.scored_subjects
            if subject.attendance_percent is not None and subject.attendance_percent < floor
        ]

    @property
    def priorities(self) -> list[SubjectAnalysis]:
        """Subjects worth acting on now, worst first.

        Above the risk floor they are all listed. Below it, a student who is still
        flagged (average well under target, or a subject only just passing) gets the
        single weakest subject rather than an empty plan, so the level and the plan
        never contradict each other.
        """
        ranked = sorted(self.scored_subjects, key=lambda subject: subject.risk, reverse=True)
        chosen = [subject for subject in ranked if subject.risk >= SUBJECT_RISK_FLOOR]
        if not chosen and ranked and self.level != AttentionLevel.OK.value:
            chosen = ranked[:1]
        return chosen[:3]


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
def _round(value: float, places: int = 1) -> float:
    return float(round(value, places))


def _attendance_short_by(attended: int, conducted: int, floor: float) -> int | None:
    """How many classes in a row it takes to reach the attendance floor."""
    if conducted <= 0:
        return None
    if attended / conducted * 100 >= floor:
        return 0
    target = floor / 100
    need = (target * conducted - attended) / (1 - target)
    return max(1, ceil(need))


def _band(percent: float) -> PerformanceBand:
    if percent >= 75:
        return PerformanceBand.STRONG
    if percent >= 50:
        return PerformanceBand.AVERAGE
    return PerformanceBand.WEAK


def _trend(result: CourseAssessment, delta: float) -> Trend:
    """Mid 2 against mid 1 is the earliest honest signal of a direction."""
    mids = [
        line.percent
        for line in result.components
        if line.percent is not None and line.aggregation_group
    ]
    if len(mids) >= 2:
        change = mids[-1] - mids[0]
        if change >= delta:
            return Trend.IMPROVING
        if change <= -delta:
            return Trend.DECLINING
    return Trend.STABLE


def _topic_for(
    db: Session, subject_id: uuid.UUID, prefer_last: bool = False
) -> tuple[uuid.UUID | None, str | None]:
    """A syllabus unit to point the student at.

    AXIOM does not track how far the class has reached unit by unit, so this is a
    heuristic with a stated rule: take the units nobody has marked as covered yet,
    skip the opening unit (it is usually prerequisite revision), and if the weak
    part is the semester end paper take the last unit instead of the next one.
    """
    topics = list(
        db.scalars(
            select(SyllabusTopic)
            .where(SyllabusTopic.subject_id == subject_id, SyllabusTopic.kind == TopicKind.UNIT)
            .order_by(SyllabusTopic.unit_no, SyllabusTopic.position)
        ).all()
    )
    if not topics:
        return None, None
    pending = [topic for topic in topics if topic.coverage_status.value == "NOT_STARTED"]
    pool = pending or topics
    if prefer_last:
        chosen = pool[-1]
    elif len(pool) > 1:
        chosen = pool[1]
    else:
        chosen = pool[0]
    return chosen.id, chosen.topic_title


def _units_for(db: Session, subject_id: uuid.UUID, limit: int = 5) -> list[str]:
    rows = db.scalars(
        select(SyllabusTopic.topic_title)
        .where(SyllabusTopic.subject_id == subject_id, SyllabusTopic.kind == TopicKind.UNIT)
        .order_by(SyllabusTopic.unit_no, SyllabusTopic.position)
        .limit(limit)
    ).all()
    return list(rows)


def target_for(db: Session, student_id: uuid.UUID, term: str) -> float:
    row = db.scalar(
        select(StudentTarget).where(
            StudentTarget.student_id == student_id, StudentTarget.term == term
        )
    )
    return float(row.target_percentage) if row else get_settings().default_target_percent


# --------------------------------------------------------------------------- #
# Per-subject analysis
# --------------------------------------------------------------------------- #
def analyse_subject(
    db: Session,
    result: CourseAssessment,
    student_id: uuid.UUID,
    term: str,
    rules=None,
) -> SubjectAnalysis:
    settings = rules or get_settings()
    floor = settings.attendance_floor_percent
    signals: list[Signal] = []
    reasons: list[str] = []

    trend = _trend(result, 8.0)
    band = _band(result.percent)
    missing = [line.name for line in result.components if not line.recorded]

    # Academic risk: how far the subject total sits from a clean pass.
    risk = max(0.0, (100.0 - result.percent) * 0.55)

    if not result.is_pass:
        risk += 18.0
        signals.append(
            Signal(
                "below_pass",
                "high",
                f"Total {result.percent:.0f}% is below the {result.min_total_percent:.0f}% pass mark",
                18.0,
            )
        )
    if result.cie_max and not result.cie_ok:
        risk += 10.0
        signals.append(
            Signal(
                "internal_short",
                "high",
                f"Internals at {result.cie_percent:.0f}% are below the {result.min_cie_percent:.0f}% requirement",
                10.0,
            )
        )
    if result.see_max and not result.see_ok:
        risk += 12.0
        signals.append(
            Signal(
                "semester_end_short",
                "high",
                f"Semester end paper at {result.see_percent:.0f}% is below the {result.min_see_percent:.0f}% requirement",
                12.0,
            )
        )
    if trend is Trend.DECLINING:
        risk += 8.0
        signals.append(Signal("mid_declining", "medium", "The second mid-term is well down on the first", 8.0))
    elif trend is Trend.IMPROVING:
        risk -= 4.0
        signals.append(Signal("mid_improving", "low", "The second mid-term is well up on the first", -4.0))

    short_by = None
    if result.attendance_percent is not None:
        if result.attendance_percent < floor:
            risk += min(25.0, (floor - result.attendance_percent) / floor * 100 * 0.25)
            row = _attendance_row(db, student_id, result.subject_id, term)
            if row is not None:
                short_by = _attendance_short_by(row.attended_classes, row.conducted_classes, floor)
            detail = f"Attendance {result.attendance_percent:.0f}% is under the {floor:.0f}% rule"
            if short_by:
                detail += f", {short_by} classes short"
            signals.append(Signal("attendance_below_floor", "high", detail, 12.0))
    if missing:
        risk += min(12.0, 4.0 * len(missing))
        signals.append(
            Signal(
                "component_missing",
                "medium",
                "No marks entered for " + ", ".join(missing),
                min(12.0, 4.0 * len(missing)),
            )
        )
    if result.has_data and result.is_pass and result.percent < 55:
        signals.append(
            Signal("narrow_margin", "low", f"Passing with only {result.percent:.0f}%", 2.0)
        )
        risk += 2.0

    risk = _round(max(0.0, min(100.0, risk)))

    # Evidence lines, the ones stored on the snapshot.
    recorded = [
        f"{line.name} {line.marks:.0f}/{line.max_marks:.0f}"
        for line in result.components
        if line.recorded
    ]
    if recorded:
        reasons.append(", ".join(recorded))
    reasons.append(
        f"Internal {result.cie_marks:.0f}/{result.cie_max:.0f}"
        f" ({result.cie_percent:.0f}%), semester end {result.see_marks:.0f}/{result.see_max:.0f}"
        f" ({result.see_percent:.0f}%)"
    )
    if result.attendance_percent is not None:
        line = f"Attendance {result.attendance_percent:.0f}%"
        if short_by:
            line += f", {short_by} classes short of {floor:.0f}%"
        reasons.append(line)
    if missing:
        reasons.append("Not entered: " + ", ".join(missing))

    return SubjectAnalysis(
        subject_id=result.subject_id,
        subject_code=result.subject_code,
        subject_name=result.subject_name,
        course_type=result.course_type,
        credits=result.credits or 0.0,
        semester=result.semester,
        percent=result.percent,
        grade=result.grade,
        is_pass=result.is_pass,
        band=band.value,
        trend=trend.value,
        risk=risk,
        cie_percent=result.cie_percent,
        see_percent=result.see_percent,
        attendance_percent=result.attendance_percent,
        attendance_short_by=short_by,
        missing_components=missing,
        signals=signals,
        reasons=reasons,
        next_step=_next_step(result, trend, short_by, floor),
        has_data=result.has_data,
    )


def _attendance_row(db: Session, student_id: uuid.UUID, subject_id: uuid.UUID, term: str):
    from app.models import AttendanceRecord  # local import keeps the module cycle-free

    return db.scalar(
        select(AttendanceRecord).where(
            AttendanceRecord.student_id == student_id,
            AttendanceRecord.subject_id == subject_id,
            AttendanceRecord.term == term,
        )
    )


def _next_step(result: CourseAssessment, trend: Trend, short_by: int | None, floor: float) -> str | None:
    """One sentence a student can act on, chosen by the most urgent signal."""
    if short_by:
        return f"Attend the next {short_by} classes to get back above {floor:.0f}% attendance."
    if result.see_max and not result.see_ok:
        return "Work through previous-year end semester papers before the next internal."
    if not result.is_pass:
        return f"Recover {max(0, result.min_total_percent - result.percent):.0f} points to reach the pass mark."
    if trend is Trend.DECLINING:
        return "Redo the second mid-term paper and list the questions that cost marks."
    if result.has_data and result.percent < 60:
        return "Hold this subject at its current level with one revision session a week."
    return None


# --------------------------------------------------------------------------- #
# Student-level analysis
# --------------------------------------------------------------------------- #
def analyse_student(
    db: Session, student_id: uuid.UUID, term: str, semester: int | None = None
) -> StudentAnalysis:
    settings = get_settings()
    profile = db.get(StudentProfile, student_id)
    if profile is None:
        raise ValueError("Student profile not found")
    semester = semester if semester is not None else profile.semester
    target = target_for(db, student_id, term)

    results = course_assessments(db, student_id, term, semester)
    subjects = [analyse_subject(db, result, student_id, term, settings) for result in results]
    for subject in subjects:
        if subject.has_data and subject.risk >= SUBJECT_RISK_FLOOR:
            codes = {signal.code for signal in subject.signals}
            subject.topic_id, subject.topic = _topic_for(
                db, subject.subject_id, prefer_last="semester_end_short" in codes
            )
            subject.units = _units_for(db, subject.subject_id)

    scored = [subject for subject in subjects if subject.has_data]
    with_marks = len(scored)
    with_attendance = len([subject for subject in scored if subject.attendance_percent is not None])

    if scored:
        average = sum(subject.percent for subject in scored) / len(scored)
        credit_total = sum(subject.credits for subject in scored) or float(len(scored))
        weighted = sum(subject.percent * (subject.credits or 1.0) for subject in scored) / credit_total
    else:
        average = None
        weighted = None

    attendance_values = [subject.attendance_percent for subject in scored if subject.attendance_percent is not None]
    average_attendance = sum(attendance_values) / len(attendance_values) if attendance_values else None

    failing = [subject for subject in scored if not subject.is_pass]
    below_floor = [
        subject
        for subject in scored
        if subject.attendance_percent is not None and subject.attendance_percent < settings.attendance_floor_percent
    ]

    # Student risk is the credit-weighted average of subject risk, plus a penalty
    # for each extra failing subject. One bad subject out of eight is a problem;
    # four out of eight is a different problem.
    if scored:
        credit_total = sum(subject.credits for subject in scored) or float(len(scored))
        risk = sum(subject.risk * (subject.credits or 1.0) for subject in scored) / credit_total
        risk += min(16.0, 4.0 * max(0, len(failing) - 1))
        if average is not None and average < target - 10:
            risk += 6.0
    else:
        risk = 0.0
    risk = _round(max(0.0, min(100.0, risk)))

    if not scored:
        level = AttentionLevel.OK
    elif risk >= CRITICAL_RISK or any(subject.percent < 35 for subject in scored) or (
        average_attendance is not None and average_attendance < 65
    ):
        level = AttentionLevel.CRITICAL
    elif risk >= WATCH_RISK or failing or below_floor or (average is not None and average < target - 10):
        level = AttentionLevel.WATCH
    else:
        level = AttentionLevel.OK

    reasons: list[str] = []
    if not scored:
        reasons.append("No marks recorded yet for this term, so there is nothing to judge.")
    else:
        if failing:
            worst = sorted(failing, key=lambda subject: subject.percent)[:3]
            reasons.append(
                "Below the pass mark in "
                + str(len(failing))
                + (" subject: " if len(failing) == 1 else " subjects: ")
                + ", ".join(f"{subject.subject_name} ({subject.percent:.0f}%)" for subject in worst)
            )
        if below_floor:
            worst = sorted(below_floor, key=lambda subject: subject.attendance_percent or 0)[:3]
            reasons.append(
                f"Attendance under {settings.attendance_floor_percent:.0f}% in "
                + ", ".join(
                    f"{subject.subject_name} ({subject.attendance_percent:.0f}%)" for subject in worst
                )
            )
        if average is not None:
            reasons.append(
                f"Average across {len(scored)} subjects is {average:.0f}% against a target of {target:.0f}%"
            )
        declining = [subject for subject in scored if subject.trend == Trend.DECLINING.value]
        if declining:
            reasons.append(
                "Mid-term marks fell in " + ", ".join(subject.subject_name for subject in declining[:3])
            )
        missing = [subject for subject in scored if subject.missing_components]
        if missing:
            reasons.append(
                "Marks still missing in " + ", ".join(subject.subject_name for subject in missing[:3])
            )
        if not failing and not below_floor and level is AttentionLevel.OK:
            reasons.append("No subject below the pass mark and attendance above the college rule")

    from app.models import User  # local import keeps the module cycle-free

    user = db.get(User, student_id)
    return StudentAnalysis(
        student_id=student_id,
        full_name=user.full_name if user else profile.roll_number,
        roll_number=profile.roll_number,
        term=term,
        semester=semester,
        target_percentage=target,
        average_percent=_round(average) if average is not None else None,
        credit_weighted_percent=_round(weighted) if weighted is not None else None,
        attendance_percent=_round(average_attendance) if average_attendance is not None else None,
        risk=risk,
        score=_round(100.0 - risk),
        level=level.value,
        reasons=reasons,
        subjects=subjects,
        coverage={
            "subjects": len(subjects),
            "with_marks": with_marks,
            "with_attendance": with_attendance,
            "failing": len(failing),
            "attendance_below_floor": len(below_floor),
        },
    )


# --------------------------------------------------------------------------- #
# Persistence
# --------------------------------------------------------------------------- #
def recompute_student(
    db: Session, student_id: uuid.UUID, term: str, semester: int | None = None
) -> dict:
    """Refresh the stored snapshot rows for one student, then the attention flag."""
    analysis = analyse_student(db, student_id, term, semester)
    now = analysis.computed_at
    stored = 0

    for subject in analysis.subjects:
        if not subject.has_data:
            continue
        snapshot = db.scalar(
            select(PerformanceSnapshot).where(
                PerformanceSnapshot.student_id == student_id,
                PerformanceSnapshot.subject_id == subject.subject_id,
                PerformanceSnapshot.term == term,
            )
        )
        if snapshot is None:
            snapshot = PerformanceSnapshot(
                student_id=student_id, subject_id=subject.subject_id, term=term
            )
            db.add(snapshot)
        snapshot.marks_percent = Decimal(str(subject.percent))
        snapshot.attendance_percent = (
            Decimal(str(subject.attendance_percent)) if subject.attendance_percent is not None else None
        )
        snapshot.trend = Trend(subject.trend)
        snapshot.band = PerformanceBand(subject.band)
        snapshot.reasons = subject.reasons
        snapshot.computed_at = now
        stored += 1

    attention = db.scalar(
        select(StudentAttention).where(
            StudentAttention.student_id == student_id, StudentAttention.term == term
        )
    )
    if attention is None:
        attention = StudentAttention(student_id=student_id, term=term)
        db.add(attention)
    attention.level = AttentionLevel(analysis.level)
    attention.score = Decimal(str(analysis.score))
    attention.reasons = analysis.reasons
    attention.computed_at = now

    return {
        "snapshots": stored,
        "level": analysis.level,
        "score": analysis.score,
        "risk": analysis.risk,
    }


def recompute_for_students(db: Session, student_ids: list[uuid.UUID], term: str) -> dict:
    total = 0
    for student_id in student_ids:
        profile = db.get(StudentProfile, student_id)
        semester = profile.semester if profile else None
        summary = recompute_student(db, student_id, term, semester)
        total += summary["snapshots"]
    db.commit()
    return {"students": len(student_ids), "snapshots": total}


def recompute_term(db: Session, term: str) -> dict:
    """Every student in one pass. Used after a bulk import or from the faculty screen."""
    student_ids = list(db.scalars(select(StudentProfile.user_id)).all())
    return recompute_for_students(db, student_ids, term)
