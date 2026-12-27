"""Module 9 - academic reports and sharing.

A report is a snapshot of the evidence at the moment it was written: the
attention level and why, the marks, the target and the gap, the plan, the week,
the periodic tests and the mentor's follow-up notes. It is stored with its
payload so a report shared in November still reads the same in January, even
after the marks move.
"""
import json
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from app.services.faculty_scope import student_ids
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AcademicReport, FollowUpNote, NotificationEvent, ReportShare, ReportType, StudentProfile,
    Subject, User,
)
from app.services import academics, notes as notes_service, notifications, study_tasks, targets
from app.services.analysis import analyse_student
from app.services.assessment import course_assessments
from app.services.periodic_tests import list_tests


class ReportError(Exception):
    """A report request that cannot be carried out."""


def jsonable(value):
    """Anything stored in a report payload has to survive JSONB."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(item) for item in value]
    dump = getattr(value, "model_dump", None)
    if callable(dump):
        return jsonable(dump())
    return str(value)


def _student(db: Session, student_id: uuid.UUID) -> tuple[StudentProfile, User]:
    profile = db.get(StudentProfile, student_id)
    user = db.get(User, student_id)
    if profile is None or user is None:
        raise ReportError("Student not found.")
    return profile, user


def _term(db: Session, semester: int | None = None) -> str:
    term = academics.current_term(db, semester)
    if term is None:
        raise ReportError("No academic term is set up yet.")
    return term.name


def _sentence_list(items: list[str]) -> str:
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " and " + items[-1]


def individual_payload(db: Session, student_id: uuid.UUID, term: str) -> dict:
    profile, user = _student(db, student_id)
    settings = get_settings()
    analysis = analyse_student(db, student_id, term, profile.semester)
    gap = targets.gap_analysis(db, student_id, term, profile.semester)
    progress = study_tasks.progress(db, student_id)
    tests = list_tests(db, term=term, student_id=student_id, limit=10)
    published_notes = notes_service.student_feed(db, student_id)
    indicator = academics.attention_for(db, student_id, term)

    notes = db.execute(
        select(FollowUpNote, User)
        .join(User, User.id == FollowUpNote.faculty_id)
        .where(FollowUpNote.student_id == student_id)
        .order_by(FollowUpNote.created_at.desc())
        .limit(5)
    ).all()

    return {
        "student": {
            "id": str(user.id),
            "full_name": user.full_name,
            "roll_number": profile.roll_number,
            "semester": profile.semester,
        },
        "term": term,
        "attention": {
            "level": indicator.level if indicator else analysis.level,
            "score": round(indicator.score, 1) if indicator else round(analysis.score, 1),
            "reasons": list(indicator.reasons) if indicator and indicator.reasons else list(analysis.reasons),
        },
        "average_percent": analysis.average_percent,
        "credit_weighted_percent": analysis.credit_weighted_percent,
        "attendance_percent": analysis.attendance_percent,
        "target": {
            "target_percentage": gap.target_percentage,
            "current_percent": gap.current_percent,
            "gap_points": gap.gap_points,
            "grade_now": gap.grade_now,
            "grade_at_target": gap.grade_at_target,
            "statement": gap.statement,
            "blockers": list(gap.blockers),
            "is_explicit": gap.is_explicit,
        },
        "courses": [
            {
                "subject_code": course.subject_code,
                "subject_name": course.subject_name,
                "credits": course.credits,
                "percent": course.percent,
                "grade": course.grade,
                "is_pass": course.is_pass,
                "attendance_percent": course.attendance_percent,
                "cie_marks": course.cie_marks,
                "cie_max": course.cie_max,
                "see_marks": course.see_marks,
                "see_max": course.see_max,
                "remarks": course.remarks,
            }
            for course in academics.course_rows(db, student_id, term, profile.semester)
        ],
        "plan": jsonable(academics.latest_plan(db, student_id, term)),
        "week": {
            "completion_rate": progress.get("completion_rate"),
            "streak": progress.get("streak_days"),
            "due": progress.get("due"),
            "counts": progress.get("counts"),
            "minutes_planned": progress.get("week", {}).get("planned_minutes"),
            "minutes_completed": progress.get("week", {}).get("completed_minutes"),
            "difficulty": progress.get("difficulty"),
            "per_subject": jsonable(progress.get("per_subject")),
        },
        "periodic_tests": tests["tests"],
        "notes_available": published_notes["count"],
        "follow_up": [
            {
                "note": note.note,
                "faculty_name": faculty.full_name,
                "created_at": note.created_at.isoformat() if note.created_at else None,
                "next_review_on": note.next_review_on.isoformat() if note.next_review_on else None,
            }
            for note, faculty in notes
        ],
        "policy": {
            "pass_percent": settings.pass_percent,
            "attendance_floor_percent": settings.attendance_floor_percent,
        },
    }


def individual_summary(payload: dict) -> tuple[str, str]:
    student = payload["student"]
    attention = payload["attention"]
    average = payload["average_percent"]
    attendance = payload["attendance_percent"]
    target = payload["target"]
    failing = [course["subject_code"] for course in payload["courses"] if course.get("is_pass") is False]
    thin_attendance = [
        course["subject_code"]
        for course in payload["courses"]
        if course.get("attendance_percent") is not None
        and course["attendance_percent"] < payload["policy"]["attendance_floor_percent"]
    ]

    parts: list[str] = []
    if average is not None:
        parts.append(
            f"{student['full_name']} ({student['roll_number']}) is averaging {average:.1f}% across the "
            f"semester {student['semester']} courses, which puts the attention level at "
            f"{attention['level']} with a score of {attention['score']:.0f} out of 100."
        )
    else:
        parts.append(
            f"{student['full_name']} ({student['roll_number']}) has no marks imported yet, so the "
            "report records the position but cannot score it."
        )
    if failing:
        parts.append(f"Below the pass mark in {_sentence_list(failing)}.")
    if thin_attendance:
        parts.append(
            f"Attendance is under the {payload['policy']['attendance_floor_percent']:.0f}% rule in "
            f"{_sentence_list(thin_attendance)}"
            + (f", and the overall figure is {attendance:.0f}%." if attendance is not None else ".")
        )
    elif attendance is not None:
        parts.append(f"Attendance is {attendance:.0f}%, inside the college rule.")
    parts.append(target["statement"])

    recommendations: list[str] = []
    for priority in (payload.get("plan") or {}).get("priorities", [])[:3]:
        actions = priority.get("recommended_actions") or []
        first = actions[0] if actions else "work through the current unit with the faculty notes"
        recommendations.append(f"{priority['subject_code']} {priority['subject']}: {first}")
    if payload["week"].get("completion_rate") is not None:
        rate = payload["week"]["completion_rate"]
        if rate < 60:
            recommendations.append(
                f"The study week is being completed at {rate:.0f}%. Cut the week down to what is "
                "actually being finished rather than leaving sessions to be marked missed."
            )
        else:
            recommendations.append(f"The study week is being completed at {rate:.0f}%. Keep the shape of it.")
    upcoming = [test for test in payload["periodic_tests"] if not test.get("mine")]
    if upcoming:
        recommendations.append(
            f"{upcoming[0]['subject_code']} {upcoming[0]['title']} is scheduled for "
            f"{upcoming[0]['scheduled_on']}."
        )
    if not recommendations:
        recommendations.append("Import this term's marks so the plan and the report have evidence to work from.")
    return " ".join(parts), "\n".join(f"- {line}" for line in recommendations)


def _store(
    db: Session,
    *,
    report_type: ReportType,
    term: str,
    generated_by: uuid.UUID,
    summary: str,
    recommendations: str | None,
    payload: dict,
    student_id: uuid.UUID | None,
) -> AcademicReport:
    report = AcademicReport(
        student_id=student_id,
        generated_by=generated_by,
        report_type=report_type,
        term=term,
        summary=summary,
        recommendations=recommendations,
        payload=payload,
        generated_at=datetime.now(timezone.utc),
    )
    db.add(report)
    db.commit()
    return report


def generate_individual(
    db: Session, student_id: uuid.UUID, term: str | None, generated_by: uuid.UUID
) -> dict:
    profile, _ = _student(db, student_id)
    term = term or _term(db, profile.semester)
    payload = individual_payload(db, student_id, term)
    summary, recommendations = individual_summary(payload)
    report = _store(
        db,
        report_type=ReportType.INDIVIDUAL,
        term=term,
        generated_by=generated_by,
        summary=summary,
        recommendations=recommendations,
        payload=jsonable(payload),
        student_id=student_id,
    )
    return report_out(db, report)


def group_payload(db: Session, term: str, semester: int | None, *, faculty_id: uuid.UUID) -> dict:
    settings = get_settings()
    rows = db.execute(
        select(StudentProfile, User).join(User, User.id == StudentProfile.user_id)
        .where(StudentProfile.mentor_id == faculty_id)
    ).all()
    students: list[dict] = []
    subject_failures: dict[str, dict] = {}
    for profile, user in rows:
        if semester is not None and profile.semester != semester:
            continue
        courses = academics.course_rows(db, user.id, term, profile.semester)
        scored = [course for course in courses if course.total_max]
        marks = [course.percent for course in scored if course.percent is not None]
        attendance = [
            course.attendance_percent
            for course in scored
            if course.attendance_percent is not None
        ]
        attention = academics.attention_for(db, user.id, term)
        failing = [course for course in scored if not course.is_pass]
        for course in failing:
            entry = subject_failures.setdefault(
                course.subject_code,
                {"subject_code": course.subject_code, "subject_name": course.subject_name, "students": 0},
            )
            entry["students"] += 1
        students.append(
            {
                "student_id": str(user.id),
                "full_name": user.full_name,
                "roll_number": profile.roll_number,
                "semester": profile.semester,
                "average_percent": round(sum(marks) / len(marks), 1) if marks else None,
                "attendance_percent": round(sum(attendance) / len(attendance), 1)
                if attendance
                else None,
                "attention_level": attention.level if attention else "OK",
                "attention_score": attention.score if attention else None,
                "failed_courses": [course.subject_code for course in failing],
                "open_tasks": academics.task_counts(db, user.id).pending,
            }
        )
    students.sort(key=lambda row: (
        row["attention_level"] != "CRITICAL",
        row["attention_level"] != "WATCH",
        row["attention_level"] == "INSUFFICIENT_DATA",
    ))
    levels = {"CRITICAL": 0, "WATCH": 0, "REGULAR": 0, "OK": 0, "INSUFFICIENT_DATA": 0}
    for row in students:
        levels[row["attention_level"]] = levels.get(row["attention_level"], 0) + 1
    return {
        "term": term,
        "semester": semester,
        "generated_on": date.today().isoformat(),
        "count": len(students),
        "levels": levels,
        "students": students,
        "weakest_subjects": sorted(
            subject_failures.values(), key=lambda row: row["students"], reverse=True
        )[:5],
        "policy": {
            "pass_percent": settings.pass_percent,
            "attendance_floor_percent": settings.attendance_floor_percent,
        },
    }


def group_summary(payload: dict) -> tuple[str, str]:
    levels = payload["levels"]
    total = payload["count"]
    if not total:
        return "No students are set up for this term yet.", ""
    clear = levels.get("OK", 0) + levels.get("REGULAR", 0)
    parts = [
        f"{total} student(s) in the register for {payload['term']}: {levels.get('CRITICAL', 0)} critical, "
        f"{levels.get('WATCH', 0)} on watch and {clear} on track"
        + (f" ({levels.get('INSUFFICIENT_DATA', 0)} with insufficient data)" if levels.get("INSUFFICIENT_DATA") else "")
        + "."
    ]
    weakest = payload["weakest_subjects"]
    if weakest:
        listed = ", ".join(
            f"{row['subject_code']} ({row['students']} student(s))" for row in weakest[:3]
        )
        parts.append(f"The subjects carrying the most failures are {listed}.")
    flagged = [row for row in payload["students"] if row["attention_level"] in {"CRITICAL", "WATCH"}]
    if flagged:
        names = ", ".join(row["roll_number"] for row in flagged[:6])
        parts.append(f"Start the follow-up with {names}.")
    recommendations = [
        f"Schedule a periodic test in {row['subject_code']} for the {row['students']} student(s) below the pass mark."
        for row in weakest[:2]
    ]
    recommendations.append("Write unit notes for the flagged subjects so the plan has something to point at.")
    return " ".join(parts), "\n".join(f"- {line}" for line in recommendations)


def generate_group(
    db: Session, term: str | None, generated_by: uuid.UUID, semester: int | None = None
) -> dict:
    term = term or _term(db, semester)
    payload = group_payload(db, term, semester, faculty_id=generated_by)
    summary, recommendations = group_summary(payload)
    report = _store(
        db,
        report_type=ReportType.GROUP,
        term=term,
        generated_by=generated_by,
        summary=summary,
        recommendations=recommendations,
        payload=jsonable(payload),
        student_id=None,
    )
    return report_out(db, report)


def generate_progress(
    db: Session, student_id: uuid.UUID, term: str | None, generated_by: uuid.UUID
) -> dict:
    profile, user = _student(db, student_id)
    term = term or _term(db, profile.semester)
    progress = study_tasks.progress(db, student_id)
    history = study_tasks.history(db, student_id, limit=20)
    tests = list_tests(db, term=term, student_id=student_id, limit=10)
    payload = {
        "student": {
            "id": str(user.id),
            "full_name": user.full_name,
            "roll_number": profile.roll_number,
            "semester": profile.semester,
        },
        "term": term,
        "progress": progress,
        "recent_check_ins": history,
        "periodic_tests": tests["tests"],
    }
    rate = progress.get("completion_rate")
    counts = progress.get("counts", {})
    week = progress.get("week", {})
    parts = [
        f"{user.full_name} has completed {counts.get('done', 0) + counts.get('recovered', 0)} of "
        f"{progress.get('due', 0)} tasks that came due"
        + (f", a completion rate of {rate:.0f}%" if rate is not None else "")
        + f", with a clean-day streak of {progress.get('streak_days', 0)}."
    ]
    if week:
        parts.append(
            f"{week.get('completed_minutes', 0)} minutes were studied this week against "
            f"{week.get('planned_minutes', 0)} planned."
        )
    if counts.get("missed"):
        parts.append(
            f"{counts['missed']} task(s) were missed and are waiting for recovery."
        )
    recommendations = []
    if rate is not None and rate < 60:
        recommendations.append("Build a shorter week: fewer sessions that get finished beat a full one that does not.")
    if counts.get("missed"):
        recommendations.append("Run the recovery pass so missed work lands in the days that still have room.")
    if not recommendations:
        recommendations.append("Keep the current week shape and check in daily.")
    report = _store(
        db,
        report_type=ReportType.PROGRESS,
        term=term,
        generated_by=generated_by,
        summary=" ".join(parts),
        recommendations="\n".join(f"- {line}" for line in recommendations),
        payload=jsonable(payload),
        student_id=student_id,
    )
    return report_out(db, report)


def report_out(db: Session, report: AcademicReport) -> dict:
    student = db.get(User, report.student_id) if report.student_id else None
    author = db.get(User, report.generated_by)
    shares = db.scalars(
        select(ReportShare).where(ReportShare.report_id == report.id)
    ).all()
    shared_with = []
    for share in shares:
        person = db.get(User, share.shared_with_id)
        shared_with.append(
            {
                "user_id": str(share.shared_with_id),
                "full_name": person.full_name if person else "",
                "shared_at": share.shared_at.isoformat() if share.shared_at else None,
                "viewed_at": share.viewed_at.isoformat() if share.viewed_at else None,
            }
        )
    payload = report.payload or {}
    if "periodic_tests" in payload:
        # Phase 7 snapshots stored a class summary and, in some targeted tests,
        # other students' roll numbers. Preserve the stored version, but redact
        # those derived fields when displaying older or new individual reports.
        payload = {**payload, "periodic_tests": [
            {k: v for k, v in entry.items() if k not in ("summary", "rationale")}
            for entry in (payload.get("periodic_tests") or [])
        ]}
    return {
        "id": str(report.id),
        "report_type": report.report_type.value,
        "term": report.term,
        "student_id": str(report.student_id) if report.student_id else None,
        "student_name": student.full_name if student else None,
        "generated_by": author.full_name if author else "",
        "generated_at": report.generated_at.isoformat() if report.generated_at else None,
        "shared_at": report.shared_at.isoformat() if report.shared_at else None,
        "summary": report.summary,
        "recommendations": report.recommendations,
        "payload": payload,
        "shared_with": shared_with,
    }


def report_is_in_scope(report: AcademicReport, permitted: set[uuid.UUID]) -> bool:
    if report.student_id is not None:
        return report.student_id in permitted
    # Group reports carry a frozen payload. Don't show a historical snapshot
    # or its summary if it contains a student no longer in the current roster.
    rows = (report.payload or {}).get("students")
    if not isinstance(rows, list):
        return False
    try:
        return all(uuid.UUID(row["student_id"]) in permitted for row in rows)
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def faculty_report(db: Session, report_id: uuid.UUID, faculty_id: uuid.UUID) -> AcademicReport | None:
    report = db.get(AcademicReport, report_id)
    if report is None or report.generated_by != faculty_id:
        return None
    return report if report_is_in_scope(report, set(db.scalars(student_ids(faculty_id)))) else None


def list_reports(
    db: Session,
    *,
    faculty_id: uuid.UUID,
    student_id: uuid.UUID | None = None,
    limit: int = 30,
) -> dict:
    query = select(AcademicReport).where(AcademicReport.generated_by == faculty_id)
    if student_id is not None:
        query = query.where(AcademicReport.student_id == student_id)
    permitted = set(db.scalars(student_ids(faculty_id)))
    rows = []
    for report in db.scalars(query.order_by(AcademicReport.generated_at.desc()).execution_options(yield_per=100)):
        if not report_is_in_scope(report, permitted):
            continue
        rows.append(report)
        if len(rows) >= limit:
            break
    out = []
    for report in rows:
        student = db.get(User, report.student_id) if report.student_id else None
        out.append(
            {
                "id": str(report.id),
                "report_type": report.report_type.value,
                "term": report.term,
                "student_id": str(report.student_id) if report.student_id else None,
                "student_name": student.full_name if student else None,
                "generated_at": report.generated_at.isoformat() if report.generated_at else None,
                "summary": report.summary,
                "shared": bool(report.shared_at),
            }
        )
    return {"count": len(out), "reports": out}


def student_reports(db: Session, student_id: uuid.UUID, limit: int = 20) -> dict:
    """Reports a mentor has shared with this student, plus the student's own view."""
    shared = db.execute(
        select(AcademicReport, ReportShare)
        .join(ReportShare, ReportShare.report_id == AcademicReport.id)
        .where(ReportShare.shared_with_id == student_id)
        .order_by(AcademicReport.generated_at.desc())
        .limit(limit)
    ).all()
    for _report, share in shared:
        if share.viewed_at is None:
            share.viewed_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "count": len(shared),
        "reports": [report_out(db, report) for report, _share in shared],
    }


