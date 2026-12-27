"""Catalogue-only helpers for bootstrapping subjects without demo content."""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AssessmentType,
    CourseCategory,
    CourseType,
    Programme,
    Subject,
    SyllabusResource,
    SyllabusTopic,
    TopicKind,
)

DATA_DIR = Path(__file__).parent / "data"


def ensure_assessment_schemes(db: Session) -> None:
    """Install the default R23 assessment schemes when they are missing.

    Existing schemes are never modified, so an institution's own weights survive
    restarts. This keeps a fresh database able to validate imported exam marks.
    """
    from app.models import (
        Aggregation, AssessmentComponent, AssessmentScheme, ComponentCategory, CourseType,
    )

    specs = {
        CourseType.THEORY: (
            "Theory course (R23)",
            "Two mid-term exams, assignments and a viva make up the 40 internal marks; "
            "the semester end exam carries the other 60. The two mid-terms are averaged, "
            "as the university pattern requires.",
            40, 60,
            (
                ("MID_1", "Mid Term 1", AssessmentType.MID_1, ComponentCategory.CIE, 30, 30, "MID", Aggregation.AVERAGE),
                ("MID_2", "Mid Term 2", AssessmentType.MID_2, ComponentCategory.CIE, 30, 30, "MID", Aggregation.AVERAGE),
                ("ASSIGNMENT", "Assignments", AssessmentType.ASSIGNMENT, ComponentCategory.CIE, 5, 5, None, Aggregation.SUM),
                ("VIVA", "Viva / presentation", AssessmentType.VIVA, ComponentCategory.CIE, 5, 5, None, Aggregation.SUM),
                ("END_SEMESTER", "Semester end exam", AssessmentType.END_SEMESTER, ComponentCategory.SEE, 60, 60, None, Aggregation.SUM),
            ),
        ),
        CourseType.LAB: (
            "Laboratory course (R23)",
            "Day-to-day work, lab viva, the internal lab exam and the lab report make up the "
            "40 internal marks; the external lab exam, conducted with an external examiner, carries 60.",
            40, 60,
            (
                ("LAB_WRITEUP", "Day-to-day write-up", AssessmentType.LAB_WRITEUP, ComponentCategory.CIE, 10, 10, None, Aggregation.SUM),
                ("LAB_VIVA", "Lab viva", AssessmentType.LAB_VIVA, ComponentCategory.CIE, 10, 10, None, Aggregation.SUM),
                ("LAB_INTERNAL_EXAM", "Internal lab exam", AssessmentType.LAB_INTERNAL_EXAM, ComponentCategory.CIE, 10, 10, None, Aggregation.SUM),
                ("LAB_REPORT", "Lab report and presentation", AssessmentType.LAB_REPORT, ComponentCategory.CIE, 10, 10, None, Aggregation.SUM),
                ("LAB_EXTERNAL_EXAM", "External lab exam", AssessmentType.LAB_EXTERNAL_EXAM, ComponentCategory.SEE, 60, 60, None, Aggregation.SUM),
            ),
        ),
        CourseType.DRAWING: (
            "Drawing course (R23)",
            "Day-to-day drawing work carries 20 internal marks and the two mid-terms the other 20.",
            40, 60,
            (
                ("DRAWING_DAY_TO_DAY", "Day-to-day drawing work", AssessmentType.DRAWING_DAY_TO_DAY, ComponentCategory.CIE, 20, 20, None, Aggregation.SUM),
                ("MID_1", "Mid term 1 (conventional)", AssessmentType.MID_1, ComponentCategory.CIE, 20, 20, "MID", Aggregation.AVERAGE),
                ("MID_2", "Mid term 2 (CAD)", AssessmentType.MID_2, ComponentCategory.CIE, 20, 20, "MID", Aggregation.AVERAGE),
                ("END_SEMESTER", "Semester end exam", AssessmentType.END_SEMESTER, ComponentCategory.SEE, 60, 60, None, Aggregation.SUM),
            ),
        ),
        CourseType.PROJECT: (
            "Project / internship (R23)",
            "Guide assessment and review presentations carry 40 internal marks; the external viva carries 60.",
            40, 60,
            (
                ("PROJECT_GUIDE", "Guide assessment", AssessmentType.PROJECT_GUIDE, ComponentCategory.CIE, 20, 20, None, Aggregation.SUM),
                ("PROJECT_REVIEW", "Review presentations", AssessmentType.PROJECT_REVIEW, ComponentCategory.CIE, 20, 20, None, Aggregation.SUM),
                ("PROJECT_EXTERNAL", "External viva", AssessmentType.PROJECT_EXTERNAL, ComponentCategory.SEE, 60, 60, None, Aggregation.SUM),
            ),
        ),
        CourseType.INTERNAL: (
            "Internal-only course (R23)",
            "Assessed inside the semester for 50 marks, with no semester end exam.",
            50, 0,
            (
                ("LAB_WRITEUP", "Day-to-day work", AssessmentType.LAB_WRITEUP, ComponentCategory.CIE, 15, 15, None, Aggregation.SUM),
                ("LAB_VIVA", "Viva", AssessmentType.LAB_VIVA, ComponentCategory.CIE, 15, 15, None, Aggregation.SUM),
                ("LAB_INTERNAL_EXAM", "Internal test", AssessmentType.LAB_INTERNAL_EXAM, ComponentCategory.CIE, 20, 20, None, Aggregation.SUM),
            ),
        ),
        CourseType.MANDATORY: (
            "Mandatory course (R23)",
            "Zero-credit mandatory course, assessed for 30 internal marks with a satisfactory / unsatisfactory result.",
            30, 0,
            (
                ("MID_1", "Mid Term 1", AssessmentType.MID_1, ComponentCategory.CIE, 15, 15, "MID", Aggregation.AVERAGE),
                ("MID_2", "Mid Term 2", AssessmentType.MID_2, ComponentCategory.CIE, 15, 15, "MID", Aggregation.AVERAGE),
            ),
        ),
    }
    for course_type, (name, description, cie_max, see_max, components) in specs.items():
        if db.scalar(select(AssessmentScheme.id).where(
            AssessmentScheme.regulation == "R23",
            AssessmentScheme.course_type == course_type,
        )) is not None:
            continue
        scheme = AssessmentScheme(
            regulation="R23",
            course_type=course_type,
            name=name,
            description=description,
            cie_max=Decimal(str(cie_max)),
            see_max=Decimal(str(see_max)),
        )
        db.add(scheme)
        db.flush()
        for order, (code, label, assessment_type, category, max_marks, weight, group, aggregation) in enumerate(
            components, start=1
        ):
            db.add(AssessmentComponent(
                scheme_id=scheme.id,
                code=code,
                name=label,
                assessment_type=assessment_type,
                category=category,
                max_marks=Decimal(str(max_marks)),
                weight=Decimal(str(weight)),
                aggregation_group=group,
                aggregation=aggregation,
                display_order=order,
            ))
        db.flush()


