"""In-process APScheduler jobs: task rollover, weekly reports, stale-data warnings, digest, term rollover."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import logging
from typing import Any

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import SessionLocal
from app.models import (
    AcademicTerm,
    Classroom,
    FollowUpReport,
    NotificationEvent,
    StudyTask,
    TaskCheckIn,
    TaskStatus,
    User,
)
from app.services import classroom_reports, classrooms, data_quality, email_adapter, notifications

logger = logging.getLogger("axiom.scheduler")

_scheduler: BackgroundScheduler | None = None
_last_runs: dict[str, dict[str, Any]] = {}


def rollover_overdue_tasks(db: Session, *, older_than_days: int = 1) -> dict:
    """Mark overdue pending study tasks older than N days as MISSED so students can recover them."""
    cutoff = date.today() - timedelta(days=max(0, older_than_days))
    overdue = list(
        db.scalars(
            select(StudyTask).where(
                StudyTask.status == TaskStatus.PENDING,
                StudyTask.task_date < cutoff,
            )
        ).all()
    )
    affected_students: set = set()
    for task in overdue:
        task.status = TaskStatus.MISSED
        task.check_in_note = task.check_in_note or "Rolled over as missed by daily scheduler."
        db.add(
            TaskCheckIn(
                task_id=task.id,
                student_id=task.student_id,
                status=TaskStatus.MISSED,
                minutes_spent=0,
                note="Automatic daily rollover for past study session.",
            )
        )
        affected_students.add(task.student_id)

    for sid in affected_students:
        notifications.notify(
            db,
            recipient_id=sid,
            event_type=NotificationEvent.STUDY_PLAN,
            title="Past study tasks rolled over — recover missed work",
            body="One or more scheduled sessions from earlier days passed without completion. Use Recover missed work to reschedule within your daily limit.",
            student_id=sid,
        )

    db.commit()
    return {"rolled_over": len(overdue), "students_notified": len(affected_students)}


def generate_due_classroom_reports(db: Session) -> dict:
    """Ensure every active classroom with students has a weekly follow-up report."""
    today = date.today()
    iso_year, iso_week, _ = today.isocalendar()
    period = f"Week {iso_week}, {iso_year}"
    active_rooms = list(db.scalars(select(Classroom).where(Classroom.archived_at.is_(None))).all())
    generated = 0
    skipped = 0
    for room in active_rooms:
        exists = db.scalar(
            select(FollowUpReport.id).where(
                FollowUpReport.classroom_id == room.id,
                FollowUpReport.period == period,
            )
        )
        if exists is not None:
            skipped += 1
            continue
        classroom_reports.generate_classroom_report(db, room, period=period)
        generated += 1
    return {"period": period, "generated": generated, "skipped": skipped}


def flag_stale_data_warnings(db: Session) -> dict:
    """Scan active classroom owners for stale attendance or missing marks."""
    current_term = db.scalar(select(AcademicTerm).where(AcademicTerm.is_current.is_(True)))
    term_name = current_term.name if current_term else "Current Term"
    owner_ids = list(
        db.scalars(select(Classroom.owner_id).where(Classroom.archived_at.is_(None)).distinct()).all()
    )
    created_total = 0
    open_total = 0
    for owner_id in owner_ids:
        res = data_quality.scan(db, term_name, faculty_id=owner_id)
        created_total += int(res.get("created", 0))
        open_total += int(res.get("open", 0))
    return {"term": term_name, "faculty_scanned": len(owner_ids), "created": created_total, "open": open_total}


def _execute_job(job_id: str) -> dict:
    with SessionLocal() as db:
        if job_id == "daily_task_rollover":
            result = rollover_overdue_tasks(db)
        elif job_id == "weekly_follow_up_reports":
            result = generate_due_classroom_reports(db)
        elif job_id == "stale_data_warnings":
            result = flag_stale_data_warnings(db)
        elif job_id == "digest_delivery":
            result = email_adapter.send_digest_batch(db)
        elif job_id == "classroom_term_progression":
            result = classrooms.advance_closed_classrooms(db)
        else:
            raise KeyError(f"Unknown scheduler job '{job_id}'")

    _last_runs[job_id] = {
        "job_id": job_id,
        "last_run_at": datetime.now(timezone.utc).isoformat(),
        "result": result,
    }
    logger.info("Scheduler job %s completed: %s", job_id, result)
    return _last_runs[job_id]


JOB_IDS = (
    "daily_task_rollover",
    "weekly_follow_up_reports",
    "stale_data_warnings",
    "digest_delivery",
    "classroom_term_progression",
)


def start_scheduler(settings: Settings | None = None) -> bool:
    """Start in-process APScheduler unless testing or explicitly disabled."""
    global _scheduler
    cfg = settings or get_settings()
    if cfg.is_testing or not cfg.scheduler_enabled:
        logger.info("APScheduler disabled (is_testing=%s, scheduler_enabled=%s)", cfg.is_testing, cfg.scheduler_enabled)
        return False
    if _scheduler is not None and _scheduler.running:
        return True

    sched = BackgroundScheduler(timezone="UTC")
    sched.add_job(
        _execute_job,
        "cron",
        args=["daily_task_rollover"],
        id="daily_task_rollover",
        hour=cfg.scheduler_daily_rollover_hour,
        minute=10,
        replace_existing=True,
    )
    sched.add_job(
        _execute_job,
        "cron",
        args=["weekly_follow_up_reports"],
        id="weekly_follow_up_reports",
        day_of_week="mon",
        hour=cfg.scheduler_weekly_report_hour,
        minute=0,
        replace_existing=True,
    )
    sched.add_job(
        _execute_job,
        "cron",
        args=["stale_data_warnings"],
        id="stale_data_warnings",
        hour=cfg.scheduler_weekly_report_hour,
        minute=30,
        replace_existing=True,
    )
    sched.add_job(
        _execute_job,
        "cron",
        args=["digest_delivery"],
        id="digest_delivery",
        hour=cfg.scheduler_digest_hour,
        minute=0,
        replace_existing=True,
    )
    interval_hours = max(1, cfg.classroom_term_progression_interval_hours)
    if cfg.classroom_term_progression_enabled:
        sched.add_job(
            _execute_job,
            "interval",
            args=["classroom_term_progression"],
            id="classroom_term_progression",
            hours=interval_hours,
            replace_existing=True,
        )
    sched.start()
    _scheduler = sched
    logger.info("APScheduler started with %d jobs", len(sched.get_jobs()))
    return True


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        if _scheduler.running:
            _scheduler.shutdown(wait=False)
        _scheduler = None


def run_job_now(job_id: str) -> dict:
    return _execute_job(job_id)


def scheduler_status(settings: Settings | None = None) -> dict:
    cfg = settings or get_settings()
    running = bool(_scheduler is not None and _scheduler.running)
    jobs = []
    if running and _scheduler is not None:
        for job in _scheduler.get_jobs():
            jobs.append(
                {
                    "id": job.id,
                    "next_run_time": job.next_run_time.isoformat() if job.next_run_time else None,
                    "last_run": _last_runs.get(job.id),
                }
            )
    else:
        for jid in JOB_IDS:
            jobs.append({"id": jid, "next_run_time": None, "last_run": _last_runs.get(jid)})
    return {
        "enabled": bool(cfg.scheduler_enabled and not cfg.is_testing),
        "running": running,
        "jobs": jobs,
    }
