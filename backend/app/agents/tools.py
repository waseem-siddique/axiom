"""Typed tool wrappers around AXIOM's deterministic domain services."""
from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.agents.registry import ToolContext, ToolExecutionError, ToolRegistry, ToolSpec
from app.models import (
    AcademicRecord, AcademicTerm, ClassificationBand, Classroom, ClassroomEnrollment,
    ClassroomResource, FollowUpNote, InterventionPlan, NotificationEvent, PeriodicTest,
    PeriodicTestKind, PeriodicTestResult, PlanPriority, RevisionTrigger, Role,
    StudentClassification, StudentProfile, Subject, SubjectNote, SyllabusTopic, TopicKind, User,
)
from app.services import (
    academics, classroom_reports, data_quality, notes as notes_service, notifications,
    periodic_tests, planner, study_plan, study_tasks, targets,
)
from app.services.analysis import analyse_student
from app.services.assessment import course_assessments
from app.services.reports import jsonable


# --------------------------------------------------------------------------- #
# Argument schemas
# --------------------------------------------------------------------------- #
class StudentScopeArgs(BaseModel):
    student_id: uuid.UUID | None = None
    classroom_id: uuid.UUID | None = None


class ClassroomScopeArgs(BaseModel):
    classroom_id: uuid.UUID | None = None


class SearchSyllabusArgs(BaseModel):
    query: str = Field(min_length=1, max_length=400)
    subject_id: uuid.UUID | None = None
    classroom_id: uuid.UUID | None = None
    top_k: int = Field(default=5, ge=1, le=10)


class SubjectUnitsArgs(BaseModel):
    subject_id: uuid.UUID | None = None
    classroom_id: uuid.UUID | None = None


class NotesArgs(BaseModel):
    subject_id: uuid.UUID | None = None
    classroom_id: uuid.UUID | None = None
    student_id: uuid.UUID | None = None


class PeriodicTestsArgs(BaseModel):
    classroom_id: uuid.UUID | None = None
    student_id: uuid.UUID | None = None
    subject_id: uuid.UUID | None = None


class CreatePlanVersionArgs(BaseModel):
    student_id: uuid.UUID | None = None
    classroom_id: uuid.UUID | None = None
    confirm: bool = False


class CreateStudyWeekArgs(BaseModel):
    student_id: uuid.UUID | None = None
    classroom_id: uuid.UUID | None = None
    week_start: date | None = None
    confirm: bool = False


class RecoverTasksArgs(BaseModel):
    student_id: uuid.UUID | None = None
    classroom_id: uuid.UUID | None = None
    week_start: date | None = None
    confirm: bool = False


class GenerateFollowUpArgs(BaseModel):
    classroom_id: uuid.UUID | None = None
    period: str | None = None
    confirm: bool = False


class WriteFollowUpNoteArgs(BaseModel):
    student_id: uuid.UUID | None = None
    classroom_id: uuid.UUID | None = None
    note: str = Field(min_length=3, max_length=4000)
    next_review_on: date | None = None
    confirm: bool = False


class ScanQualityArgs(BaseModel):
    term: str | None = None
    classroom_id: uuid.UUID | None = None
    confirm: bool = False


