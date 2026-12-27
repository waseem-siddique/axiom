"""Read helpers for the R23 course catalogue and the assessment schemes."""
from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    AssessmentScheme, CurriculumSource, Department, FacultyDirectoryEntry, Programme, Subject, SyllabusTopic, TopicKind,
)


def branch_summaries(db: Session) -> list[dict]:
    counts = dict(db.execute(select(Subject.programme_id, func.count()).group_by(Subject.programme_id)).all())
    return [
        {"code": dept.code, "name": dept.name, "programme_code": programme.code,
         "regulation": "R23", "applicable_from": source.applicable_from,
         "source_url": source.pdf_url, "subject_count": counts.get(programme.id, 0)}
        for programme, dept, source in db.execute(
            select(Programme, Department, CurriculumSource).join(Department, Programme.department_id == Department.id)
            .join(CurriculumSource, CurriculumSource.programme_id == Programme.id).order_by(Department.name)
        )
    ]


def directory(db: Session, department: str | None = None, search: str | None = None) -> dict:
    departments = list(db.scalars(select(Department).order_by(Department.name)))
    by_id = {dept.id: dept for dept in departments}
    query = select(FacultyDirectoryEntry).join(Department).order_by(Department.name, FacultyDirectoryEntry.full_name)
    if department:
        query = query.where(Department.code == department.upper())
    if search and search.strip():
        needle = f"%{search.strip().lower()}%"
        query = query.where(func.lower(FacultyDirectoryEntry.full_name).like(needle) | func.lower(FacultyDirectoryEntry.designation).like(needle))
    people = [
        {"id": str(row.id), "name": row.full_name, "designation": row.designation,
         "department": by_id[row.department_id].code, "department_name": by_id[row.department_id].name,
         "source_url": row.source_url}
        for row in db.scalars(query)
    ]
    return {"count": len(people), "faculty": people,
            "departments": [{"code": dept.code, "name": dept.name} for dept in departments]}


def subject_summaries(db: Session, semester: int | None = None, search: str | None = None, branch: str = "CSE") -> list[dict]:
    query = (select(Subject, Department.code).join(Programme, Subject.programme_id == Programme.id)
             .join(Department, Programme.department_id == Department.id)
             .order_by(Subject.semester, Subject.subject_code, Department.code))
    if branch != "ALL":
        query = query.where(Department.code == branch.upper())
    if semester:
        query = query.where(Subject.semester == semester)
    if search and search.strip():
        needle = f"%{search.strip().lower()}%"
        query = query.where(
            func.lower(Subject.subject_name).like(needle) | func.lower(Subject.subject_code).like(needle)
        )
    subjects = db.execute(query).all()
    if not subjects:
        return []

    ids = [subject.id for subject, _ in subjects]
    counts = {
        (row[0], row[1]): row[2]
        for row in db.execute(
            select(SyllabusTopic.subject_id, SyllabusTopic.kind, func.count())
            .where(SyllabusTopic.subject_id.in_(ids))
            .group_by(SyllabusTopic.subject_id, SyllabusTopic.kind)
        ).all()
    }
    return [
        {
            "id": str(subject.id),
            "code": subject.subject_code,
            "branch": branch_code,
            "name": subject.subject_name,
            "semester": subject.semester,
            "year": subject.year_of_study,
            "category": subject.course_category.value,
            "course_type": subject.course_type.value,
            "credits": float(subject.credits) if subject.credits is not None else None,
            "lecture": subject.lecture_hours,
            "tutorial": subject.tutorial_hours,
            "practical": subject.practical_hours,
            "regulation": subject.regulation,
            "is_elective": subject.is_elective,
            "elective_group": subject.elective_group,
            "units": counts.get((subject.id, TopicKind.UNIT), 0),
            "experiments": counts.get((subject.id, TopicKind.EXPERIMENT), 0),
        }
        for subject, branch_code in subjects
    ]


def subject_topics(db: Session, subject_id: uuid.UUID) -> list[dict]:
    topics = db.scalars(
        select(SyllabusTopic)
        .where(SyllabusTopic.subject_id == subject_id)
        .order_by(SyllabusTopic.kind, SyllabusTopic.unit_no, SyllabusTopic.position)
    ).all()
    return [
        {
            "id": str(topic.id),
            "kind": topic.kind.value,
            "unit_no": topic.unit_no,
            "title": topic.topic_title,
            "content": topic.content,
            "coverage": topic.coverage_status.value,
        }
        for topic in topics
    ]


def scheme_payload(scheme: AssessmentScheme) -> dict:
    return {
        "id": str(scheme.id),
        "regulation": scheme.regulation,
        "course_type": scheme.course_type.value,
        "name": scheme.name,
        "description": scheme.description,
        "cie_max": float(scheme.cie_max),
        "see_max": float(scheme.see_max),
        "total": float(scheme.cie_max) + float(scheme.see_max),
        "min_cie_percent": float(scheme.min_cie_percent),
        "min_see_percent": float(scheme.min_see_percent),
        "min_total_percent": float(scheme.min_total_percent),
        "components": [
            {
                "code": component.code,
                "name": component.name,
                "assessment_type": component.assessment_type.value,
                "category": component.category.value,
                "max_marks": float(component.max_marks),
                "weight": float(component.weight),
                "aggregation_group": component.aggregation_group,
                "aggregation": component.aggregation.value,
            }
            for component in scheme.components
        ],
    }


def all_schemes(db: Session, regulation: str = "R23") -> list[dict]:
    schemes = db.scalars(
        select(AssessmentScheme)
        .where(AssessmentScheme.regulation == regulation)
        .order_by(AssessmentScheme.course_type)
    ).all()
    return [scheme_payload(scheme) for scheme in schemes]
