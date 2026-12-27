"""Module 5 and Module 6 endpoints: analysis, plans, and the engine that made them.

Faculty can read a student's analysis and generate a plan. A student can read
their own analysis and the plan their mentor generated. Nothing here lets a
student read another student's data: the student routes never take an id.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.faculty_scope import student_ids
from app.api.deps import require_faculty, require_student, require_assigned_student
from app.core.config import get_settings
from app.db.session import get_db
from app.models import InterventionPlan, PlanStatus, StudentProfile, User
from app.schemas.analysis import (
    CoverageOut, PlanDetail, PlanGenerationOut, SignalOut, StudentAnalysisOut, SubjectAnalysisOut,
)
from app.services import academics, ai_progress, planner
from app.services.analysis import (
    CRITICAL_RISK, SUBJECT_RISK_FLOOR, WATCH_RISK, StudentAnalysis, analyse_student, recompute_for_students,
)

router = APIRouter(tags=["analysis"])


class PlanRequest(BaseModel):
    use_llm: bool | None = None


def _current_term(db: Session, semester: int | None = None) -> str:
    term = academics.current_term(db, semester)
    if term is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="No academic term is set up yet"
        )
    return term.name


def _rules_block() -> dict:
    settings = get_settings()
    return {
        "attendance_floor_percent": settings.attendance_floor_percent,
        "pass_percent": settings.pass_percent,
        "default_target_percent": settings.default_target_percent,
        "subject_risk_floor": SUBJECT_RISK_FLOOR,
        "watch_risk": WATCH_RISK,
        "critical_risk": CRITICAL_RISK,
    }


def analysis_out(analysis: StudentAnalysis) -> StudentAnalysisOut:
    return StudentAnalysisOut(
        student_id=analysis.student_id,
        full_name=analysis.full_name,
        roll_number=analysis.roll_number,
        term=analysis.term,
        semester=analysis.semester,
        target_percentage=analysis.target_percentage,
        average_percent=analysis.average_percent,
        credit_weighted_percent=analysis.credit_weighted_percent,
        attendance_percent=analysis.attendance_percent,
        risk=analysis.risk,
        score=analysis.score,
        level=analysis.level,
        reasons=analysis.reasons,
        coverage=CoverageOut(**analysis.coverage),
        subjects=[
            SubjectAnalysisOut(
                subject_code=subject.subject_code,
                subject_name=subject.subject_name,
                course_type=subject.course_type,
                credits=subject.credits,
                semester=subject.semester,
                percent=subject.percent,
                grade=subject.grade,
                is_pass=subject.is_pass,
                band=subject.band,
                trend=subject.trend,
                risk=subject.risk,
                cie_percent=subject.cie_percent,
                see_percent=subject.see_percent,
                attendance_percent=subject.attendance_percent,
                attendance_short_by=subject.attendance_short_by,
                missing_components=subject.missing_components,
                signals=[
                    SignalOut(
                        code=signal.code,
                        severity=signal.severity,
                        detail=signal.detail,
                        points=signal.points,
                    )
                    for signal in subject.ranked_signals
                ],
                reasons=subject.reasons,
                next_step=subject.next_step,
                has_data=subject.has_data,
            )
            for subject in analysis.subjects
        ],
        rules=_rules_block(),
        computed_at=analysis.computed_at,
    )


def _student_or_404(db: Session, student_id: uuid.UUID) -> StudentProfile:
    profile = db.get(StudentProfile, student_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    return profile


@router.get("/student/analysis", response_model=StudentAnalysisOut)
def my_analysis(
    user: User = Depends(require_student), db: Session = Depends(get_db)
) -> StudentAnalysisOut:
    profile = db.get(StudentProfile, user.id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not set up for this account"
        )
    term = _current_term(db, profile.semester)
    return analysis_out(analyse_student(db, user.id, term, profile.semester))


@router.get("/student/plan", response_model=PlanDetail | None)
def my_plan(
    user: User = Depends(require_student), db: Session = Depends(get_db)
) -> PlanDetail | None:
    term = _current_term(db, _student_or_404(db, user.id).semester)
    plan = db.scalar(
        select(InterventionPlan)
        .where(
            InterventionPlan.student_id == user.id,
            InterventionPlan.term == term,
            InterventionPlan.classroom_id.is_(None),
            InterventionPlan.status != PlanStatus.DRAFT,
        )
        .order_by(InterventionPlan.version.desc())
        .limit(1)
    )
    return planner.plan_detail(db, plan) if plan else None


@router.get("/faculty/students/{student_id}/analysis", dependencies=[Depends(require_assigned_student)], response_model=StudentAnalysisOut)
def student_analysis(
    student_id: uuid.UUID,
    _: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> StudentAnalysisOut:
    profile = _student_or_404(db, student_id)
    term = _current_term(db, profile.semester)
    return analysis_out(analyse_student(db, student_id, term, profile.semester))


@router.get("/faculty/students/{student_id}/plan", dependencies=[Depends(require_assigned_student)], response_model=PlanDetail | None)
def student_plan(
    student_id: uuid.UUID,
    _: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> PlanDetail | None:
    profile = _student_or_404(db, student_id)
    term = _current_term(db, profile.semester)
    plan = planner.latest_plan(db, student_id, term)
    return planner.plan_detail(db, plan) if plan else None


@router.post("/faculty/students/{student_id}/plan", dependencies=[Depends(require_assigned_student)], response_model=PlanGenerationOut)
def generate_plan(
    student_id: uuid.UUID,
    body: PlanRequest | None = None,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> PlanGenerationOut:
    profile = _student_or_404(db, student_id)
    term = _current_term(db, profile.semester)
    ai_progress.emit_step(
        "plan_analyze",
        "Analyzing student marks, attendance, and signals",
        detail=f"{profile.roll_number} · {term}",
    )
    plan, draft, _analysis = planner.generate_plan(
        db,
        student_id,
        term,
        actor_id=user.id,
        use_llm=(body.use_llm if body else None),
    )
    # Refresh the stored snapshots so the dashboards agree with the plan.
    from app.services.analysis import recompute_student

    ai_progress.emit_step(
        "plan_snapshot",
        "Updating student academic snapshot",
        detail=f"Saved plan version {plan.version} ({draft.engine})",
    )
    recompute_student(db, student_id, term, profile.semester)
    db.commit()
    ai_progress.finish_operation(
        f"Generated intervention plan v{plan.version} for {profile.roll_number} using {draft.model_name}."
    )
    return PlanGenerationOut(
        plan=planner.plan_detail(db, plan),
        engine=planner.engine_info(),
        notes=draft.notes,
    )


@router.post("/faculty/analysis/recompute")
def recompute(
    user: User = Depends(require_faculty), db: Session = Depends(get_db)
) -> dict:
    ai_progress.emit_step(
        "recompute_scope",
        "Loading mentored student roster",
        detail="Grouping enrolled students by active academic term",
    )
    rows = db.execute(
        select(StudentProfile.user_id, StudentProfile.semester).where(
            StudentProfile.mentor_id == user.id
        )
    ).all()
    by_term: dict[str, list[uuid.UUID]] = {}
    for student_id, semester in rows:
        student_term = academics.current_term(db, semester)
        if student_term is not None:
            by_term.setdefault(student_term.name, []).append(student_id)
    students = 0
    snapshots = 0
    ai_progress.emit_step(
        "recompute_run",
        "Recomputing term scores, signals, and attention bands",
        detail=f"Processing {len(rows)} student(s) across {max(1, len(by_term))} term(s)",
    )
    for term_name, ids in by_term.items():
        summary = recompute_for_students(db, ids, term_name)
        students += summary["students"]
        snapshots += summary["snapshots"]
    if len(by_term) == 1:
        term_label = next(iter(by_term))
    else:
        term_label = _current_term(db)
    ai_progress.finish_operation(
        f"Recomputed analysis for {students} student(s) ({snapshots} snapshot(s) updated)."
    )
    return {"term": term_label, "students": students, "snapshots": snapshots}


@router.get("/analysis/engine")
def engine(_: User = Depends(require_faculty)) -> dict:
    return planner.engine_info()
