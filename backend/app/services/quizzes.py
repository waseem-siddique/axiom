"""Grounded AI topic quizzes, automatic scoring, and classroom classification."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
import json
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import (
    AcademicRecord, AcademicTerm, AssessmentType, Classroom, ClassroomEnrollment,
    ClassroomResource, ClassificationBand, Document, DocumentChunk, NotificationEvent,
    PeriodicTest, PeriodicTestKind, PeriodicTestResult, Role, StudentClassification,
    StudentProfile, Subject, SyllabusTopic, TestAudience, TopicKind, User,
)
from app.services import ai_progress, notifications
from app.services.llm import LLMError, chat_json_with_messages


class QuizError(ValueError):
    pass


def _chunk_material(rows, limit_chars: int = 26000) -> str:
    return "\n\n".join(
        f"[Source: {chunk.heading or document.title}; page {chunk.page or 'n/a'}]\n{chunk.text}"
        for chunk, document in rows
    )[:limit_chars]


def _sample_evenly(items: list, limit: int) -> list:
    if len(items) <= limit:
        return list(items)
    step = (len(items) - 1) / max(1, limit - 1)
    return [items[round(index * step)] for index in range(limit)]


def _request_quiz_questions(prompt: dict, cfg: Settings) -> tuple[list, str]:
    try:
        # Ten grounded questions with explanations take a cloud model 1-3
        # minutes, so give generation its own longer, bounded time budget.
        result, model, _usage = chat_json_with_messages([
            {"role": "system", "content": _QUIZ_PROMPT},
            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
        ], cfg, max_tokens=6000, timeout=240, total_timeout=360)
    except LLMError as exc:
        raise QuizError(f"No working AI model could create this quiz: {exc}") from None
    raw_questions = result.get("questions")
    if not isinstance(raw_questions, list) or not (10 <= len(raw_questions) <= 20):
        raise QuizError("The model did not return at least ten valid questions. Try generating again.")
    return raw_questions, model


def _normalize_questions(raw_questions: list, *, topic_id: uuid.UUID | None,
                         source_titles: list[str]) -> list[dict]:
    questions = []
    for index, item in enumerate(raw_questions, start=1):
        if not isinstance(item, dict):
            raise QuizError(f"Question {index} is incomplete. Try generating again.")
        question = str(item.get("question") or "").strip()
        options = item.get("options")
        correct = item.get("correct_option")
        if not question or len(question) > 1200 or not isinstance(options, list) or len(options) != 4:
            raise QuizError(f"Question {index} must include a prompt and four answer choices.")
        choices = [str(option).strip()[:500] for option in options]
        if any(not option for option in choices) or not isinstance(correct, int) or correct < 0 or correct > 3:
            raise QuizError(f"Question {index} has invalid answer choices.")
        questions.append({
            "id": f"q{index}", "topic_id": str(topic_id) if topic_id else None,
            "question": question, "options": choices, "correct_option": correct,
            "explanation": str(item.get("explanation") or "").strip()[:1200],
            "source_documents": source_titles[:3],
        })
    return questions


def _store_quiz(
    db: Session,
    classroom: Classroom,
    *,
    faculty_id: uuid.UUID,
    subject: Subject,
    questions: list[dict],
    model: str,
    title: str,
    syllabus_scope: str,
    topic_id: uuid.UUID | None,
    topic_label: str,
    unit_ref: str | None,
    unit_no: int | None,
    kind: PeriodicTestKind,
    rationale: str,
    email_label: str,
    settings: Settings,
) -> dict:
    student_ids = list(db.scalars(select(ClassroomEnrollment.student_id).where(
        ClassroomEnrollment.classroom_id == classroom.id,
    )).all())
    if not student_ids:
        raise QuizError("Import students before creating a classroom quiz")
    term = db.get(AcademicTerm, classroom.term_id)
    test = PeriodicTest(
        subject_id=subject.id, classroom_id=classroom.id, topic_id=topic_id,
        unit_ref=unit_ref, kind=kind,
        term=term.name if term else f"Semester {classroom.semester}",
        title=title.strip()[:160],
        syllabus_scope=syllabus_scope[:200],
        unit_from=unit_no or 0, unit_to=unit_no or 0, scheduled_on=date.today(),
        max_marks=Decimal(len(questions)), audience=TestAudience.ALL,
        rationale=rationale, questions=questions, created_by=faculty_id,
    )
    db.add(test)
    db.flush()
    for student_id in student_ids:
        db.add(PeriodicTestResult(test_id=test.id, student_id=student_id, answers=[]))
    notifications.notify_many(
        db, recipient_ids=student_ids, event_type=NotificationEvent.TASK,
        title=f"New topic quiz · {subject.subject_code}",
        body=f"{test.title} is ready in your AXIOM classroom. Open this notice to start the quiz.",
        classroom_id=classroom.id, test_id=test.id,
    )
    db.commit()
    email_count = _email_classroom_students(
        db, student_ids, subject=f"AXIOM quiz ready: {test.title}",
        body=(f"A new quiz for {subject.subject_code} · {email_label} is ready in your "
              f"{classroom.section} classroom. If you have not claimed your account yet, sign up "
              f"with classroom code {classroom.join_code} and your roll number. Then open Classwork."),
        category="quiz",
        settings=settings,
    )
    return {"id": str(test.id), "title": test.title, "scheduled_on": test.scheduled_on.isoformat(),
            "topic_id": str(topic_id) if topic_id else None, "topic": topic_label,
            "unit_no": unit_no, "questions": len(questions),
            "students_scheduled": len(student_ids), "email_notices": email_count, "model": model}


def generate_topic_quiz(
    db: Session, classroom: Classroom, *, faculty_id: uuid.UUID,
    topic_id: uuid.UUID, title: str | None = None,
    settings: Settings | None = None,
) -> dict:
    cfg = settings or get_settings()
    topic = db.scalar(select(SyllabusTopic).where(
        SyllabusTopic.id == topic_id,
        SyllabusTopic.subject_id == classroom.subject_id,
        SyllabusTopic.kind == TopicKind.TOPIC,
    ))
    if topic is None:
        raise QuizError("Choose a topic from the registered classroom syllabus")
    subject = topic.subject
    ai_progress.emit_step(
        "quiz_retrieve",
        f"Retrieving uploaded study notes · {topic.topic_title}",
        detail=f"Unit {topic.unit_no} · searching teacher-uploaded notes for this topic",
    )
    from app.services import rag as rag_service

    sources = rag_service.retrieve_topic_study_chunks(
        db, classroom_id=classroom.id, subject_id=subject.id, topic=topic, limit=12,
    )
    material = _chunk_material(sources)
    if not sources or len(material.strip()) < 40:
        raise QuizError(
            f"Upload and index study notes covering Unit {topic.unit_no} ({topic.topic_title}) "
            "before creating a topic quiz."
        )

    prompt = {
        "subject": f"{subject.subject_code} {subject.subject_name}",
        "topic": topic.topic_title,
        "unit": topic.unit_no,
        "source_material": material[:26000],
    }
    raw_questions, model = _request_quiz_questions(prompt, cfg)
    ai_progress.emit_step(
        "quiz_validate",
        "Validating generated questions and answer keys",
        detail=f"Checked {len(raw_questions)} questions from {model}",
    )
    questions = _normalize_questions(
        raw_questions, topic_id=topic.id,
        source_titles=[document.title for _, document in sources[:3]],
    )
    ai_progress.emit_step(
        "quiz_store",
        "Scheduling quiz and notifying classroom students",
        detail=f"Saving {len(questions)} questions for {subject.subject_code}",
    )
    outcome = _store_quiz(
        db, classroom, faculty_id=faculty_id, subject=subject, questions=questions, model=model,
        title=(title or f"AI topic quiz · {topic.topic_title}").strip()[:160],
        syllabus_scope=f"Unit {topic.unit_no} · {topic.topic_title}",
        topic_id=topic.id, topic_label=topic.topic_title,
        unit_ref=str(topic.unit_no), unit_no=topic.unit_no,
        kind=PeriodicTestKind.TOPIC,
        rationale=f"AI-generated from registered syllabus and retrieved course materials ({model}).",
        email_label=topic.topic_title, settings=cfg,
    )
    ai_progress.finish_operation(
        f"Created {outcome['questions']} questions for {topic.topic_title} using {model} and notified {outcome['students_scheduled']} students."
    )
    return outcome


def generate_resource_quiz(
    db: Session, classroom: Classroom, *, faculty_id: uuid.UUID,
    resource_id: uuid.UUID, title: str | None = None,
    settings: Settings | None = None,
) -> dict:
    """Create a quiz directly from one uploaded classroom PDF/note.

    Works even when no five-unit syllabus topic map has been registered yet, so
    faculty can turn an uploaded unit PDF into a quiz immediately.
    """
    cfg = settings or get_settings()
    resource = db.scalar(select(ClassroomResource).where(
        ClassroomResource.id == resource_id,
        ClassroomResource.classroom_id == classroom.id,
    ))
    if resource is None:
        raise QuizError("Choose an uploaded file from this classroom")
    if resource.kind.value == "SYLLABUS":
        raise QuizError("The syllabus PDF only defines course structure; upload study notes to generate a quiz")
    if resource.kind.value == "LINK" or (not resource.storage_path and not resource.url):
        raise QuizError("Choose an uploaded PDF or note file to create a quiz")
    subject = db.get(Subject, classroom.subject_id)
    if subject is None:
        raise QuizError("Classroom subject is unavailable")

    topic_id = None
    unit_no = None
    if resource.unit_ref:
        try:
            parsed_topic_id = uuid.UUID(resource.unit_ref)
        except ValueError:
            parsed_topic_id = None
        if parsed_topic_id is not None:
            topic = db.scalar(select(SyllabusTopic).where(
                SyllabusTopic.id == parsed_topic_id,
                SyllabusTopic.subject_id == subject.id,
            ))
            if topic is not None:
                topic_id = topic.id
                unit_no = topic.unit_no
        else:
            try:
                unit_no = int(str(resource.unit_ref).lower().replace("unit", "").strip())
            except ValueError:
                unit_no = None

    def load_chunks():
        return db.execute(
            select(DocumentChunk, Document)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                Document.classroom_id == classroom.id,
                Document.source_ref == f"resource:{resource.id}",
            )
            .order_by(DocumentChunk.chunk_index)
        ).all()

    ai_progress.emit_step(
        "quiz_read_file",
        f"Reading uploaded resource · {resource.title}",
        detail="Loading indexed chunks for question generation",
    )
    rows = load_chunks()
    if not rows:
        from app.services import rag as rag_service

        try:
            rag_service.ingest_classroom_resource(db, resource.id, settings=cfg)
            db.flush()
        except Exception:  # noqa: BLE001 - give faculty a clear next step instead of a 500
            db.rollback()
            raise QuizError(
                "AXIOM could not index this file for quiz generation. Run Sync AI Knowledge Index "
                "and make sure the PDF contains readable text."
            ) from None
        rows = load_chunks()
    if not rows:
        raise QuizError("This file has no indexed text yet. Run Sync AI Knowledge Index, then try again.")
    sampled = _sample_evenly(rows, 14)
    material = _chunk_material(sampled)
    if len(material.strip()) < 40:
        raise QuizError("This file does not contain enough readable text to create a quiz.")

    prompt = {
        "subject": f"{subject.subject_code} {subject.subject_name}",
        "topic": resource.title,
        "unit": unit_no,
        "source_material": material,
    }
    raw_questions, model = _request_quiz_questions(prompt, cfg)
    ai_progress.emit_step(
        "quiz_validate",
        "Validating generated questions and answer keys",
        detail=f"Checked {len(raw_questions)} questions from {model}",
    )
    questions = _normalize_questions(raw_questions, topic_id=topic_id,
                                     source_titles=[resource.title])
    scope = f"Unit {unit_no} · {resource.title}" if unit_no else resource.title
    ai_progress.emit_step(
        "quiz_store",
        "Scheduling quiz and notifying classroom students",
        detail=f"Saving {len(questions)} questions from {resource.title}",
    )
    outcome = _store_quiz(
        db, classroom, faculty_id=faculty_id, subject=subject, questions=questions, model=model,
        title=(title or f"AI quiz · {resource.title}").strip()[:160],
        syllabus_scope=scope,
        topic_id=topic_id, topic_label=resource.title,
        unit_ref=str(unit_no) if unit_no else None, unit_no=unit_no,
        kind=PeriodicTestKind.TOPIC if topic_id else PeriodicTestKind.UNIT,
        rationale=f'AI-generated from the uploaded classroom resource "{resource.title}" ({model}).',
        email_label=resource.title, settings=cfg,
    )
    ai_progress.finish_operation(
        f'Created {outcome["questions"]} questions from "{resource.title}" using {model} and notified {outcome["students_scheduled"]} students.'
    )
    return outcome


def public_question(question: dict, *, reveal_answer: bool = False) -> dict:
    output = {key: question.get(key) for key in ("id", "topic_id", "question", "options", "explanation", "source_documents")}
    if reveal_answer:
        output["correct_option"] = question.get("correct_option")
    return output


def submit_quiz_attempt(db: Session, test: PeriodicTest, student_id: uuid.UUID, answers: list[dict]) -> dict:
    result = db.scalar(select(PeriodicTestResult).where(
        PeriodicTestResult.test_id == test.id,
        PeriodicTestResult.student_id == student_id,
    ).with_for_update())
    if result is None:
        raise QuizError("This quiz is not assigned to your classroom account")
    if result.marks is not None:
        raise QuizError("This quiz has already been submitted")
    if not test.questions:
        raise QuizError("This assessment is not an online quiz")
    by_id = {str(question.get("id")): question for question in test.questions}
    submitted = {str(item.get("question_id")): item.get("selected_option") for item in answers}
    if len(submitted) != len(by_id) or set(submitted) != set(by_id):
        raise QuizError("Answer every question before submitting")

    scored = []
    correct_count = 0
    for question in test.questions:
        chosen = submitted[str(question["id"])]
        if not isinstance(chosen, int) or chosen < 0 or chosen >= len(question["options"]):
            raise QuizError("One answer is not a valid choice")
        correct = chosen == int(question["correct_option"])
        correct_count += int(correct)
        scored.append({
            "question_id": question["id"], "selected_option": chosen,
            "is_correct": correct, "topic_id": question.get("topic_id"),
        })
    marks = Decimal(correct_count) * Decimal(test.max_marks) / Decimal(len(by_id))
    result.marks = marks.quantize(Decimal("0.01"))
    result.answers = scored
    result.recorded_by = None
    db.commit()
    return {
        "submitted": True, "marks": float(result.marks), "max_marks": float(test.max_marks),
        "percent": round(float(result.marks / Decimal(test.max_marks) * 100), 1),
        "correct_count": correct_count, "total_questions": len(by_id),
        "results": [{
            "question_id": row["question_id"], "selected_option": row["selected_option"],
            "is_correct": row["is_correct"], "correct_option": by_id[row["question_id"]]["correct_option"],
            "explanation": by_id[row["question_id"]].get("explanation", ""),
        } for row in scored],
    }


def update_quiz_marks(
    db: Session,
    test: PeriodicTest,
    entries: list[dict],
    *,
    faculty_id: uuid.UUID,
    max_marks: Decimal | float | None = None,
) -> dict:
    """Let faculty correct quiz/test marks; students immediately see the new score."""
    classroom = db.get(Classroom, test.classroom_id) if test.classroom_id else None
    if classroom is None or classroom.owner_id != faculty_id or classroom.archived_at is not None:
        raise QuizError("This classroom quiz is unavailable for mark updates")
    if test.questions:
        raise QuizError(
            "Quiz marks are recorded automatically from student attempts and cannot be edited by faculty."
        )
    existing = {
        row.student_id: row
        for row in db.scalars(
            select(PeriodicTestResult).where(PeriodicTestResult.test_id == test.id).with_for_update()
        ).all()
    }
    if max_marks is not None:
        new_max = Decimal(str(max_marks)).quantize(Decimal("0.01"))
        if new_max <= 0 or new_max > 1000:
            raise QuizError("Maximum marks must be between 0 and 1000")
        if new_max != Decimal(test.max_marks):
            too_high = [
                row for row in existing.values()
                if row.marks is not None and Decimal(row.marks) > new_max
            ]
            if too_high:
                raise QuizError(
                    f"Maximum marks cannot be lower than {max(row.marks for row in too_high):g}, "
                    "which is already recorded for a student."
                )
            test.max_marks = new_max
            db.flush()

    changed: list[uuid.UUID] = []
    for entry in entries:
        raw_student = entry.get("student_id")
        student_id = raw_student if isinstance(raw_student, uuid.UUID) else uuid.UUID(str(raw_student))
        result = existing.get(student_id)
        if result is None:
            raise QuizError("Marks must belong to students scheduled for this quiz")
        raw = entry.get("marks")
        if raw is None or str(raw).strip() == "":
            new_marks = None
        else:
            try:
                new_marks = Decimal(str(raw)).quantize(Decimal("0.01"))
            except Exception:  # noqa: BLE001 - surface a clear validation message
                raise QuizError("Enter a valid number for each mark") from None
            if new_marks < 0 or new_marks > Decimal(test.max_marks):
                raise QuizError(
                    f"Marks {new_marks:g} are outside 0 to {Decimal(test.max_marks):g} for {test.title}."
                )
        if result.marks != new_marks:
            changed.append(student_id)
        result.marks = new_marks
        result.recorded_by = faculty_id
        result.recorded_at = datetime.now(timezone.utc)
        if "remarks" in entry:
            result.remarks = (entry.get("remarks") or "").strip() or None

    db.flush()
    subject = db.get(Subject, test.subject_id)
    if changed and subject is not None:
        notifications.notify_many(
            db, recipient_ids=changed, event_type=NotificationEvent.REPORT,
            title=f"{subject.subject_code}: {test.title} marks updated",
            body="Your faculty updated the marks for this quiz. Open the quiz to see your current score.",
            classroom_id=classroom.id, test_id=test.id,
        )
    db.commit()
    from app.services.periodic_tests import test_detail

    return test_detail(db, test.id, faculty_id=faculty_id)


def evaluate_classroom(db: Session, classroom: Classroom, *, method: str,
                       settings: Settings | None = None) -> dict:
    cfg = settings or get_settings()
    if method not in {"TEST", "TEST_AND_MARKS"}:
        raise QuizError("Choose TEST or TEST_AND_MARKS")
    ai_progress.emit_step(
        "eval_gather",
        "Collecting quiz attempts and assessment records",
        detail=f"Mode: {'Quizzes + marks' if method == 'TEST_AND_MARKS' else 'Topic quizzes only'}",
    )
    term = db.get(AcademicTerm, classroom.term_id)
    if term is None:
        raise QuizError("Classroom term is unavailable")
    students = db.execute(
        select(StudentProfile, User)
        .join(ClassroomEnrollment, ClassroomEnrollment.student_id == StudentProfile.user_id)
        .join(User, User.id == StudentProfile.user_id)
        .where(ClassroomEnrollment.classroom_id == classroom.id)
        .order_by(StudentProfile.roll_number)
    ).all()
    if not students:
        raise QuizError("Import enrolled students before evaluating the cohort")
    tests = db.scalars(select(PeriodicTest).where(
        PeriodicTest.classroom_id == classroom.id,
        func.jsonb_array_length(PeriodicTest.questions) > 0,
    ).order_by(PeriodicTest.scheduled_on, PeriodicTest.created_at)).all()
    if not tests:
        raise QuizError("Generate an AI topic quiz before identifying students for intervention")
    test_ids = [test.id for test in tests]
    results = db.scalars(select(PeriodicTestResult).where(
        PeriodicTestResult.test_id.in_(test_ids),
    )).all()
    pending = sum(1 for row in results if row.marks is None)
    if pending:
        raise QuizError(f"Wait for all students to complete the assigned quizzes ({pending} attempts still pending)")
    by_student: dict[uuid.UUID, list[tuple[PeriodicTest, PeriodicTestResult]]] = {}
    test_by_id = {test.id: test for test in tests}
    for row in results:
        if row.marks is not None:
            by_student.setdefault(row.student_id, []).append((test_by_id[row.test_id], row))

    student_ids = [user.id for _, user in students]
    records = db.scalars(select(AcademicRecord).where(
        AcademicRecord.subject_id == classroom.subject_id,
        AcademicRecord.term == term.name,
        AcademicRecord.student_id.in_(student_ids),
        AcademicRecord.assessment_type.in_((AssessmentType.BASELINE, AssessmentType.MID_1, AssessmentType.MID_2)),
    )).all() if method == "TEST_AND_MARKS" else []
    marks_by_student: dict[uuid.UUID, list[float]] = {}
    for row in records:
        if row.marks is not None and row.max_marks:
            marks_by_student.setdefault(row.student_id, []).append(float(row.marks / row.max_marks * 100))
    if method == "TEST_AND_MARKS" and not marks_by_student:
        raise QuizError(
            "No marks have been uploaded for this classroom yet. Upload student marks in the Marks tab first, or choose Topic quizzes only."
        )

    scores = []
    for profile, user in students:
        attempts = by_student.get(user.id, [])
        test_percent = sum(float(result.marks / test.max_marks * 100) for test, result in attempts) / len(attempts) if attempts else 0.0
        mark_values = marks_by_student.get(user.id, [])
        mark_percent = sum(mark_values) / len(mark_values) if mark_values else None
        score = ((test_percent + mark_percent) / 2 if method == "TEST_AND_MARKS" and mark_percent is not None
                 else test_percent)
        scores.append({"student_id": user.id, "full_name": user.full_name,
                       "roll_number": profile.roll_number, "score": round(score, 2),
                       "test_percent": round(test_percent, 2), "mark_percent": mark_percent,
                       "attempts": len(attempts)})
    scores.sort(key=lambda row: (row["score"], row["roll_number"].upper()))
    ai_progress.emit_step(
        "eval_classify",
        "Computing student scores and risk bands",
        detail=f"Evaluating {len(scores)} enrolled student(s) across {len(tests)} quiz(zes)",
    )
    old = db.scalars(select(StudentClassification).where(
        StudentClassification.classroom_id == classroom.id,
        StudentClassification.is_current.is_(True),
    ).with_for_update()).all()
    for row in old:
        row.is_current = False
    db.flush()
    threshold = cfg.critical_percent
    from app.services.classification import band_for_score

    subject = db.get(Subject, classroom.subject_id)
    critical_ids = []
    for rank, item in enumerate(scores, start=1):
        score = item["score"]
        band, band_reason = band_for_score(score, cfg)
        if band is ClassificationBand.CRITICAL:
            critical_ids.append(item["student_id"])
        reason = (
            f"{method.replace('_', ' ').lower()} evidence: quiz {item['test_percent']:.1f}%"
            + (f", marks {item['mark_percent']:.1f}%" if item["mark_percent"] is not None else "")
            + f" - {band_reason}"
        )
        subject_contribution = {
            "subject_id": str(classroom.subject_id),
            "subject_code": subject.subject_code if subject else "",
            "subject_name": subject.subject_name if subject else "",
            "credits": float(subject.credits) if subject and subject.credits and subject.credits > 0 else 1.0,
            "subject_score": score,
            "assessments": [],
            "trend_percent": None,
            "trend_signal": None,
        }
        db.add(StudentClassification(
            student_id=item["student_id"], classroom_id=classroom.id, term=term.name,
            score=Decimal(str(score)), band=band, rank=rank, cohort_size=len(scores),
            contributions={
                "assessment_count": item["attempts"], "required_assessments": 1,
                "reason": reason,
                "source": method, "test_percent": item["test_percent"],
                "marks_percent": item["mark_percent"], "tests": len(tests),
                "subjects": [subject_contribution],
            }, is_current=True,
        ))
    notifications.notify_many(
        db, recipient_ids=critical_ids, event_type=NotificationEvent.FOLLOW_UP,
        title="AXIOM study support is ready",
        body="Your topic quiz results show that a little extra support could help. Open your classroom for your study plan.",
        classroom_id=classroom.id,
    )
    db.commit()
    email_count = _email_classroom_students(
        db, critical_ids, subject="AXIOM study support is ready",
        body=(f"Your results in {classroom.subject.subject_name} show topics where extra practice "
              "may help. Sign in to AXIOM to review your learning plan and course materials."),
        category="critical-follow-up",
        settings=cfg,
    )
    summary = (
        f"Evaluated {len(scores)} students across {len(tests)} quiz(zes); "
        f"identified {len(critical_ids)} student(s) needing intervention."
    )
    ai_progress.finish_operation(summary)
    return {"method": method, "students": len(scores), "critical": len(critical_ids),
            "threshold_percent": threshold, "tests_used": len(tests),
            "email_notices": email_count, "results": scores}


def _email_classroom_students(db: Session, student_ids: list[uuid.UUID], *,
                              subject: str, body: str, category: str,
                              settings: Settings) -> int:
    """Send to real opted-in email addresses; imported placeholder accounts are skipped."""
    if not student_ids:
        return 0
    from app.services.email_adapter import send_email

    sent = 0
    users = db.scalars(select(User).where(User.id.in_(student_ids))).all()
    for user in users:
        email = (user.email or "").strip()
        preferences = user.preferences if isinstance(user.preferences, dict) else {}
        if (not email or email.lower().endswith("@unclaimed.axiom.local")
                or not preferences.get("email_notifications", True)):
            continue
        outcome = send_email(to_email=email, subject=subject, body=body,
                             category=category, settings=settings)
        sent += int(bool(outcome.get("sent")))
    return sent


_QUIZ_PROMPT = """Create a grounded ten-question student quiz from the supplied AXIOM course materials.
Return one JSON object with a `questions` list of at least ten objects (aim for exactly ten). Each
object has `question`, `options` (four plausible strings), `correct_option`
(zero-based index 0 through 3), and a short teaching `explanation`. Questions
must test understanding of the named topic, avoid trivia and ambiguous wording,
and use only facts supported by the source material. Cover different concepts
across the material rather than repeating the same point. Do not reveal the correct
answer in the question or other options. Return JSON only."""