def _seed_subjects(
    db: Session,
    programme: Programme,
    entries: list[dict] | None = None,
    source_url: str | None = None,
    *,
    include_syllabus: bool = False,
) -> dict[str, Subject]:
    """Install catalogue rows; syllabus and teaching documents are uploaded later."""
    if entries is None:
        entries = json.loads((DATA_DIR / "r23_subjects.json").read_text(encoding="utf-8"))["subjects"]

    subjects: dict[str, Subject] = {}
    for entry in entries:
        subject = Subject(
            programme_id=programme.id,
            subject_code=entry["code"],
            subject_name=entry["title"],
            semester=entry["semester"],
            year_of_study=entry["year"],
            credits=Decimal(str(entry["credits"])),
            lecture_hours=entry["lecture"],
            tutorial_hours=entry["tutorial"],
            practical_hours=entry["practical"],
            course_type=CourseType(entry["course_type"]),
            course_category=CourseCategory(entry["category"]),
            regulation="R23",
            is_elective=entry["is_elective"],
            elective_group=entry["elective_group"],
        )
        db.add(subject)
        db.flush()
        subjects[entry["code"]] = subject

        if source_url and include_syllabus:
            page = entry.get("syllabus_page") or entry["page"]
            db.add(SyllabusResource(
                subject_id=subject.id,
                title="Official KITS R23 syllabus",
                resource_uri=f"{source_url}#page={page}",
            ))

        if not include_syllabus:
            continue

        position = 0
        seen_titles: set[tuple[int, str]] = set()
        for unit in entry.get("units", []):
            title = (unit["title"] or f"Unit {unit['unit_no']}")[:200]
            if (unit["unit_no"], title) in seen_titles:
                continue
            seen_titles.add((unit["unit_no"], title))
            position += 1
            db.add(SyllabusTopic(
                subject_id=subject.id,
                kind=TopicKind.UNIT,
                unit_no=unit["unit_no"],
                topic_title=title,
                content=unit["content"] or None,
                position=position,
            ))

        lab_outline = entry.get("lab_outline")
        if lab_outline:
            position += 1
            db.add(SyllabusTopic(
                subject_id=subject.id,
                kind=TopicKind.EXPERIMENT,
                unit_no=0,
                topic_title="Laboratory outline",
                content=lab_outline,
                position=position,
            ))

        seen_experiments: set[str] = set()
        for experiment in entry.get("experiments", []):
            title = experiment[:200]
            if title in seen_experiments:
                continue
            seen_experiments.add(title)
            position += 1
            db.add(SyllabusTopic(
                subject_id=subject.id,
                kind=TopicKind.EXPERIMENT,
                unit_no=0,
                topic_title=title,
                content=experiment if len(experiment) > len(title) else None,
                position=position,
            ))

    db.flush()
    return subjects
