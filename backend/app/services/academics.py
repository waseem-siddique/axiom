"""Read helpers shared by the faculty and student dashboards."""
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    AcademicTerm, InterventionPlan, PerformanceSnapshot, PlanPriority, StudentAttention,
    StudentTarget, StudyTask, Subject, SyllabusTopic, TaskStatus,
)
from app.schemas.dashboard import (
    AttentionOut, ComponentOut, CourseOut, PlanOut, PlanPriorityOut, TaskSummaryOut,
)
from app.services.assessment import course_assessments


def current_term(db: Session, semester: int | None = None) -> AcademicTerm | None:
    query = select(AcademicTerm)
    if semester is not None:
        query = query.where(AcademicTerm.semester_number == semester)
    return db.scalar(query.order_by(AcademicTerm.is_current.desc(), AcademicTerm.academic_year.desc(),
                                    AcademicTerm.semester_number.desc(), AcademicTerm.name).limit(1))


def course_rows(
    db: Session, student_id: uuid.UUID, term_name: str | None, semester: int | None = None
) -> list[CourseOut]:
    """Every subject of the student's semester, with its component marks and totals."""
    if term_name is None:
        return []
    results = course_assessments(db, student_id, term_name, semester)
    snapshots = {
        snapshot.subject_id: snapshot
        for snapshot in db.scalars(
            select(PerformanceSnapshot).where(
                PerformanceSnapshot.student_id == student_id,
                PerformanceSnapshot.term == term_name,
            )
        ).all()
    }
    rows: list[CourseOut] = []
    for result in results:
        snapshot = snapshots.get(result.subject_id)
        rows.append(
            CourseOut(
                subject_code=result.subject_code,
                subject_name=result.subject_name,
                course_type=result.course_type,
                credits=result.credits,
                semester=result.semester,
                cie_marks=result.cie_marks,
                cie_max=result.cie_max,
                see_marks=result.see_marks,
                see_max=result.see_max,
                total_marks=result.total_marks,
                total_max=result.total_max,
                percent=result.percent,
                grade=result.grade,
                is_pass=result.is_pass,
                remarks=result.remarks,
                attendance_percent=result.attendance_percent,
                components=[
                    ComponentOut(
                        code=line.code,
                        name=line.name,
                        category=line.category,
                        max_marks=line.max_marks,
                        weight=line.weight,
                        marks=line.marks,
                        percent=line.percent,
                        contribution=line.contribution,
                        recorded=line.recorded,
                    )
                    for line in result.components
                ],
                has_data=result.has_data,
                trend=snapshot.trend.value if snapshot else None,
                band=snapshot.band.value if snapshot else None,
            )
        )
    return rows


def attention_for(db: Session, student_id: uuid.UUID, term_name: str | None) -> AttentionOut | None:
    if term_name is None:
        return None
    from app.services.classification import current_classification_summaries

    summary = current_classification_summaries(
        db, student_ids=[student_id], term_names={term_name},
    ).get((student_id, term_name))
    stored = db.scalar(
        select(StudentAttention).where(
            StudentAttention.student_id == student_id, StudentAttention.term == term_name
        )
    )
    if summary is not None:
        score = summary["score"]
        if score is None and stored is not None:
            score = float(stored.score)
        return AttentionOut(
            level=summary["level"],
            score=float(score) if score is not None else 0.0,
            reasons=list(summary["reasons"] or []),
            computed_at=summary["computed_at"],
        )
    if stored is None:
        return None
    return AttentionOut(
        level=stored.level.value,
        score=float(stored.score),
        reasons=list(stored.reasons or []),
        computed_at=stored.computed_at,
    )


def target_for(db: Session, student_id: uuid.UUID, term_name: str | None) -> float | None:
    if term_name is None:
        return None
    row = db.scalar(
        select(StudentTarget).where(
            StudentTarget.student_id == student_id, StudentTarget.term == term_name
        )
    )
    return float(row.target_percentage) if row else None


def task_counts(db: Session, student_id: uuid.UUID) -> TaskSummaryOut:
    rows = db.execute(
        select(StudyTask.status, func.count())
        .where(StudyTask.student_id == student_id)
        .group_by(StudyTask.status)
    ).all()
    counts = {status: count for status, count in rows}
    return TaskSummaryOut(
        pending=counts.get(TaskStatus.PENDING, 0),
        done=counts.get(TaskStatus.DONE, 0) + counts.get(TaskStatus.RECOVERED, 0),
        missed=counts.get(TaskStatus.MISSED, 0),
    )


def open_task_count(db: Session, student_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not student_ids:
        return {}
    rows = db.execute(
        select(StudyTask.student_id, func.count())
        .where(StudyTask.student_id.in_(student_ids), StudyTask.status == TaskStatus.PENDING)
        .group_by(StudyTask.student_id)
    ).all()
    return {student_id: count for student_id, count in rows}


def latest_plan(db: Session, student_id: uuid.UUID, term_name: str | None) -> PlanOut | None:
    plan = db.scalar(
        select(InterventionPlan)
        .where(
            InterventionPlan.student_id == student_id,
            InterventionPlan.classroom_id.is_(None),
        )
        .order_by(InterventionPlan.generated_at.desc())
        .limit(1)
    )
    if plan is None:
        return None
    priorities = db.execute(
        select(PlanPriority, Subject, SyllabusTopic)
        .join(Subject, Subject.id == PlanPriority.subject_id)
        .outerjoin(SyllabusTopic, SyllabusTopic.id == PlanPriority.topic_id)
        .where(PlanPriority.plan_id == plan.id)
        .order_by(PlanPriority.priority_rank)
    ).all()
    return PlanOut(
        id=plan.id,
        status=plan.status.value,
        version=plan.version,
        evidence_summary=plan.evidence_summary,
        explanation=plan.explanation,
        confidence=float(plan.confidence) if plan.confidence is not None else None,
        model_name=plan.model_name,
        engine=(
            "llm"
            if plan.model_name and plan.model_name != "axiom-rules-v1"
            else "rules"
        ),
        generated_at=plan.generated_at,
        priorities=[
            PlanPriorityOut(
                rank=priority.priority_rank,
                subject=subject.subject_name,
                subject_code=subject.subject_code,
                topic=topic.topic_title if topic else None,
                reason=priority.reason,
                recommended_actions=list(priority.recommended_actions or []),
            )
            for priority, subject, topic in priorities
        ],
    )