class SendNoticeArgs(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    body: str = Field(min_length=2, max_length=2000)
    classroom_id: uuid.UUID | None = None
    student_id: uuid.UUID | None = None
    only_critical: bool = False
    confirm: bool = False


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _student_term(ctx: ToolContext, student_id: uuid.UUID, classroom: Classroom | None) -> tuple[str, int]:
    profile = ctx.db.get(StudentProfile, student_id)
    if profile is None:
        raise ToolExecutionError("Student profile not found.")
    if classroom is not None:
        term = ctx.db.get(AcademicTerm, classroom.term_id)
        if term is not None:
            return term.name, classroom.semester
    term = academics.current_term(ctx.db, profile.semester)
    if term is None:
        raise ToolExecutionError("No active academic term is configured.")
    return term.name, profile.semester


def _record_codes(ctx: ToolContext, codes: list[str] | set[str]) -> None:
    for code in codes:
        if code:
            ctx.observed_subject_codes.add(code)


# --------------------------------------------------------------------------- #
# Read-only tools
# --------------------------------------------------------------------------- #
def _get_student_analysis(ctx: ToolContext, args: StudentScopeArgs) -> dict[str, Any]:
    student_id, classroom = ctx.resolve_student(args.student_id, args.classroom_id)
    term_name, semester = _student_term(ctx, student_id, classroom)
    analysis = analyse_student(ctx.db, student_id, term_name, semester)
    subjects = analysis.subjects
    if classroom is not None:
        subjects = [item for item in subjects if item.subject_id == classroom.subject_id]
    _record_codes(ctx, [item.subject_code for item in subjects])
    return jsonable({
        "student_id": str(student_id),
        "full_name": analysis.full_name,
        "roll_number": analysis.roll_number,
        "term": analysis.term,
        "semester": analysis.semester,
        "level": analysis.level,
        "risk": round(analysis.risk, 1),
        "average_percent": analysis.average_percent,
        "attendance_percent": analysis.attendance_percent,
        "reasons": analysis.reasons,
        "subjects": [
            {
                "subject_code": item.subject_code,
                "subject_name": item.subject_name,
                "percent": item.percent,
                "grade": item.grade,
                "is_pass": item.is_pass,
                "trend": item.trend,
                "risk": item.risk,
                "attendance_percent": item.attendance_percent,
                "attendance_short_by": item.attendance_short_by,
                "signals": [sig.detail for sig in item.ranked_signals],
            }
            for item in subjects
        ],
    })


def _get_student_marks(ctx: ToolContext, args: StudentScopeArgs) -> dict[str, Any]:
    student_id, classroom = ctx.resolve_student(args.student_id, args.classroom_id)
    term_name, semester = _student_term(ctx, student_id, classroom)
    rows = academics.course_rows(ctx.db, student_id, term_name, semester)
    if classroom is not None:
        rows = [
            row for row in rows
            if row.subject_code == (ctx.db.get(Subject, classroom.subject_id).subject_code)
        ]
    _record_codes(ctx, [row.subject_code for row in rows])
    items = [row.model_dump() for row in rows]
    if classroom is not None:
        baseline = ctx.db.scalar(select(AcademicRecord).where(
            AcademicRecord.student_id == student_id,
            AcademicRecord.subject_id == classroom.subject_id,
            AcademicRecord.term == term_name,
            AcademicRecord.assessment_type == "BASELINE",
        ))
        if baseline is not None and items:
            items[0]["baseline"] = {
                "marks": float(baseline.marks) if baseline.marks is not None else None,
                "max_marks": float(baseline.max_marks) if baseline.max_marks is not None else None,
            }
    return jsonable({"student_id": str(student_id), "term": term_name, "courses": items})


def _get_student_attendance(ctx: ToolContext, args: StudentScopeArgs) -> dict[str, Any]:
    student_id, classroom = ctx.resolve_student(args.student_id, args.classroom_id)
    term_name, semester = _student_term(ctx, student_id, classroom)
    results = course_assessments(ctx.db, student_id, term_name, semester)
    if classroom is not None:
        results = [item for item in results if item.subject_id == classroom.subject_id]
    _record_codes(ctx, [item.subject_code for item in results])
    return {
        "student_id": str(student_id),
        "term": term_name,
        "subjects": [
            {
                "subject_code": item.subject_code,
                "subject_name": item.subject_name,
                "attendance_percent": item.attendance_percent,
                "conducted": item.conducted_classes,
                "attended": item.attended_classes,
            }
            for item in results
        ],
    }


def _get_student_target(ctx: ToolContext, args: StudentScopeArgs) -> dict[str, Any]:
    student_id, classroom = ctx.resolve_student(args.student_id, args.classroom_id)
    term_name, semester = _student_term(ctx, student_id, classroom)
    gap = targets.gap_analysis(ctx.db, student_id, term_name, semester)
    _record_codes(ctx, [route.subject_code for route in gap.routes])
    return jsonable({
        "term": gap.term,
        "target_percentage": gap.target_percentage,
        "current_percent": gap.current_percent,
        "gap_points": gap.gap_points,
        "statement": gap.statement,
        "blockers": gap.blockers,
        "routes": [route.__dict__ for route in gap.routes],
    })


def _get_plan_history(ctx: ToolContext, args: StudentScopeArgs) -> dict[str, Any]:
    student_id, classroom = ctx.resolve_student(args.student_id, args.classroom_id)
    if classroom is not None:
        subject = ctx.db.get(Subject, classroom.subject_id)
        if subject:
            _record_codes(ctx, [subject.subject_code])
        plans = ctx.db.scalars(
            select(InterventionPlan)
            .where(
                InterventionPlan.classroom_id == classroom.id,
                InterventionPlan.student_id == student_id,
            )
            .order_by(InterventionPlan.version.desc())
            .limit(5)
        ).all()
        latest = plans[0] if plans else None
        priorities = []
        if latest:
            for prio in ctx.db.scalars(
                select(PlanPriority).where(PlanPriority.plan_id == latest.id).order_by(PlanPriority.priority_rank)
            ).all():
                topic = ctx.db.get(SyllabusTopic, prio.topic_id) if prio.topic_id else None
                priorities.append({
                    "rank": prio.priority_rank,
                    "focus_kind": prio.focus_kind,
                    "unit_ref": prio.unit_ref,
                    "topic": topic.topic_title if topic else None,
                    "reason": prio.reason,
                    "recommended_actions": list(prio.recommended_actions or []),
                })
        return jsonable({
            "classroom_id": str(classroom.id),
            "student_id": str(student_id),
            "latest_plan": {
                "id": str(latest.id),
                "version": latest.version,
                "status": latest.status.value,
                "model_name": latest.model_name,
                "evidence_summary": latest.evidence_summary,
                "explanation": latest.explanation,
                "priorities": priorities,
            } if latest else None,
            "versions": [{"id": str(p.id), "version": p.version, "status": p.status.value} for p in plans],
        })

    term_name, _sem = _student_term(ctx, student_id, None)
    latest = planner.latest_plan(ctx.db, student_id, term_name)
    if latest is None:
        return {"student_id": str(student_id), "latest_plan": None, "versions": []}
    detail = planner.plan_detail(ctx.db, latest)
    _record_codes(ctx, [item.subject_code for item in detail.priorities])
    return jsonable({"student_id": str(student_id), "latest_plan": detail.model_dump()})


def _get_study_tasks(ctx: ToolContext, args: StudentScopeArgs) -> dict[str, Any]:
    student_id, classroom = ctx.resolve_student(args.student_id, args.classroom_id)
    if classroom is not None:
        week = study_plan.read_week(ctx.db, student_id, None, classroom.id)
        if week:
            _record_codes(ctx, [row["subject_code"] for row in week.get("by_subject", [])])
        return jsonable({"classroom_id": str(classroom.id), "week": week})
    week = study_plan.read_week(ctx.db, student_id, None, None)
    tasks = study_tasks.list_tasks(ctx.db, student_id)
    return jsonable({"week": week, "tasks": tasks})


def _get_study_progress(ctx: ToolContext, args: StudentScopeArgs) -> dict[str, Any]:
    student_id, classroom = ctx.resolve_student(args.student_id, args.classroom_id)
    if classroom is not None:
        data = study_tasks.classroom_progress(ctx.db, student_id, classroom.id)
    else:
        data = study_tasks.progress(ctx.db, student_id)
    _record_codes(ctx, [item.get("subject_code", "") for item in data.get("per_subject", [])])
    return jsonable(data)


def _search_syllabus(ctx: ToolContext, args: SearchSyllabusArgs) -> dict[str, Any]:
    # Upgrade hook: if Phase 5 RAG service is installed, use vector/TF-IDF search!
    try:
        from app.services import rag as rag_service

        if hasattr(rag_service, "search_syllabus"):
            result = rag_service.search_syllabus(
                ctx.db,
                query=args.query,
                actor=ctx.actor,
                subject_id=args.subject_id,
                classroom_id=args.classroom_id or ctx.classroom_id,
                top_k=args.top_k,
            )
            citations = result.get("citations", [])
            ctx.observed_citations.extend(citations)
            _record_codes(ctx, [item.get("subject_code", "") for item in citations if item.get("subject_code")])
            return jsonable(result)
    except ImportError:
        pass

    # Deterministic SQL fallback before P5 RAG is added.
    classroom = ctx.resolve_classroom(args.classroom_id) if (args.classroom_id or ctx.classroom_id) else None
    target_subject_id = args.subject_id or (classroom.subject_id if classroom else None)
    terms = [token.lower() for token in args.query.split() if len(token) >= 2]
    query = select(SyllabusTopic, Subject).join(Subject, Subject.id == SyllabusTopic.subject_id)
    if target_subject_id is not None:
        query = query.where(SyllabusTopic.subject_id == target_subject_id)
    elif ctx.actor.role is Role.STUDENT:
        profile = ctx.db.get(StudentProfile, ctx.actor.id)
        if profile:
            query = query.where(Subject.programme_id == profile.programme_id)
    rows = ctx.db.execute(query.limit(200)).all()
    scored = []
    for topic, subject in rows:
        haystack = f"{subject.subject_code} {subject.subject_name} {topic.topic_title} {topic.content or ''}".lower()
        hits = sum(1 for token in terms if token in haystack)
        if hits or target_subject_id is not None:
            scored.append((hits, topic, subject))
    scored.sort(key=lambda item: (-item[0], item[2].subject_code, item[1].unit_no or 0))
    citations = []
    for hits, topic, subject in scored[: args.top_k]:
        _record_codes(ctx, [subject.subject_code])
        citations.append({
            "document": f"{subject.subject_code} {subject.subject_name}",
            "subject_id": str(subject.id),
            "subject_code": subject.subject_code,
            "unit_no": topic.unit_no,
            "topic_id": str(topic.id),
            "page": None,
            "heading": f"Unit {topic.unit_no} · {topic.topic_title}" if topic.unit_no else topic.topic_title,
            "snippet": (topic.content or topic.topic_title)[:280],
            "score": round(min(1.0, 0.25 + 0.15 * hits), 3),
        })
    ctx.observed_citations.extend(citations)
    return {
        "embedding_mode": "keyword_sql_fallback",
        "mode_reason": "Using R23 syllabus unit search; full chunk index activates in Phase 5.",
        "citations": citations,
    }


def _list_syllabus_units(ctx: ToolContext, args: SubjectUnitsArgs) -> dict[str, Any]:
    classroom = ctx.resolve_classroom(args.classroom_id) if (args.classroom_id or ctx.classroom_id) else None
    subject_id = args.subject_id or (classroom.subject_id if classroom else None)
    if subject_id is None:
        raise ToolExecutionError("Provide subject_id or classroom_id to list syllabus units.")
    subject = ctx.db.get(Subject, subject_id)
    if subject is None:
        raise ToolExecutionError("Subject not found.")
    _record_codes(ctx, [subject.subject_code])
    units = notes_service.units_for_subject(ctx.db, subject.id)
    return {"subject_id": str(subject.id), "subject_code": subject.subject_code, "subject_name": subject.subject_name, "units": units}


def _list_critical_students(ctx: ToolContext, args: ClassroomScopeArgs) -> dict[str, Any]:
    classroom = ctx.resolve_classroom(args.classroom_id)
    subject = ctx.db.get(Subject, classroom.subject_id)
    if subject:
        _record_codes(ctx, [subject.subject_code])
    rows = ctx.db.execute(
        select(StudentClassification, StudentProfile, User)
        .join(StudentProfile, StudentProfile.user_id == StudentClassification.student_id)
        .join(User, User.id == StudentClassification.student_id)
        .where(
            StudentClassification.classroom_id == classroom.id,
            StudentClassification.is_current.is_(True),
        )
        .order_by(StudentClassification.rank.nulls_last(), StudentProfile.roll_number)
    ).all()
    distribution = {band.value: 0 for band in ClassificationBand}
    critical = []
    for snap, profile, person in rows:
        distribution[snap.band.value] += 1
        if snap.band is ClassificationBand.CRITICAL:
            evidence = snap.contributions or {}
            critical.append({
                "student_id": str(person.id),
                "full_name": person.full_name,
                "roll_number": profile.roll_number,
                "score": float(snap.score) if snap.score is not None else None,
                "rank": snap.rank,
                "cohort_size": snap.cohort_size,
                "reason": evidence.get("reason", ""),
                "trend_signal": evidence.get("trend_signal"),
            })
    return {
        "classroom_id": str(classroom.id),
        "subject_code": subject.subject_code if subject else "",
        "subject_name": subject.subject_name if subject else "",
        "total_classified": len(rows),
        "distribution": distribution,
        "critical_students": critical,
    }


def _get_classification_evidence(ctx: ToolContext, args: StudentScopeArgs) -> dict[str, Any]:
    student_id, classroom = ctx.resolve_student(args.student_id, args.classroom_id)
    if classroom is None:
        raise ToolExecutionError("A classroom_id is required to read stored classroom classification evidence.")
    subject = ctx.db.get(Subject, classroom.subject_id)
    if subject:
        _record_codes(ctx, [subject.subject_code])
    snap = ctx.db.scalar(
        select(StudentClassification)
        .where(
            StudentClassification.classroom_id == classroom.id,
            StudentClassification.student_id == student_id,
            StudentClassification.is_current.is_(True),
        )
    )
    if snap is None:
        return {"classroom_id": str(classroom.id), "student_id": str(student_id), "computed": False}
    evidence = snap.contributions or {}
    return jsonable({
        "classroom_id": str(classroom.id),
        "student_id": str(student_id),
        "computed": True,
        "band": snap.band.value,
        "score": float(snap.score) if snap.score is not None else None,
        "rank": snap.rank if ctx.actor.role is not Role.STUDENT else None,
        "cohort_size": snap.cohort_size,
        "reason": evidence.get("reason", ""),
        "trend_signal": evidence.get("trend_signal"),
        "assessments_present": evidence.get("assessments_present", []),
        "assessment_count": evidence.get("assessment_count", 0),
        "subjects": evidence.get("subjects", []),
    })


def _list_notes(ctx: ToolContext, args: NotesArgs) -> dict[str, Any]:
    classroom = ctx.resolve_classroom(args.classroom_id) if (args.classroom_id or ctx.classroom_id) else None
    if ctx.actor.role is Role.STUDENT:
        feed = notes_service.student_feed(ctx.db, ctx.actor.id)
        resources = []
        if classroom is not None:
            resources = [
                {"id": str(r.id), "title": r.title, "kind": r.kind.value, "unit_ref": r.unit_ref}
                for r in ctx.db.scalars(select(ClassroomResource).where(ClassroomResource.classroom_id == classroom.id)).all()
            ]
        return jsonable({"notes_feed": feed, "classroom_resources": resources})

    subject_id = args.subject_id or (classroom.subject_id if classroom else None)
    data = notes_service.list_notes(ctx.db, subject_id=subject_id, author_id=None if subject_id else ctx.actor.id)
    followups = []
    if args.student_id or ctx.student_id:
        student_id, _ = ctx.resolve_student(args.student_id, classroom.id if classroom else None)
        followups = [
            {"id": str(row.id), "note": row.note, "next_review_on": row.next_review_on.isoformat() if row.next_review_on else None}
            for row in ctx.db.scalars(
                select(FollowUpNote).where(FollowUpNote.student_id == student_id).order_by(FollowUpNote.created_at.desc()).limit(10)
            ).all()
        ]
    return jsonable({"notes": data["notes"][:20], "follow_up_notes": followups})


def _list_periodic_tests(ctx: ToolContext, args: PeriodicTestsArgs) -> dict[str, Any]:
    classroom = ctx.resolve_classroom(args.classroom_id) if (args.classroom_id or ctx.classroom_id) else None
    if classroom is not None:
        subject = ctx.db.get(Subject, classroom.subject_id)
        if subject:
            _record_codes(ctx, [subject.subject_code])
        target_student = ctx.actor.id if ctx.actor.role is Role.STUDENT else (args.student_id or ctx.student_id)
        tests_query = select(PeriodicTest).where(PeriodicTest.classroom_id == classroom.id)
        if target_student is not None:
            tests_query = tests_query.join(PeriodicTestResult, PeriodicTestResult.test_id == PeriodicTest.id).where(
                PeriodicTestResult.student_id == target_student
            )
        tests = ctx.db.scalars(tests_query.order_by(PeriodicTest.scheduled_on.desc())).all()
        items = []
        for test in tests:
            res = None
            if target_student is not None:
                res = ctx.db.scalar(select(PeriodicTestResult).where(
                    PeriodicTestResult.test_id == test.id,
                    PeriodicTestResult.student_id == target_student,
                ))
            if res and res.marks is not None:
                if test.kind is PeriodicTestKind.TOPIC:
                    ctx.observed_topic_test = True
                elif test.kind is PeriodicTestKind.UNIT:
                    ctx.observed_unit_test = True
            pct = round(float(res.marks) * 100 / float(test.max_marks), 1) if res and res.marks is not None else None
            items.append({
                "id": str(test.id),
                "title": test.title,
                "kind": test.kind.value,
                "unit_ref": test.unit_ref,
                "topic_id": str(test.topic_id) if test.topic_id else None,
                "syllabus_scope": test.syllabus_scope,
                "scheduled_on": test.scheduled_on.isoformat(),
                "max_marks": float(test.max_marks),
                "student_percent": pct,
                "baseline_percent": float(res.baseline_percent) if res and res.baseline_percent is not None else None,
            })
        return {"classroom_id": str(classroom.id), "tests": items}

    target_student = ctx.actor.id if ctx.actor.role is Role.STUDENT else (args.student_id or ctx.student_id)
    return jsonable(periodic_tests.list_tests(
        ctx.db,
        faculty_id=ctx.actor.id if ctx.actor.role is Role.FACULTY and target_student is None else None,
        subject_id=args.subject_id,
        student_id=target_student,
        limit=20,
    ))


# --------------------------------------------------------------------------- #
# Mutating tools (require confirm=true)
# --------------------------------------------------------------------------- #
def _create_plan_version(ctx: ToolContext, args: CreatePlanVersionArgs) -> dict[str, Any]:
    student_id, classroom = ctx.resolve_student(args.student_id, args.classroom_id, write=True)
    if classroom is not None:
        try:
            plan = planner.generate_classroom_plan(
                ctx.db, classroom, student_id, actor_id=ctx.actor.id, trigger=RevisionTrigger.MANUAL
            )
        except ValueError as exc:
            raise ToolExecutionError(str(exc)) from None
        subject = ctx.db.get(Subject, classroom.subject_id)
        if subject:
            _record_codes(ctx, [subject.subject_code])
        return {
            "plan_id": str(plan.id),
            "classroom_id": str(classroom.id),
            "student_id": str(student_id),
            "version": plan.version,
            "model_name": plan.model_name,
            "explanation": plan.explanation,
        }
    term_name, _sem = _student_term(ctx, student_id, None)
    plan, draft, _analysis = planner.generate_plan(
        ctx.db, student_id, term_name, actor_id=ctx.actor.id, use_llm=False, trigger=RevisionTrigger.MANUAL
    )
    _record_codes(ctx, [item.subject_code for item in draft.priorities])
    return {
        "plan_id": str(plan.id),
        "student_id": str(student_id),
        "version": plan.version,
        "model_name": plan.model_name,
        "explanation": plan.explanation,
    }


def _create_study_week(ctx: ToolContext, args: CreateStudyWeekArgs) -> dict[str, Any]:
    student_id, classroom = ctx.resolve_student(args.student_id, args.classroom_id, write=ctx.actor.role is Role.FACULTY)
    if classroom is not None:
        snap = ctx.db.scalar(select(StudentClassification).where(
            StudentClassification.classroom_id == classroom.id,
            StudentClassification.student_id == student_id,
            StudentClassification.is_current.is_(True),
        ))
        if snap is None or snap.band is not ClassificationBand.CRITICAL:
            raise ToolExecutionError("Study weeks can only be created for currently critical classroom students.")
        try:
            week = study_plan.generate_classroom_week(ctx.db, classroom, student_id, args.week_start)
        except ValueError as exc:
            raise ToolExecutionError(str(exc)) from None
        data = study_plan.read_week(ctx.db, student_id, args.week_start, classroom.id)
        return jsonable({"week_id": str(week.id), "classroom_id": str(classroom.id), "week": data})
    term_name, _sem = _student_term(ctx, student_id, None)
    try:
        week, _draft, _analysis = study_plan.generate_week(
            ctx.db, student_id, term_name, args.week_start, actor_id=ctx.actor.id
        )
    except ValueError as exc:
        raise ToolExecutionError(str(exc)) from None
    return jsonable({"week_id": str(week.id), "week": study_plan.read_week(ctx.db, student_id, args.week_start, None)})


def _recover_tasks(ctx: ToolContext, args: RecoverTasksArgs) -> dict[str, Any]:
    student_id, classroom = ctx.resolve_student(args.student_id, args.classroom_id, write=False)
    try:
        summary = study_tasks.recover_missed(
            ctx.db, student_id, args.week_start, classroom_id=classroom.id if classroom else None
        )
    except ValueError as exc:
        raise ToolExecutionError(str(exc)) from None
    return jsonable(summary)


def _generate_follow_up_report(ctx: ToolContext, args: GenerateFollowUpArgs) -> dict[str, Any]:
    classroom = ctx.resolve_classroom(args.classroom_id, write=True)
    try:
        report = classroom_reports.generate_classroom_report(ctx.db, classroom, period=args.period)
    except ValueError as exc:
        raise ToolExecutionError(str(exc)) from None
    code = (report.get("payload") or {}).get("subject_code")
    if code:
        _record_codes(ctx, [code])
    return jsonable({"report_id": report["id"], **report})


def _write_followup_note(ctx: ToolContext, args: WriteFollowUpNoteArgs) -> dict[str, Any]:
    student_id, classroom = ctx.resolve_student(args.student_id, args.classroom_id, write=True)
    note = FollowUpNote(
        student_id=student_id,
        faculty_id=ctx.actor.id,
        note=args.note.strip(),
        next_review_on=args.next_review_on,
    )
    ctx.db.add(note)
    ctx.db.commit()
    ctx.db.refresh(note)
    return {
        "note_id": str(note.id),
        "student_id": str(student_id),
        "classroom_id": str(classroom.id) if classroom else None,
        "note": note.note,
        "next_review_on": note.next_review_on.isoformat() if note.next_review_on else None,
    }


def _scan_data_quality(ctx: ToolContext, args: ScanQualityArgs) -> dict[str, Any]:
    term_name = args.term
    classroom = ctx.resolve_classroom(args.classroom_id, write=False) if (args.classroom_id or ctx.classroom_id) else None
    if term_name is None and classroom is not None:
        term = ctx.db.get(AcademicTerm, classroom.term_id)
        term_name = term.name if term else None
    if term_name is None:
        term = academics.current_term(ctx.db)
        if term is None:
            raise ToolExecutionError("No active academic term is configured.")
        term_name = term.name
    result = data_quality.scan(ctx.db, term_name, faculty_id=ctx.actor.id)
    return jsonable(result)


def _send_notice(ctx: ToolContext, args: SendNoticeArgs) -> dict[str, Any]:
    if args.classroom_id or ctx.classroom_id:
        classroom = ctx.resolve_classroom(args.classroom_id, write=True)
        if args.student_id:
            student_id, _ = ctx.resolve_student(args.student_id, classroom.id, write=True)
            recipients = [student_id]
        elif args.only_critical:
            recipients = list(ctx.db.scalars(select(StudentClassification.student_id).where(
                StudentClassification.classroom_id == classroom.id,
                StudentClassification.is_current.is_(True),
                StudentClassification.band == ClassificationBand.CRITICAL,
            )).all())
        else:
            recipients = list(ctx.db.scalars(select(ClassroomEnrollment.student_id).where(
                ClassroomEnrollment.classroom_id == classroom.id
            )).all())
    else:
        student_id, _ = ctx.resolve_student(args.student_id, None, write=True)
        recipients = [student_id]

    if not recipients:
        raise ToolExecutionError("No eligible recipients found for this notice.")
    count = notifications.notify_many(
        ctx.db,
        recipient_ids=recipients,
        event_type=NotificationEvent.REMINDER,
        title=args.title.strip(),
        body=args.body.strip(),
    )
    ctx.db.commit()
    return {"sent_count": count, "title": args.title.strip()}


def build_default_registry() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register(ToolSpec(
        name="get_student_analysis",
        description="Read deterministic performance analysis, risk score, signals, and attendance.",
        args_schema=StudentScopeArgs, read_only=True, scope="self", handler=_get_student_analysis,
    ))
    reg.register(ToolSpec(
        name="get_student_marks",
        description="Read stored assessment marks (including baseline, Mid 1, Mid 2, end exam).",
        args_schema=StudentScopeArgs, read_only=True, scope="self", handler=_get_student_marks,
    ))
    reg.register(ToolSpec(
        name="get_student_attendance",
        description="Read per-subject attendance conducted/attended counts and percentage.",
        args_schema=StudentScopeArgs, read_only=True, scope="self", handler=_get_student_attendance,
    ))
    reg.register(ToolSpec(
        name="get_student_target",
        description="Read student's target percentage, GPA gap, and attendance blockers.",
        args_schema=StudentScopeArgs, read_only=True, scope="self", handler=_get_student_target,
    ))
    reg.register(ToolSpec(
        name="get_plan_history",
        description="Read current intervention plan priorities and version history.",
        args_schema=StudentScopeArgs, read_only=True, scope="self", handler=_get_plan_history,
    ))
    reg.register(ToolSpec(
        name="get_study_tasks",
        description="Read weekly study plan sessions and daily tasks.",
        args_schema=StudentScopeArgs, read_only=True, scope="self", handler=_get_study_tasks,
    ))
    reg.register(ToolSpec(
        name="get_study_progress",
        description="Read completion rate, streak, minutes spent, and per-subject rollup.",
        args_schema=StudentScopeArgs, read_only=True, scope="self", handler=_get_study_progress,
    ))
    reg.register(ToolSpec(
        name="search_syllabus",
        description="Search R23 syllabus units, faculty notes, and knowledge documents with citations.",
        args_schema=SearchSyllabusArgs, read_only=True, scope="self", handler=_search_syllabus,
    ))
    reg.register(ToolSpec(
        name="list_syllabus_units",
        description="List all official R23 syllabus units and topics for a subject or classroom.",
        args_schema=SubjectUnitsArgs, read_only=True, scope="self", handler=_list_syllabus_units,
    ))
    reg.register(ToolSpec(
        name="list_critical_students",
        description="List current classification distribution and critical cohort in a classroom.",
        args_schema=ClassroomScopeArgs, read_only=True, scope="faculty", handler=_list_critical_students,
    ))
    reg.register(ToolSpec(
        name="get_classification_evidence",
        description="Read stored D3 classification band, score, weights, and assessment contributions.",
        args_schema=StudentScopeArgs, read_only=True, scope="self", handler=_get_classification_evidence,
    ))
    reg.register(ToolSpec(
        name="list_notes",
        description="Read published faculty notes, classroom resources, or student follow-up notes.",
        args_schema=NotesArgs, read_only=True, scope="self", handler=_list_notes,
    ))
    reg.register(ToolSpec(
        name="list_periodic_tests",
        description="Read scheduled topic/unit/baseline tests and before/after results in scope.",
        args_schema=PeriodicTestsArgs, read_only=True, scope="self", handler=_list_periodic_tests,
    ))
    reg.register(ToolSpec(
        name="create_plan_version",
        description="Create a new immutable intervention plan version (requires confirm=true).",
        args_schema=CreatePlanVersionArgs, read_only=False, scope="classroom", handler=_create_plan_version,
    ))
    reg.register(ToolSpec(
        name="create_study_week",
        description="Create a capped weekly study plan revision for a critical student (requires confirm=true).",
        args_schema=CreateStudyWeekArgs, read_only=False, scope="classroom", handler=_create_study_week,
    ))
    reg.register(ToolSpec(
        name="recover_tasks",
        description="Reschedule missed tasks into open days within daily caps (requires confirm=true).",
        args_schema=RecoverTasksArgs, read_only=False, scope="self", handler=_recover_tasks,
    ))
    reg.register(ToolSpec(
        name="generate_follow_up_report",
        description="Generate and store an immutable weekly classroom follow-up report (requires confirm=true).",
        args_schema=GenerateFollowUpArgs, read_only=False, scope="classroom", handler=_generate_follow_up_report,
    ))
    reg.register(ToolSpec(
        name="write_followup_note",
        description="Record a faculty follow-up note for an enrolled/mentored student (requires confirm=true).",
        args_schema=WriteFollowUpNoteArgs, read_only=False, scope="faculty", handler=_write_followup_note,
    ))
    reg.register(ToolSpec(
        name="scan_data_quality",
        description="Scan faculty scope for missing, stale, or out-of-range marks and attendance (requires confirm=true).",
        args_schema=ScanQualityArgs, read_only=False, scope="faculty", handler=_scan_data_quality,
    ))
    reg.register(ToolSpec(
        name="send_notice",
        description="Send an in-app notice to an enrolled student or critical cohort (requires confirm=true).",
        args_schema=SendNoticeArgs, read_only=False, scope="faculty", handler=_send_notice,
    ))
    return reg


REGISTRY = build_default_registry()
