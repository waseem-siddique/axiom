"""Admin console routes: provision classes, reassign owners, usage & quality backlog."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.session import get_db
from app.models import (
    AcademicTerm,
    AgentRun,
    AuditLog,
    Classroom,
    ClassroomEnrollment,
    DataQualityIssue,
    FacultyProfile,
    Role,
    StudentProfile,
    Subject,
    User,
)
from app.services import classrooms as classroom_service
from app.services import email_adapter, rag, scheduler

router = APIRouter(prefix="/admin", tags=["admin"])


class ProvisionClassIn(BaseModel):
    subject_id: uuid.UUID
    term_id: uuid.UUID
    owner_id: uuid.UUID
    section: str = Field(min_length=1, max_length=32)


class ReassignClassIn(BaseModel):
    owner_id: uuid.UUID


def _audit(
    db: Session,
    *,
    actor_id: uuid.UUID,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None,
    meta: dict,
) -> None:
    db.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            meta=meta,
        )
    )


@router.get("/overview")
def admin_overview(
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    total_tokens = int(db.scalar(select(func.coalesce(func.sum(AgentRun.total_tokens), 0))) or 0)
    total_cost = float(db.scalar(select(func.coalesce(func.sum(AgentRun.estimated_cost_usd), 0))) or 0)
    faculty_rows = db.execute(
        select(User, FacultyProfile)
        .outerjoin(FacultyProfile, FacultyProfile.user_id == User.id)
        .where(User.role == Role.FACULTY)
        .order_by(User.full_name)
    ).all()
    terms = db.scalars(
        select(AcademicTerm).order_by(AcademicTerm.is_current.desc(), AcademicTerm.semester_number, AcademicTerm.name)
    ).all()
    subjects = db.scalars(
        select(Subject).order_by(Subject.semester, Subject.subject_code).limit(200)
    ).all()

    return {
        "counts": {
            "students": int(db.scalar(select(func.count(User.id)).where(User.role == Role.STUDENT)) or 0),
            "faculty": int(db.scalar(select(func.count(User.id)).where(User.role == Role.FACULTY)) or 0),
            "admins": int(db.scalar(select(func.count(User.id)).where(User.role == Role.ADMIN)) or 0),
            "classrooms": int(db.scalar(select(func.count(Classroom.id))) or 0),
            "open_quality_issues": int(
                db.scalar(select(func.count(DataQualityIssue.id)).where(DataQualityIssue.resolved_at.is_(None))) or 0
            ),
            "agent_runs": int(db.scalar(select(func.count(AgentRun.id))) or 0),
            "agent_tokens": total_tokens,
            "agent_cost_usd": round(total_cost, 6),
        },
        "rag": rag.stats(db),
        "scheduler": scheduler.scheduler_status(),
        "email": email_adapter.email_status(),
        "faculty_users": [
            {
                "id": str(u.id),
                "full_name": u.full_name,
                "email": u.email,
                "employee_code": fp.employee_code if fp else None,
            }
            for u, fp in faculty_rows
        ],
        "terms": [
            {
                "id": str(t.id),
                "name": t.name,
                "semester_number": t.semester_number,
                "academic_year": t.academic_year,
                "is_current": t.is_current,
            }
            for t in terms
        ],
        "subjects": [
            {
                "id": str(s.id),
                "code": s.subject_code,
                "name": s.subject_name,
                "semester": s.semester,
            }
            for s in subjects
        ],
    }


@router.get("/users")
def admin_users(
    q: str = Query(default="", max_length=120),
    role: Role | None = None,
    limit: int = Query(default=60, ge=1, le=200),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    stmt = (
        select(User, StudentProfile, FacultyProfile)
        .outerjoin(StudentProfile, StudentProfile.user_id == User.id)
        .outerjoin(FacultyProfile, FacultyProfile.user_id == User.id)
        .order_by(User.role, User.full_name)
    )
    if role is not None:
        stmt = stmt.where(User.role == role)
    term = q.strip().lower()
    if term:
        like = f"%{term}%"
        stmt = stmt.where(
            func.lower(User.full_name).like(like)
            | func.lower(User.email).like(like)
            | func.lower(func.coalesce(StudentProfile.roll_number, "")).like(like)
            | func.lower(func.coalesce(FacultyProfile.employee_code, "")).like(like)
        )
    rows = db.execute(stmt.limit(limit)).all()
    return {
        "count": len(rows),
        "users": [
            {
                "id": str(u.id),
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role.value,
                "status": u.status.value,
                "roll_number": sp.roll_number if sp else None,
                "employee_code": fp.employee_code if fp else None,
                "semester": sp.semester if sp else None,
                "must_change_password": bool(u.must_change_password),
            }
            for u, sp, fp in rows
        ],
    }


@router.get("/classrooms")
def admin_classrooms(
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    rows = db.execute(
        select(Classroom, Subject, AcademicTerm, User)
        .join(Subject, Subject.id == Classroom.subject_id)
        .join(AcademicTerm, AcademicTerm.id == Classroom.term_id)
        .join(User, User.id == Classroom.owner_id)
        .order_by(Classroom.created_at.desc())
    ).all()
    counts = dict(
        db.execute(
            select(ClassroomEnrollment.classroom_id, func.count(ClassroomEnrollment.student_id))
            .group_by(ClassroomEnrollment.classroom_id)
        ).all()
    )
    return {
        "count": len(rows),
        "classrooms": [
            {
                "id": str(c.id),
                "subject_id": str(c.subject_id),
                "subject_code": s.subject_code,
                "subject_name": s.subject_name,
                "section": c.section,
                "semester": c.semester,
                "academic_year": c.academic_year,
                "term": t.name,
                "owner_id": str(c.owner_id),
                "owner_name": owner.full_name,
                "join_code": c.join_code,
                "join_code_active": c.join_code_active,
                "enrollment_count": int(counts.get(c.id, 0)),
                "archived": c.archived_at is not None,
            }
            for c, s, t, owner in rows
        ],
    }


@router.post("/classrooms/provision", status_code=201)
def admin_provision_classroom(
    body: ProvisionClassIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    subject = db.get(Subject, body.subject_id)
    if subject is None:
        raise HTTPException(status_code=404, detail="Subject not found in R23 catalogue")
    term = db.get(AcademicTerm, body.term_id)
    if term is None:
        raise HTTPException(status_code=404, detail="Academic term not found")
    owner = db.get(User, body.owner_id)
    if owner is None or owner.role is not Role.FACULTY:
        raise HTTPException(status_code=400, detail="Owner must be a faculty account")

    section = body.section.strip().upper()[:32]
    room = Classroom(
        subject_id=subject.id,
        section=section,
        term_id=term.id,
        semester=term.semester_number,
        academic_year=term.academic_year,
        owner_id=owner.id,
        join_code=classroom_service.new_join_code(db),
        join_code_active=True,
    )
    db.add(room)
    db.flush()
    _audit(
        db,
        actor_id=admin.id,
        action="ADMIN_PROVISION_CLASSROOM",
        entity_type="Classroom",
        entity_id=room.id,
        meta={"subject_code": subject.subject_code, "section": section, "owner_id": str(owner.id)},
    )
    db.commit()
    db.refresh(room)
    return {
        "classroom": {
            "id": str(room.id),
            "subject_code": subject.subject_code,
            "subject_name": subject.subject_name,
            "section": room.section,
            "semester": room.semester,
            "term": term.name,
            "owner_id": str(owner.id),
            "owner_name": owner.full_name,
            "join_code": room.join_code,
        }
    }


@router.post("/classrooms/{classroom_id}/reassign")
def admin_reassign_classroom(
    classroom_id: uuid.UUID,
    body: ReassignClassIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    room = db.get(Classroom, classroom_id)
    if room is None:
        raise HTTPException(status_code=404, detail="Classroom not found")
    new_owner = db.get(User, body.owner_id)
    if new_owner is None or new_owner.role is not Role.FACULTY:
        raise HTTPException(status_code=400, detail="New owner must be a faculty account")

    prev_owner_id = room.owner_id
    room.owner_id = new_owner.id
    _audit(
        db,
        actor_id=admin.id,
        action="ADMIN_REASSIGN_CLASSROOM",
        entity_type="Classroom",
        entity_id=room.id,
        meta={"previous_owner_id": str(prev_owner_id), "new_owner_id": str(new_owner.id)},
    )
    db.commit()
    return {
        "classroom_id": str(room.id),
        "previous_owner_id": str(prev_owner_id),
        "owner_id": str(new_owner.id),
        "owner_name": new_owner.full_name,
    }


@router.get("/agent-usage")
def admin_agent_usage(
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    agg = db.execute(
        select(
            AgentRun.specialist,
            AgentRun.effective_mode,
            func.count(AgentRun.id),
            func.coalesce(func.sum(AgentRun.total_tokens), 0),
            func.coalesce(func.sum(AgentRun.estimated_cost_usd), 0),
        )
        .group_by(AgentRun.specialist, AgentRun.effective_mode)
        .order_by(AgentRun.specialist)
    ).all()
    recent = db.execute(
        select(AgentRun, User)
        .join(User, User.id == AgentRun.actor_id)
        .order_by(AgentRun.created_at.desc())
        .limit(20)
    ).all()
    return {
        "by_specialist": [
            {
                "specialist": spec,
                "mode": mode,
                "runs": int(cnt),
                "total_tokens": int(toks),
                "estimated_cost_usd": round(float(cost), 6),
            }
            for spec, mode, cnt, toks, cost in agg
        ],
        "recent_runs": [
            {
                "id": str(run.id),
                "specialist": run.specialist,
                "actor_name": actor.full_name,
                "effective_mode": run.effective_mode,
                "status": run.status,
                "total_tokens": run.total_tokens,
                "estimated_cost_usd": float(run.estimated_cost_usd or 0),
                "created_at": run.created_at.isoformat() if run.created_at else None,
            }
            for run, actor in recent
        ],
    }


@router.get("/quality")
def admin_quality_backlog(
    resolved: bool = False,
    limit: int = Query(default=60, ge=1, le=200),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    stmt = (
        select(DataQualityIssue, User, StudentProfile)
        .outerjoin(User, User.id == DataQualityIssue.student_id)
        .outerjoin(StudentProfile, StudentProfile.user_id == DataQualityIssue.student_id)
        .order_by(DataQualityIssue.detected_at.desc())
    )
    if not resolved:
        stmt = stmt.where(DataQualityIssue.resolved_at.is_(None))
    rows = db.execute(stmt.limit(limit)).all()
    return {
        "count": len(rows),
        "issues": [
            {
                "id": str(issue.id),
                "issue_type": issue.issue_type.value,
                "issue_detail": issue.issue_detail,
                "student_name": u.full_name if u else None,
                "roll_number": sp.roll_number if sp else None,
                "detected_at": issue.detected_at.isoformat() if issue.detected_at else None,
                "resolved_at": issue.resolved_at.isoformat() if issue.resolved_at else None,
            }
            for issue, u, sp in rows
        ],
    }


@router.post("/scheduler/run/{job_id}")
def admin_run_scheduler_job(
    job_id: str,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    try:
        res = scheduler.run_job_now(job_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    _audit(
        db,
        actor_id=admin.id,
        action="ADMIN_RUN_SCHEDULER_JOB",
        entity_type="SchedulerJob",
        entity_id=None,
        meta=res,
    )
    db.commit()
    return res


@router.get("/audit")
def admin_audit_log(
    limit: int = Query(default=40, ge=1, le=100),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    rows = db.execute(
        select(AuditLog, User)
        .outerjoin(User, User.id == AuditLog.actor_id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    ).all()
    return {
        "entries": [
            {
                "id": str(log.id),
                "action": log.action,
                "entity_type": log.entity_type,
                "entity_id": str(log.entity_id) if log.entity_id else None,
                "actor_name": actor.full_name if actor else "System",
                "meta": log.meta or {},
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log, actor in rows
        ]
    }
