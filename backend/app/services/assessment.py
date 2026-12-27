"""Turn stored component marks into CIE, SEE, total, grade and pass status.

Every weight comes from the assessment scheme rows, so a change to the pattern is
a data change. Nothing here knows a course code or a fixed mark split.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AcademicRecord, AssessmentComponent, AssessmentScheme, AttendanceRecord, ComponentCategory,
    StudentProfile, Subject,
)

GRADE_BANDS = (
    (Decimal("90"), "O"),
    (Decimal("80"), "A+"),
    (Decimal("70"), "A"),
    (Decimal("60"), "B+"),
    (Decimal("50"), "B"),
    (Decimal("40"), "C"),
)


def grade_for(percent: Decimal | float | None) -> str:
    if percent is None:
        return "-"
    value = Decimal(str(percent))
    for floor, grade in GRADE_BANDS:
        if value >= floor:
            return grade
    return "F"


@dataclass
class ComponentLine:
    code: str
    name: str
    assessment_type: str
    category: str
    max_marks: float
    weight: float
    aggregation_group: str | None
    marks: float | None
    recorded: bool
    contribution: float
    percent: float | None


@dataclass
class CourseAssessment:
    subject_id: uuid.UUID
    subject_code: str
    subject_name: str
    course_type: str
    credits: float | None
    semester: int
    cie_marks: float
    cie_max: float
    cie_percent: float
    cie_ok: bool
    see_marks: float
    see_max: float
    see_percent: float
    see_ok: bool
    min_cie_percent: float
    min_see_percent: float
    min_total_percent: float
    total_marks: float
    total_max: float
    percent: float
    grade: str
    is_pass: bool
    remarks: list[str] = field(default_factory=list)
    attendance_percent: float | None = None
    components: list[ComponentLine] = field(default_factory=list)
    has_data: bool = False


def scheme_for(db: Session, course_type, regulation: str = "R23") -> AssessmentScheme | None:
    return db.scalar(
        select(AssessmentScheme).where(
            AssessmentScheme.regulation == regulation,
            AssessmentScheme.course_type == course_type,
            AssessmentScheme.is_active.is_(True),
        )
    )


def _weight_share(component: AssessmentComponent, group_size: int) -> float:
    weight = float(component.weight)
    if component.aggregation_group and group_size > 1:
        return weight / group_size
    return weight


def compute_course(
    db: Session,
    student_id: uuid.UUID,
    subject: Subject,
    term: str,
    scheme: AssessmentScheme | None = None,
    records: dict[str, AcademicRecord] | None = None,
    attendance: AttendanceRecord | None = None,
) -> CourseAssessment:
    scheme = scheme or scheme_for(db, subject.course_type, subject.regulation)
    if records is None:
        rows = db.scalars(
            select(AcademicRecord).where(
                AcademicRecord.student_id == student_id,
                AcademicRecord.subject_id == subject.id,
                AcademicRecord.term == term,
            )
        ).all()
        records = {row.assessment_type.value: row for row in rows}

    if attendance is None:
        attendance = db.scalar(
            select(AttendanceRecord).where(
                AttendanceRecord.student_id == student_id,
                AttendanceRecord.subject_id == subject.id,
                AttendanceRecord.term == term,
            )
        )

    components = list(scheme.components) if scheme else []
    group_sizes: dict[str, int] = {}
    for component in components:
        if component.aggregation_group:
            group_sizes[component.aggregation_group] = group_sizes.get(component.aggregation_group, 0) + 1

    lines: list[ComponentLine] = []
    cie = Decimal("0")
    see = Decimal("0")
    cie_max = Decimal(str(scheme.cie_max)) if scheme else Decimal("0")
    see_max = Decimal(str(scheme.see_max)) if scheme else Decimal("0")
    any_data = False

    for component in components:
        record = records.get(component.assessment_type.value)
        marks = Decimal(str(record.marks)) if record is not None and record.marks is not None else None
        max_marks = Decimal(str(component.max_marks))
        if marks is not None:
            any_data = True
            marks = min(marks, max_marks)
        share = Decimal(str(round(_weight_share(component, group_sizes.get(component.aggregation_group or "", 1)), 4)))
        contribution = (marks / max_marks) * share if marks is not None else Decimal("0")
        if component.category == ComponentCategory.CIE:
            cie += contribution
        else:
            see += contribution
        lines.append(
            ComponentLine(
                code=component.code,
                name=component.name,
                assessment_type=component.assessment_type.value,
                category=component.category.value,
                max_marks=float(max_marks),
                weight=float(component.weight),
                aggregation_group=component.aggregation_group,
                marks=float(marks) if marks is not None else None,
                recorded=marks is not None,
                contribution=float(round(contribution, 2)),
                percent=float(round(marks / max_marks * 100, 2)) if marks is not None else None,
            )
        )

    total_max = cie_max + see_max
    total = cie + see
    percent = (total / total_max * Decimal("100")) if total_max else Decimal("0")

    attendance_percent = None
    if attendance is not None and attendance.conducted_classes:
        attendance_percent = round(
            attendance.attended_classes / attendance.conducted_classes * 100, 2
        )
    else:
        for record in records.values():
            if record.attendance_percent is not None:
                attendance_percent = float(record.attendance_percent)
                break

    remarks: list[str] = []
    min_cie = Decimal(str(scheme.min_cie_percent)) if scheme else Decimal("35")
    min_see = Decimal(str(scheme.min_see_percent)) if scheme else Decimal("35")
    min_total = Decimal(str(scheme.min_total_percent)) if scheme else Decimal("40")
    cie_ok = cie_max == 0 or cie >= cie_max * min_cie / Decimal("100")
    see_ok = see_max == 0 or see >= see_max * min_see / Decimal("100")
    total_ok = percent >= min_total
    if not cie_ok:
        remarks.append(
            f"Internal marks {float(cie):.0f}/{float(cie_max):.0f} are below the {float(min_cie):.0f}% requirement"
        )
    if not see_ok:
        remarks.append(
            f"End semester {float(see):.0f}/{float(see_max):.0f} is below the {float(min_see):.0f}% requirement"
        )
    if not total_ok:
        remarks.append(f"Total {float(percent):.0f}% is below the {float(min_total):.0f}% pass mark")

    return CourseAssessment(
        subject_id=subject.id,
        subject_code=subject.subject_code,
        subject_name=subject.subject_name,
        course_type=subject.course_type.value,
        credits=float(subject.credits) if subject.credits is not None else None,
        semester=subject.semester,
        cie_marks=float(round(cie, 2)),
        cie_max=float(cie_max),
        cie_percent=float(round(cie / cie_max * Decimal("100"), 2)) if cie_max else 0.0,
        cie_ok=cie_ok,
        see_marks=float(round(see, 2)),
        see_max=float(see_max),
        see_percent=float(round(see / see_max * Decimal("100"), 2)) if see_max else 0.0,
        see_ok=see_ok,
        min_cie_percent=float(min_cie),
        min_see_percent=float(min_see),
        min_total_percent=float(min_total),
        total_marks=float(round(total, 2)),
        total_max=float(total_max),
        percent=float(round(percent, 2)),
        grade=grade_for(percent),
        is_pass=cie_ok and see_ok and total_ok,
        remarks=remarks,
        attendance_percent=attendance_percent,
        components=lines,
        has_data=any_data,
    )


def course_assessments(
    db: Session, student_id: uuid.UUID, term: str, semester: int | None = None
) -> list[CourseAssessment]:
    profile = db.get(StudentProfile, student_id)
    if profile is None:
        return []
    query = select(Subject).where(Subject.programme_id == profile.programme_id).order_by(Subject.semester, Subject.subject_code)
    if semester is not None:
        query = query.where(Subject.semester == semester)
    subjects = list(db.scalars(query).all())
    # An elective is a menu of options: show only the ones the student actually takes.
    taken = set(
        db.scalars(
            select(AcademicRecord.subject_id).where(
                AcademicRecord.student_id == student_id, AcademicRecord.term == term
            )
        ).all()
    )
    subjects = [subject for subject in subjects if not subject.is_elective or subject.id in taken]
    schemes: dict[str, AssessmentScheme | None] = {}
    results = []
    for subject in subjects:
        key = f"{subject.regulation}:{subject.course_type.value}"
        if key not in schemes:
            schemes[key] = scheme_for(db, subject.course_type, subject.regulation)
        results.append(compute_course(db, student_id, subject, term, schemes[key]))
    return results