def share_report(db: Session, report_id: uuid.UUID, *, actor_id: uuid.UUID) -> dict:
    report = db.get(AcademicReport, report_id)
    if report is None:
        raise ReportError("That report no longer exists.")
    if report.student_id is None:
        raise ReportError(
            "A class report covers several students, so it is not shared with one of them. "
            "Generate an individual report to share."
        )
    existing = db.scalar(
        select(ReportShare).where(
            ReportShare.report_id == report.id, ReportShare.shared_with_id == report.student_id
        )
    )
    now = datetime.now(timezone.utc)
    if existing is None:
        db.add(ReportShare(report_id=report.id, shared_with_id=report.student_id, shared_at=now))
    report.shared_at = report.shared_at or now
    notifications.notify(
        db,
        recipient_id=report.student_id,
        event_type=NotificationEvent.REPORT,
        title=f"A report was shared with you for {report.term}",
        body=report.summary[:400],
        report_id=report.id,
    )
    db.commit()
    student_user = db.get(User, report.student_id)
    if student_user is not None:
        prefs = student_user.preferences if isinstance(student_user.preferences, dict) else {}
        if prefs.get("email_notifications", True):
            from app.services import email_adapter

            email_adapter.send_email(
                to_email=student_user.email,
                subject=f"AXIOM Report Shared · {report.term}",
                body=f"Hello {student_user.full_name},\n\n{report.summary}\n",
                category="report",
            )
    return report_out(db, report)
