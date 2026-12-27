"""Module 7 - the student's target, and the gap between it and the evidence.

A target is a number the student owns. The gap is arithmetic on the marks that
are already in the database: how far the credit-weighted average sits from the
target, how many credit-weighted points that is, and which subjects have room
to produce them. Nothing here estimates a mark or promises a grade.

Two things are deliberately separate:

* `current_percent` is the credit-weighted average of the subject totals, the
  same number the analysis service uses, so the two screens never disagree;
* `current_gpa` is derived from the grade bands the assessment service already
  applies (O=10, A+=9, A=8, B+=7, B=6, C=5, F=0), weighted by credits.

Attendance below the college rule is reported as a blocker rather than as a
route to marks: a student who cannot sit the paper does not have marks to gain.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import StudentProfile, StudentTarget
from app.services.analysis import StudentAnalysis, analyse_student
from app.services.assessment import grade_for

GRADE_POINTS = {"O": 10.0, "A+": 9.0, "A": 8.0, "B+": 7.0, "B": 6.0, "C": 5.0, "F": 0.0}


@dataclass
class GapRoute:
    """One subject and how much of the gap it could close on its own."""

    subject_code: str
    subject_name: str
    credits: float
    percent: float
    room_points: float  # credit-weighted points still available in this subject
    points_needed_alone: float  # percentage points needed in this subject alone
    attendance_blocked: bool


@dataclass
class GapAnalysis:
    term: str
    target_percentage: float
    target_gpa: float | None
    note: str | None
    is_explicit: bool
    default_target_percent: float
    current_percent: float | None
    current_gpa: float | None
    gap_points: float | None
    credits: float
    weighted_points_needed: float | None
    weighted_room: float | None
    grade_now: str | None
    grade_at_target: str | None
    single_subject_enough: bool
    routes: list[GapRoute] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    statement: str = ""


def stored_target(db: Session, student_id: uuid.UUID, term: str) -> StudentTarget | None:
    return db.scalar(
        select(StudentTarget).where(
            StudentTarget.student_id == student_id, StudentTarget.term == term
        )
    )


def set_target(
    db: Session,
    student_id: uuid.UUID,
    term: str,
    target_percentage: float,
    target_gpa: float | None = None,
    note: str | None = None,
) -> StudentTarget:
    """Create or replace the target for one student and term."""
    profile = db.get(StudentProfile, student_id)
    if profile is None:
        raise ValueError("Student profile not found")

    row = stored_target(db, student_id, term)
    if row is None:
        row = StudentTarget(student_id=student_id, term=term)
        db.add(row)
    row.target_percentage = Decimal(str(round(target_percentage, 2)))
    row.target_gpa = Decimal(str(round(target_gpa, 2))) if target_gpa is not None else None
    row.note = (note or "").strip() or None
    db.commit()
    db.refresh(row)
    return row


def current_gpa(analysis: StudentAnalysis) -> float | None:
    scored = [subject for subject in analysis.subjects if subject.has_data]
    if not scored:
        return None
    credit_total = sum(subject.credits or 1.0 for subject in scored)
    if not credit_total:
        return None
    points = sum(
        GRADE_POINTS.get(subject.grade, 0.0) * (subject.credits or 1.0) for subject in scored
    )
    return round(points / credit_total, 2)


def gap_analysis(
    db: Session, student_id: uuid.UUID, term: str, semester: int | None = None
) -> GapAnalysis:
    settings = get_settings()
    profile = db.get(StudentProfile, student_id)
    if profile is None:
        raise ValueError("Student profile not found")
    semester = semester if semester is not None else profile.semester
    analysis = analyse_student(db, student_id, term, semester)
    row = stored_target(db, student_id, term)

    target = float(row.target_percentage) if row else settings.default_target_percent
    target_gpa = float(row.target_gpa) if row and row.target_gpa is not None else None
    current = analysis.credit_weighted_percent
    gpa = current_gpa(analysis)

    scored = [subject for subject in analysis.subjects if subject.has_data]
    credits = round(sum(subject.credits or 1.0 for subject in scored), 2)

    routes: list[GapRoute] = []
    blockers: list[str] = []
    gap_points = None
    needed = None
    room_total = None
    single_enough = False

    if current is None or not scored:
        statement = (
            "No marks are on record for this term yet, so the gap cannot be measured. "
            "Set the target now; it is measured as soon as marks are imported."
        )
    else:
        gap_points = round(max(0.0, target - current), 2)
        needed = round(gap_points * credits, 2)
        room_total = round(
            sum((100.0 - subject.percent) * (subject.credits or 1.0) for subject in scored), 2
        )
        floor = settings.attendance_floor_percent
        for subject in sorted(
            scored, key=lambda item: (100.0 - item.percent) * (item.credits or 1.0), reverse=True
        ):
            credit = subject.credits or 1.0
            room = round((100.0 - subject.percent) * credit, 2)
            blocked = (
                subject.attendance_percent is not None and subject.attendance_percent < floor
            )
            routes.append(
                GapRoute(
                    subject_code=subject.subject_code,
                    subject_name=subject.subject_name,
                    credits=credit,
                    percent=subject.percent,
                    room_points=room,
                    points_needed_alone=round(needed / credit, 1) if needed else 0.0,
                    attendance_blocked=blocked,
                )
            )
        single_enough = any(route.room_points >= (needed or 0) for route in routes)

        for subject in analysis.attendance_risk_subjects:
            line = (
                f"{subject.subject_name} attendance is {subject.attendance_percent:.0f}%, "
                f"under the {floor:.0f}% rule"
            )
            if subject.attendance_short_by:
                line += f" ({subject.attendance_short_by} classes short)"
            blockers.append(line + ". Attendance comes before marks.")

        if gap_points == 0:
            statement = (
                f"The credit-weighted average of {current:.1f}% already meets the target of "
                f"{target:.0f}%, with {current - target:.1f} points to spare. The plan protects "
                "the weakest subject instead of adding load."
            )
        else:
            statement = (
                f"The credit-weighted average is {current:.1f}% against a target of {target:.0f}%, "
                f"so {gap_points:.1f} points are missing. That is {needed:.1f} "
                f"credit-weighted points across {credits:.0f} credits, and {room_total:.1f} points of "
                "room is left in the subjects on record."
            )
            if single_enough:
                best = routes[0]
                statement += (
                    f" One subject could close it alone: {best.subject_name} needs "
                    f"{best.points_needed_alone:.1f} more percentage points and has "
                    f"{best.room_points:.1f} points of room."
                )
            else:
                best = routes[0]
                statement += (
                    f" No single subject can close it on its own: the best case, {best.subject_name}, "
                    f"would need {best.points_needed_alone:.1f} more percentage points and only "
                    f"{100.0 - best.percent:.1f} are available, so the week spreads the work."
                )

    return GapAnalysis(
        term=term,
        target_percentage=target,
        target_gpa=target_gpa,
        note=row.note if row else None,
        is_explicit=row is not None,
        default_target_percent=settings.default_target_percent,
        current_percent=current,
        current_gpa=gpa,
        gap_points=gap_points,
        credits=credits,
        weighted_points_needed=needed,
        weighted_room=room_total,
        grade_now=grade_for(current) if current is not None else None,
        grade_at_target=grade_for(target),
        single_subject_enough=single_enough,
        routes=routes,
        blockers=blockers,
        statement=statement,
    )
