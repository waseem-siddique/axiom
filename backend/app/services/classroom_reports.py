"""Deterministic classroom follow-up snapshots and sharing."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AcademicTerm, Classroom, ClassroomEnrollment, ClassroomPost, ClassroomPostKind,
    FollowUpReport, InterventionPlan, NotificationEvent, PeriodicTest, PeriodicTestKind,
    PeriodicTestResult, StudentClassification, StudentProfile, StudyTask, Subject,
    TaskStatus, User,
)
from app.services import notifications


def current_period(today: date | None = None) -> tuple[str, date, date]:
    today = today or date.today()
    iso = today.isocalendar()
    start = date.fromisocalendar(iso.year, iso.week, 1)
    return f"{iso.year}-W{iso.week:02d}", start, start + timedelta(days=6)


def period_bounds(period: str) -> tuple[date, date]:
    try:
        year_text, week_text = period.split("-W", 1)
        start = date.fromisocalendar(int(year_text), int(week_text), 1)
    except (ValueError, TypeError):
        raise ValueError("Period must use ISO week format YYYY-Www") from None
    return start, start + timedelta(days=6)


def _report_dict(row: FollowUpReport) -> dict:
    return {
        "id": str(row.id),
        "classroom_id": str(row.classroom_id),
        "period": row.period,
        "generated_at": row.generated_at.isoformat(),
        "summary": row.summary,
        "payload": row.payload,
        "shared_at": row.shared_at.isoformat() if row.shared_at else None,
    }


def generate_classroom_report(
    db: Session,
    classroom: Classroom,
    *,
    period: str | None = None,
) -> dict:
    period = period or current_period()[0]
    start, end = period_bounds(period)
    existing = db.scalar(select(FollowUpReport).where(
        FollowUpReport.classroom_id == classroom.id,
        FollowUpReport.period == period,
    ))
    if existing is not None:
        return _report_dict(existing)

    subject = db.get(Subject, classroom.subject_id)
    term = db.get(AcademicTerm, classroom.term_id)
    enrollments = db.scalars(select(ClassroomEnrollment).where(
        ClassroomEnrollment.classroom_id == classroom.id
    )).all()
    current = db.execute(
        select(StudentClassification, StudentProfile, User)
        .join(StudentProfile, StudentProfile.user_id == StudentClassification.student_id)
        .join(User, User.id == StudentClassification.student_id)
        .where(
            StudentClassification.classroom_id == classroom.id,
            StudentClassification.is_current.is_(True),
        )
        .order_by(StudentProfile.roll_number)
    ).all()
    distribution = {"CRITICAL": 0, "WATCH": 0, "REGULAR": 0, "INSUFFICIENT_DATA": 0}
    scores: list[float] = []
    students: list[dict] = []
    baseline_scores: list[float] = []
    paired_current_scores: list[float] = []
    for classification, profile, user in current:
        distribution[classification.band.value] = distribution.get(classification.band.value, 0) + 1
        score = float(classification.score) if classification.score is not None else None
        if score is not None:
            scores.append(score)
        evidence = classification.contributions or {}
        contribution = (evidence.get("subjects") or [{}])[0]
        baseline = next((item for item in contribution.get("assessments", [])
                         if item.get("assessment") == "BASELINE" and item.get("present")), None)
        baseline_percent = float(baseline["percent"]) if baseline and baseline.get("percent") is not None else None
        if baseline_percent is not None:
            baseline_scores.append(baseline_percent)
            if score is not None:
                paired_current_scores.append(score)
        students.append({
            "student_id": str(user.id),
            "full_name": user.full_name,
            "roll_number": profile.roll_number,
            "band": classification.band.value,
            "score": score,
            "rank": classification.rank,
            "reason": evidence.get("reason", ""),
            "trend_signal": evidence.get("trend_signal"),
            "baseline_percent": baseline_percent,
        })

    tests = db.execute(
        select(PeriodicTest, PeriodicTestResult, StudentProfile, User)
        .join(PeriodicTestResult, PeriodicTestResult.test_id == PeriodicTest.id)
        .join(StudentProfile, StudentProfile.user_id == PeriodicTestResult.student_id)
        .join(User, User.id == PeriodicTestResult.student_id)
        .where(
            PeriodicTest.classroom_id == classroom.id,
            PeriodicTest.scheduled_on >= start,
            PeriodicTest.scheduled_on <= end,
            PeriodicTest.kind.in_([PeriodicTestKind.TOPIC, PeriodicTestKind.UNIT, PeriodicTestKind.FOLLOWUP]),
        )
        .order_by(PeriodicTest.scheduled_on, StudentProfile.roll_number)
    ).all()
    test_results: list[dict] = []
    improvements: list[dict] = []
    unit_improvements: list[dict] = []
    remaining_weak: dict[str, dict] = {}
    threshold = get_settings().pass_percent
    for test, result, profile, user in tests:
        after = float(result.marks) * 100 / float(test.max_marks) if result.marks is not None else None
        before = float(result.baseline_percent) if result.baseline_percent is not None else None
        change = round(after - before, 1) if after is not None and before is not None else None
        topic_label = test.syllabus_scope or (f"Unit {test.unit_ref}" if test.unit_ref else test.title)
        gap_closed = before is not None and after is not None and before < threshold <= after
        result_row = {
            "test_id": str(test.id), "title": test.title, "kind": test.kind.value,
            "student_id": str(user.id), "full_name": user.full_name,
            "roll_number": profile.roll_number, "unit_ref": test.unit_ref,
            "topic_id": str(test.topic_id) if test.topic_id else None,
            "focus": topic_label, "scheduled_on": test.scheduled_on.isoformat(),
            "before_percent": before, "after_percent": round(after, 1) if after is not None else None,
            "change": change, "gap_closed": gap_closed if before is not None and after is not None else None,
        }
        test_results.append(result_row)
        if test.kind is PeriodicTestKind.TOPIC and change is not None:
            improvements.append(result_row)
        elif test.kind is PeriodicTestKind.UNIT and change is not None:
            unit_improvements.append(result_row)

    # Remaining weaknesses use each student's latest corresponding unit/topic
    # test across history, even if that test predates this reporting week.
    all_test_rows = db.execute(
        select(PeriodicTest, PeriodicTestResult, StudentProfile, User)
        .join(PeriodicTestResult, PeriodicTestResult.test_id == PeriodicTest.id)
        .join(StudentProfile, StudentProfile.user_id == PeriodicTestResult.student_id)
        .join(User, User.id == PeriodicTestResult.student_id)
        .where(
            PeriodicTest.classroom_id == classroom.id,
            PeriodicTest.kind.in_([PeriodicTestKind.TOPIC, PeriodicTestKind.UNIT, PeriodicTestKind.FOLLOWUP]),
            PeriodicTestResult.marks.is_not(None),
        )
        .order_by(PeriodicTest.scheduled_on.desc(), PeriodicTest.created_at.desc())
    ).all()
    seen_areas: set[tuple[str, str, str]] = set()
    for test, result, profile, user in all_test_rows:
        area = str(test.topic_id) if test.kind is PeriodicTestKind.TOPIC and test.topic_id else (test.unit_ref or "")
        key = (str(user.id), test.kind.value, area)
        if not area or key in seen_areas:
            continue
        seen_areas.add(key)
        percent = float(result.marks) * 100 / float(test.max_marks)
        if percent >= threshold:
            continue
        topic_label = test.syllabus_scope or (f"Unit {test.unit_ref}" if test.unit_ref else test.title)
        remaining_weak["|".join(key)] = {
            "student_id": str(user.id), "full_name": user.full_name,
            "roll_number": profile.roll_number, "kind": test.kind.value,
            "unit_ref": test.unit_ref,
            "topic_id": str(test.topic_id) if test.topic_id else None,
            "focus": topic_label, "latest_percent": round(percent, 1),
            "test_id": str(test.id), "tested_on": test.scheduled_on.isoformat(),
        }

    task_counts = {status.value: 0 for status in TaskStatus}
    task_rows = db.execute(
        select(StudyTask.status)
        .join(InterventionPlan, InterventionPlan.id == StudyTask.plan_id)
        .where(
            InterventionPlan.classroom_id == classroom.id,
            StudyTask.task_date >= start,
            StudyTask.task_date <= end,
        )
    ).all()
    for (task_status,) in task_rows:
        task_counts[task_status.value] = task_counts.get(task_status.value, 0) + 1

    average_score = round(sum(scores) / len(scores), 1) if scores else None
    average_baseline = round(sum(baseline_scores) / len(baseline_scores), 1) if baseline_scores else None
    average_current_for_baseline = (
        round(sum(paired_current_scores) / len(paired_current_scores), 1)
        if paired_current_scores else None
    )
    change_since_baseline = (
        round(average_current_for_baseline - average_baseline, 1)
        if average_current_for_baseline is not None and average_baseline is not None else None
    )
    critical_count = distribution["CRITICAL"]
    recorded = sum(row["after_percent"] is not None for row in test_results)
    done = task_counts[TaskStatus.DONE.value] + task_counts[TaskStatus.RECOVERED.value]
    missed = task_counts[TaskStatus.MISSED.value]
    subject_name = subject.subject_name if subject else "classroom subject"
    summary = (
        f"{period}: {critical_count} of {len(enrollments)} enrolled students are currently critical in {subject_name}. "
        f"{recorded} classroom test result(s) were recorded; {done} weekly task(s) were completed or recovered and {missed} were missed."
    )
    payload = {
        "mode": "deterministic",
        "mode_reason": "Classroom follow-up reports are generated from stored classroom records; no model call is needed.",
        "classroom_id": str(classroom.id), "subject_code": subject.subject_code if subject else "",
        "subject_name": subject_name, "term": term.name if term else "", "period": period,
        "period_start": start.isoformat(), "period_end": end.isoformat(),
        "cohort_size": len(enrollments), "classified_count": len(current),
        "distribution": distribution, "average_score": average_score,
        "progress_since_baseline": {
            "students_with_baseline": len(baseline_scores),
            "average_baseline_percent": average_baseline,
            "average_current_percent": average_current_for_baseline,
            "average_change_points": change_since_baseline,
        },
        "students": students, "weekly_test_results": test_results,
        "topic_improvement": improvements,
        "unit_improvement": unit_improvements,
        "remaining_weak_areas": list(remaining_weak.values()),
        "weekly_task_progress": {
            "done_or_recovered": done, "missed": missed,
            "pending": task_counts[TaskStatus.PENDING.value], "by_status": task_counts,
        },
    }
    report = FollowUpReport(
        classroom_id=classroom.id, period=period, payload=payload, summary=summary,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return _report_dict(report)


def list_classroom_reports(db: Session, classroom: Classroom, *, shared_only: bool = False) -> list[dict]:
    query = select(FollowUpReport).where(FollowUpReport.classroom_id == classroom.id)
    if shared_only:
        query = query.where(FollowUpReport.shared_at.is_not(None))
    rows = db.scalars(query.order_by(FollowUpReport.generated_at.desc())).all()
    return [_report_dict(row) for row in rows]


def share_classroom_report(db: Session, classroom: Classroom, report_id: uuid.UUID) -> dict:
    report = db.scalar(select(FollowUpReport).where(
        FollowUpReport.id == report_id,
        FollowUpReport.classroom_id == classroom.id,
    ))
    if report is None:
        raise LookupError("Follow-up report not found")
    if report.shared_at is None:
        post = ClassroomPost(
            classroom_id=classroom.id,
            author_id=classroom.owner_id,
            kind=ClassroomPostKind.ANNOUNCEMENT,
            title=f"Weekly follow-up report · {report.period}",
            body=report.summary,
            attachment_ref=str(report.id),
        )
        db.add(post)
        recipient_ids = list(db.scalars(select(ClassroomEnrollment.student_id).where(
            ClassroomEnrollment.classroom_id == classroom.id
        )).all())
        notifications.notify_many(
            db,
            recipient_ids=recipient_ids,
            event_type=NotificationEvent.FOLLOW_UP,
            title=f"Classroom follow-up report · {report.period}",
            body=report.summary,
        )
        report.shared_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(report)
        from app.models import User as UserModel
        from app.services import email_adapter

        for u in db.scalars(select(UserModel).where(UserModel.id.in_(recipient_ids))).all():
            prefs = u.preferences if isinstance(u.preferences, dict) else {}
            if prefs.get("email_notifications", True):
                email_adapter.send_email(
                    to_email=u.email,
                    subject=f"AXIOM Follow-Up · {report.period}",
                    body=f"Hello {u.full_name},\n\n{report.summary}\n",
                    category="follow_up",
                )
    return _report_dict(report)
