"""Module 6 - the intervention planning engine.

Two engines produce the same shape of plan:

* the **rule engine** ranks the subjects the analysis service flagged, attaches a
  syllabus unit to each one and writes actions straight from the signals. It is
  deterministic, needs no key, and works offline;
* the **model engine** sends the same analysed evidence to an LLM and asks for
  the explanation, the priorities and the actions as strict JSON. Its reply is
  validated against the evidence before anything is stored, and any failure
  falls back to the rule engine with the reason recorded.

What never changes between the two: the evidence summary is written from the
database, the priorities can only name subjects that exist for this student, and
the plan is stored with the model name, a confidence and a version chain, so a
mentor can see what produced it and what it replaced.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import (
    AcademicTerm, ClassificationBand, Classroom, ClassroomEnrollment, InterventionPlan,
    PeriodicTest, PeriodicTestKind, PeriodicTestResult, PlanPriority, PlanRevision,
    PlanStatus, RevisionTrigger, StudentClassification, StudentProfile, Subject,
    SyllabusTopic, TopicKind,
)
from app.services import llm
from app.services.analysis import StudentAnalysis, SubjectAnalysis, analyse_student

ENGINE_RULES = "rules"
ENGINE_LLM = "llm"
RULES_MODEL_NAME = "axiom-rules-v1"


@dataclass
class PriorityDraft:
    subject_code: str
    subject_name: str
    topic_id: uuid.UUID | None
    topic: str | None
    reason: str
    recommended_actions: list[str]


@dataclass
class PlanDraft:
    priorities: list[PriorityDraft]
    explanation: str
    confidence: float
    engine: str
    model_name: str
    notes: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Evidence
# --------------------------------------------------------------------------- #
def evidence_summary(analysis: StudentAnalysis) -> str:
    """The facts the plan is based on, in one paragraph. Always from the database."""
    coverage = analysis.coverage
    parts = [
        f"{analysis.full_name} ({analysis.roll_number}), semester {analysis.semester}, {analysis.term}.",
        f"{coverage['with_marks']} of {coverage['subjects']} subjects have marks"
        f" and {coverage['with_attendance']} have attendance.",
    ]
    if analysis.average_percent is not None:
        parts.append(
            f"Average {analysis.average_percent:.0f}% against a target of "
            f"{analysis.target_percentage:.0f}%."
        )
    if coverage["failing"]:
        names = ", ".join(
            f"{subject.subject_name} ({subject.percent:.0f}%)"
            for subject in sorted(analysis.failing_subjects, key=lambda item: item.percent)[:4]
        )
        parts.append(f"Below the pass mark in {coverage['failing']}: {names}.")
    else:
        parts.append("No subject is below the pass mark.")
    if coverage["attendance_below_floor"]:
        names = ", ".join(
            f"{subject.subject_name} ({subject.attendance_percent:.0f}%)"
            for subject in analysis.attendance_risk_subjects[:4]
        )
        parts.append(f"Attendance under the college rule in {names}.")
    else:
        parts.append("Attendance is above the college rule in every subject.")
    parts.append(f"Attention level {analysis.level} (risk {analysis.risk:.0f}/100).")
    return " ".join(parts)


def _signal_phrases(subject: SubjectAnalysis, settings: Settings) -> list[str]:
    phrases: list[str] = []
    for signal in subject.ranked_signals:
        if signal.code == "below_pass":
            phrases.append(f"the total is {subject.percent:.0f}%, below the pass mark")
        elif signal.code == "internal_short":
            phrases.append(f"internals are at {subject.cie_percent:.0f}%")
        elif signal.code == "semester_end_short":
            phrases.append(f"the semester end paper is at {subject.see_percent:.0f}%")
        elif signal.code == "attendance_below_floor":
            phrase = f"attendance is {subject.attendance_percent:.0f}%"
            if subject.attendance_short_by:
                phrase += f" ({subject.attendance_short_by} classes short)"
            phrases.append(phrase)
        elif signal.code == "mid_declining":
            phrases.append("the second mid-term is down on the first")
        elif signal.code == "component_missing":
            phrases.append("some component marks are still missing")
    return phrases


def _actions_for(subject: SubjectAnalysis, settings: Settings) -> list[str]:
    actions: list[str] = []
    codes = {signal.code for signal in subject.signals}

    if "attendance_below_floor" in codes and subject.attendance_short_by:
        if subject.attendance_short_by <= 12:
            actions.append(
                f"Attend the next {subject.attendance_short_by} classes in {subject.subject_code} "
                f"without a miss to clear the {settings.attendance_floor_percent:.0f}% rule"
            )
        else:
            actions.append(
                f"Take the {subject.subject_code} attendance register to the mentor this week: "
                f"{subject.attendance_short_by} classes short is past what attending alone can fix"
            )
    if "semester_end_short" in codes:
        actions.append(
            f"Work through two previous-year end semester papers for {subject.subject_code} "
            "and list every question you cannot finish"
        )
    elif "below_pass" in codes:
        actions.append(
            f"Take the {subject.subject_code} Mid-1 and Mid-2 answer scripts to the faculty "
            "and list the topics that cost marks"
        )
    if "mid_declining" in codes:
        actions.append("Redo the second mid-term paper under exam timing, without notes")
    if "component_missing" in codes:
        actions.append(
            "Ask the faculty to enter the missing marks for "
            + ", ".join(subject.missing_components[:2])
        )
    if subject.topic:
        actions.append(
            f"Study {subject.topic} in three 40-minute sessions this week, then write the unit "
            "back from memory"
        )
    if not actions:
        actions.append(
            f"Keep {subject.subject_code} at its current level with one revision session this week"
        )
    return actions[:4]


def _rule_draft(analysis: StudentAnalysis, settings: Settings) -> PlanDraft:
    priorities: list[PriorityDraft] = []
    for subject in analysis.priorities:
        phrases = _signal_phrases(subject, settings)
        reason = f"{subject.subject_name} sits at {subject.percent:.0f}%"
        if phrases:
            reason += ": " + " and ".join(phrases[:3])
        reason += "."
        priorities.append(
            PriorityDraft(
                subject_code=subject.subject_code,
                subject_name=subject.subject_name,
                topic_id=subject.topic_id,
                topic=subject.topic,
                reason=reason,
                recommended_actions=_actions_for(subject, settings),
            )
        )

    if not priorities:
        explanation = (
            "Nothing here needs an intervention this week. "
            f"The average is {analysis.average_percent:.0f}% against a target of "
            f"{analysis.target_percentage:.0f}%, no subject is below the pass mark and attendance "
            "is above the college rule. Re-check after the next set of marks."
            if analysis.average_percent is not None
            else "No marks have been recorded for this term yet, so there is nothing to plan against."
        )
    else:
        sentences = []
        first = priorities[0]
        sentences.append(
            f"{first.subject_name} comes first because {_clause(analysis, first.subject_code, settings)}."
        )
        for priority in priorities[1:]:
            sentences.append(
                f"{priority.subject_name} follows: {_clause(analysis, priority.subject_code, settings)}."
            )
        attendance = analysis.attendance_risk_subjects
        if attendance:
            worst = min(attendance, key=lambda subject: subject.attendance_percent or 100)
            short = worst.attendance_short_by or 0
            if 0 < short <= 12:
                sentences.append(
                    f"Attendance is the quickest lever: {short} more classes in "
                    f"{worst.subject_name} clear the {settings.attendance_floor_percent:.0f}% rule, and the "
                    "same applies to the other subjects flagged above."
                )
            else:
                sentences.append(
                    f"Attendance is the harder problem: {worst.subject_name} is {short} classes short of "
                    f"the {settings.attendance_floor_percent:.0f}% rule, which attending alone cannot repair, "
                    "so the mentor conversation comes before the study sessions."
                )
        elif analysis.average_percent is not None:
            gap = analysis.target_percentage - analysis.average_percent
            if gap > 0:
                sentences.append(
                    f"The average is {analysis.average_percent:.0f}% against a target of "
                    f"{analysis.target_percentage:.0f}%, so the plan closes {gap:.0f} points rather than "
                    "spreading effort across every subject."
                )
            else:
                sentences.append(
                    f"The average of {analysis.average_percent:.0f}% is already above the target of "
                    f"{analysis.target_percentage:.0f}%, so the plan protects the weakest subject instead "
                    "of adding load everywhere."
                )
        explanation = " ".join(sentences)

    return PlanDraft(
        priorities=priorities,
        explanation=explanation,
        confidence=_confidence(analysis),
        engine=ENGINE_RULES,
        model_name=RULES_MODEL_NAME,
    )


def _clause(analysis: StudentAnalysis, subject_code: str, settings: Settings) -> str:
    subject = next(
        (item for item in analysis.subjects if item.subject_code == subject_code), None
    )
    if subject is None:
        return "it is the weakest subject on record"
    phrases = _signal_phrases(subject, settings)
    if not phrases:
        return f"it is the closest to slipping at {subject.percent:.0f}%"
    return " and ".join(phrases[:2])


def _confidence(analysis: StudentAnalysis) -> float:
    """How much of the picture we actually have, not how good the plan feels."""
    coverage = analysis.coverage
    if not coverage["subjects"]:
        return 0.2
    marks_share = coverage["with_marks"] / coverage["subjects"]
    attendance_share = coverage["with_attendance"] / coverage["subjects"]
    missing = sum(1 for subject in analysis.subjects if subject.missing_components)
    value = 0.45 + 0.35 * marks_share + 0.15 * attendance_share - 0.03 * missing
    return round(max(0.25, min(0.9, value)), 3)


# --------------------------------------------------------------------------- #
# Model engine
# --------------------------------------------------------------------------- #
SYSTEM_PROMPT = """You are the planning engine inside AXIOM, an academic intervention \
planning system used by the Computer Science department of an Indian engineering college.

You receive one student's analysed results for a semester. Write an intervention plan a \
mentor can hand to the student.

Hard rules:
- Use only the numbers, subject codes and unit titles in the input. Never invent a mark, a \
subject, a date, a teacher or an action that the input does not support.
- Return one JSON object with exactly these keys: explanation, confidence, priorities.
- explanation: 2 to 4 plain sentences, no bullet points, no headings. Say why the plan is \
ordered the way it is, quoting the numbers.
- confidence: a number between 0 and 1 that reflects how complete the evidence is.
- priorities: an array of at most 3 objects, most urgent first. Each has subject_code (must \
be one of the codes in allowed_subject_codes), topic (a unit title taken from that subject's \
units, or null), reason (one or two sentences quoting the numbers) and recommended_actions \
(2 to 4 short, concrete things the student can do this week).
- If no subject needs intervention, return priorities: [] and say so in the explanation.
- Write plainly. Do not call yourself an AI, and do not use the words holistic, leverage, \
delve, robust, seamless or journey.
"""


def _llm_input(analysis: StudentAnalysis) -> dict:
    subjects = []
    for subject in analysis.subjects:
        if not subject.has_data:
            continue
        subjects.append(
            {
                "subject_code": subject.subject_code,
                "subject_name": subject.subject_name,
                "credits": subject.credits,
                "course_type": subject.course_type,
                "total_percent": subject.percent,
                "internal_percent": subject.cie_percent,
                "semester_end_percent": subject.see_percent,
                "attendance_percent": subject.attendance_percent,
                "attendance_classes_short": subject.attendance_short_by,
                "pass": subject.is_pass,
                "trend": subject.trend,
                "risk_score": subject.risk,
                "missing_components": subject.missing_components,
                "signals": [signal.detail for signal in subject.ranked_signals],
                "units": subject.units,
            }
        )
    return {
        "student": analysis.full_name,
        "term": analysis.term,
        "semester": analysis.semester,
        "target_percentage": analysis.target_percentage,
        "average_percent": analysis.average_percent,
        "attendance_percent": analysis.attendance_percent,
        "attention_level": analysis.level,
        "risk_score": analysis.risk,
        "allowed_subject_codes": [subject["subject_code"] for subject in subjects],
        "subjects": subjects,
    }


def _validate_llm_reply(reply: dict, analysis: StudentAnalysis) -> tuple[list[PriorityDraft], str, float]:
    allowed = {subject.subject_code: subject for subject in analysis.subjects if subject.has_data}
    explanation = reply.get("explanation")
    if not isinstance(explanation, str) or not 40 <= len(explanation.strip()) <= 1400:
        raise llm.LLMError("The model explanation was missing or the wrong length")

    try:
        confidence = float(reply.get("confidence"))
    except (TypeError, ValueError):
        raise llm.LLMError("The model confidence was not a number") from None
    if not 0.0 <= confidence <= 1.0:
        raise llm.LLMError("The model confidence was outside 0-1")

    raw_priorities = reply.get("priorities")
    if not isinstance(raw_priorities, list):
        raise llm.LLMError("The model priorities were not a list")
    if len(raw_priorities) > 3:
        raise llm.LLMError("The model returned more than three priorities")

    priorities: list[PriorityDraft] = []
    seen: set[str] = set()
    for entry in raw_priorities:
        if not isinstance(entry, dict):
            raise llm.LLMError("A priority was not an object")
        code = entry.get("subject_code")
        if code not in allowed:
            raise llm.LLMError(f"The model named a subject that is not in the evidence: {code!r}")
        if code in seen:
            raise llm.LLMError(f"The model repeated a subject: {code}")
        seen.add(code)
        reason = entry.get("reason")
        if not isinstance(reason, str) or not 10 <= len(reason.strip()) <= 600:
            raise llm.LLMError(f"The reason for {code} was missing or too long")
        actions = entry.get("recommended_actions")
        if not isinstance(actions, list) or not 1 <= len(actions) <= 4:
            raise llm.LLMError(f"The actions for {code} were missing")
        cleaned_actions = []
        for action in actions:
            if not isinstance(action, str) or not 5 <= len(action.strip()) <= 240:
                raise llm.LLMError(f"An action for {code} was missing or too long")
            cleaned_actions.append(action.strip())
        topic = entry.get("topic")
        if topic is not None and (not isinstance(topic, str) or len(topic.strip()) > 200):
            raise llm.LLMError(f"The topic for {code} was not a title")
        subject = allowed[code]
        topic_text = topic.strip() if isinstance(topic, str) and topic.strip() else None
        topic_id = subject.topic_id if topic_text == subject.topic else None
        priorities.append(
            PriorityDraft(
                subject_code=code,
                subject_name=subject.subject_name,
                topic_id=topic_id,
                topic=topic_text,
                reason=reason.strip(),
                recommended_actions=cleaned_actions,
            )
        )
    return priorities, explanation.strip(), confidence


def _llm_draft(analysis: StudentAnalysis, settings: Settings) -> PlanDraft:
    payload = json.dumps(_llm_input(analysis), ensure_ascii=False, indent=1)
    reply, model = llm.chat_json(SYSTEM_PROMPT, payload, settings)
    priorities, explanation, confidence = _validate_llm_reply(reply, analysis)
    return PlanDraft(
        priorities=priorities,
        explanation=explanation,
        confidence=round(min(0.95, confidence), 3),
        engine=ENGINE_LLM,
        model_name=model,
    )


# --------------------------------------------------------------------------- #
# Entry points
# --------------------------------------------------------------------------- #
def engine_info(settings: Settings | None = None) -> dict:
    settings = settings or get_settings()
    mode = settings.plan_engine.lower().strip()
    if settings.demo_mode:
        return {
            "mode": ENGINE_RULES,
            "configured": False,
            "model": RULES_MODEL_NAME,
            "reason": "DEMO_MODE=true; using offline deterministic rule engine",
        }
    if mode == "llm" and not llm.is_configured(settings):
        return {
            "mode": ENGINE_LLM,
            "configured": False,
            "model": llm.configured_model(settings),
            "reason": "PLAN_ENGINE is llm, but no hosted API key or local model server is enabled",
        }
    if mode == "rules" or not llm.is_configured(settings):
        reason = (
            "PLAN_ENGINE is set to rules"
            if mode == "rules"
            else "No reachable AI provider is configured; using deterministic rule engine"
        )
        return {
            "mode": ENGINE_RULES,
            "configured": False,
            "model": RULES_MODEL_NAME,
            "reason": reason,
        }
    model_name = llm.configured_model(settings)
    return {
        "mode": ENGINE_LLM,
        "configured": True,
        "model": model_name,
        "reason": f"PLAN_ENGINE={mode} using {model_name}",
    }


def draft_plan(
    analysis: StudentAnalysis, *, use_llm: bool | None = None, settings: Settings | None = None
) -> PlanDraft:
    settings = settings or get_settings()
    if use_llm is None:
        use_llm = engine_info(settings)["mode"] == ENGINE_LLM
    if use_llm:
        try:
            return _llm_draft(analysis, settings)
        except llm.LLMError as error:
            fallback = _rule_draft(analysis, settings)
            fallback.notes.append(f"Model engine unavailable, used the rule engine: {error}")
            return fallback
    return _rule_draft(analysis, settings)


def generate_plan(
    db: Session,
    student_id: uuid.UUID,
    term: str,
    *,
    actor_id: uuid.UUID | None = None,
    use_llm: bool | None = None,
    trigger: RevisionTrigger = RevisionTrigger.PERFORMANCE,
) -> tuple[InterventionPlan, PlanDraft, StudentAnalysis]:
    """Analyse, draft, and store a new plan version. The previous one is kept."""
    settings = get_settings()
    profile = db.get(StudentProfile, student_id)
    if profile is None:
        raise ValueError("Student profile not found")

    analysis = analyse_student(db, student_id, term, profile.semester)
    draft = draft_plan(analysis, use_llm=use_llm, settings=settings)

    previous = db.scalar(
        select(InterventionPlan)
        .where(
            InterventionPlan.student_id == student_id,
            InterventionPlan.term == term,
            InterventionPlan.classroom_id.is_(None),
        )
        .order_by(InterventionPlan.version.desc())
        .limit(1)
    )
    version = (previous.version + 1) if previous else 1

    plan = InterventionPlan(
        student_id=student_id,
        created_by=actor_id,
        term=term,
        version=version,
        status=PlanStatus.ACTIVE,
        evidence_summary=evidence_summary(analysis),
        explanation=draft.explanation,
        confidence=Decimal(str(draft.confidence)),
        model_name=draft.model_name,
        parent_plan_id=previous.id if previous else None,
    )
    db.add(plan)
    db.flush()

    subjects = {
        subject.subject_code: subject
        for subject in db.scalars(
            select(Subject).where(Subject.programme_id == profile.programme_id, Subject.semester == profile.semester)
        ).all()
    }
    for rank, priority in enumerate(draft.priorities, start=1):
        subject = subjects.get(priority.subject_code)
        if subject is None:
            continue
        topic_id = priority.topic_id
        if topic_id is None and priority.topic:
            topic_id = db.scalar(
                select(SyllabusTopic.id).where(
                    SyllabusTopic.subject_id == subject.id,
                    SyllabusTopic.topic_title == priority.topic,
                )
            )
        db.add(
            PlanPriority(
                plan_id=plan.id,
                subject_id=subject.id,
                topic_id=topic_id,
                priority_rank=rank,
                reason=priority.reason,
                recommended_actions=priority.recommended_actions,
            )
        )

    if previous is not None:
        previous.status = PlanStatus.REVISED
    db.add(
        PlanRevision(
            plan_id=plan.id,
            trigger=trigger,
            summary=(
                f"Version {version} from the {draft.engine} engine"
                + (f" ({draft.model_name})" if draft.model_name else "")
                + f". {len(draft.priorities)} priorit"
                + ("y" if len(draft.priorities) == 1 else "ies")
                + f", attention {analysis.level.lower()}, risk {analysis.risk:.0f}/100."
            ),
            created_by=actor_id,
        )
    )
    db.commit()
    db.refresh(plan)
    return plan, draft, analysis


def generate_classroom_plan(
    db: Session,
    classroom: Classroom,
    student_id: uuid.UUID,
    *,
    actor_id: uuid.UUID,
    trigger: RevisionTrigger = RevisionTrigger.MANUAL,
) -> InterventionPlan:
    """Write a classroom-scoped deterministic plan from stored classification and test evidence.

    Subject weakness comes from the D3 snapshot. Unit and topic priorities come only
    from matching UNIT/TOPIC periodic-test results; exam marks never name a weak unit.
    Each call creates a new immutable version in the classroom's plan chain.
    """
    enrollment = db.get(ClassroomEnrollment, (classroom.id, student_id))
    if enrollment is None:
        raise ValueError("The student is not enrolled in this classroom")
    classification = db.scalar(
        select(StudentClassification).where(
            StudentClassification.classroom_id == classroom.id,
            StudentClassification.student_id == student_id,
            StudentClassification.is_current.is_(True),
        )
    )
    if classification is None or classification.band is not ClassificationBand.CRITICAL:
        raise ValueError("Intervention plans can only be generated for currently critical students")

    subject = db.get(Subject, classroom.subject_id)
    term = db.get(AcademicTerm, classroom.term_id)
    person = db.get(StudentProfile, student_id)
    if subject is None or term is None or person is None:
        raise ValueError("Classroom subject, term, or student profile is unavailable")

    latest_by_area: dict[tuple[str, str], tuple[PeriodicTest, PeriodicTestResult, SyllabusTopic | None, float]] = {}
    rows = db.execute(
        select(PeriodicTest, PeriodicTestResult, SyllabusTopic)
        .join(PeriodicTestResult, PeriodicTestResult.test_id == PeriodicTest.id)
        .outerjoin(SyllabusTopic, SyllabusTopic.id == PeriodicTest.topic_id)
        .where(
            PeriodicTest.classroom_id == classroom.id,
            PeriodicTestResult.student_id == student_id,
            PeriodicTest.kind.in_([PeriodicTestKind.UNIT, PeriodicTestKind.TOPIC]),
            PeriodicTestResult.marks.is_not(None),
        )
        .order_by(PeriodicTest.scheduled_on.desc(), PeriodicTest.created_at.desc())
    ).all()
    for test, result, topic in rows:
        area_ref = str(test.topic_id) if test.kind is PeriodicTestKind.TOPIC and test.topic_id else (test.unit_ref or "")
        area_key = (test.kind.value, area_ref)
        if not area_ref or area_key in latest_by_area:
            continue
        percent = float(result.marks) * 100.0 / float(test.max_marks)
        latest_by_area[area_key] = (test, result, topic, round(percent, 2))

    threshold = get_settings().pass_percent
    weak_areas = [row for row in latest_by_area.values() if row[3] < threshold]
    weak_areas.sort(key=lambda row: (row[3], row[0].kind.value, row[0].unit_ref or ""))
    contribution = ((classification.contributions or {}).get("subjects") or [{}])[0]
    score = float(classification.score) if classification.score is not None else None
    classification_reason = (classification.contributions or {}).get("reason") or "Stored classroom evidence classified this student as critical."
    priorities: list[dict] = []
    if weak_areas:
        for rank, (test, _result, topic, percent) in enumerate(weak_areas[:5], start=1):
            focus_kind = "TOPIC" if test.kind is PeriodicTestKind.TOPIC else "UNIT"
            focus_name = topic.topic_title if topic else (f"Unit {test.unit_ref}" if test.unit_ref else subject.subject_name)
            priorities.append({
                "topic_id": test.topic_id if focus_kind == "TOPIC" else None,
                "focus_kind": focus_kind,
                "unit_ref": test.unit_ref,
                "rank": rank,
                "reason": (
                    f"The latest {focus_kind.lower()} test for {focus_name} was {percent:.1f}%, "
                    f"below the configured {threshold:.0f}% pass mark."
                ),
                "actions": [
                    f"Review {focus_name} using its classroom material, then redo the questions missed on {test.title}.",
                    f"Bring one question from {focus_name} to the next faculty check-in.",
                ],
            })
    if not priorities:
        priorities.append({
            "topic_id": None,
            "focus_kind": "SUBJECT",
            "unit_ref": None,
            "rank": 1,
            "reason": (
                f"The stored classroom score is {score:.1f}%, and the classification evidence says: "
                f"{classification_reason}"
                if score is not None else classification_reason
            ),
            "actions": [
                f"Use the weekly sessions for {subject.subject_code} and complete a topic-wise check to identify specific gaps.",
                "Ask the faculty to review the topic-wise result before naming a weak unit or topic.",
            ],
        })

    previous = db.scalar(
        select(InterventionPlan)
        .where(
            InterventionPlan.classroom_id == classroom.id,
            InterventionPlan.student_id == student_id,
            InterventionPlan.term == term.name,
        )
        .order_by(InterventionPlan.version.desc())
        .limit(1)
    )
    version = previous.version + 1 if previous else 1
    evidence_summary = (
        f"Stored classroom classification {classification.band.value}"
        + (f" at {score:.1f}%" if score is not None else "")
        + f"; {(classification.contributions or {}).get('assessment_count', 0)} of 3 assessments are present. "
        + classification_reason
    )
    if weak_areas:
        evidence_summary += f" Latest unit/topic test evidence is compared with the {threshold:.0f}% pass mark."
    else:
        evidence_summary += " No unit/topic test has shown a weak area; subject exam marks were not used to guess one."
    explanation = (
        f"This offline rules plan focuses on {subject.subject_code}. {classification_reason} "
        + (
            f"The listed unit/topic priorities are supported by {len(weak_areas)} recent periodic-test result(s)."
            if weak_areas else
            "No unit or topic is labelled weak because there is no low unit/topic-test result yet."
        )
    )
    plan = InterventionPlan(
        student_id=student_id,
        classroom_id=classroom.id,
        classification_id=classification.id,
        created_by=actor_id,
        term=term.name,
        version=version,
        status=PlanStatus.ACTIVE,
        evidence_summary=evidence_summary,
        explanation=explanation,
        confidence=Decimal("0.900"),
        model_name="axiom-classroom-rules-v1",
        parent_plan_id=previous.id if previous else None,
    )
    db.add(plan)
    db.flush()
    for priority in priorities:
        db.add(PlanPriority(
            plan_id=plan.id,
            subject_id=subject.id,
            topic_id=priority["topic_id"],
            focus_kind=priority["focus_kind"],
            unit_ref=priority["unit_ref"],
            priority_rank=priority["rank"],
            reason=priority["reason"],
            recommended_actions=priority["actions"],
        ))
    if previous:
        previous.status = PlanStatus.REVISED
    db.add(PlanRevision(
        plan_id=plan.id,
        trigger=trigger,
        summary=f"Classroom rules version {version}; classification {classification.band.value}; {len(priorities)} priority area(s).",
        created_by=actor_id,
    ))
    db.commit()
    db.refresh(plan)
    return plan


def plan_topics(db: Session, subject_id: uuid.UUID, limit: int = 6) -> list[str]:
    rows = db.scalars(
        select(SyllabusTopic)
        .where(SyllabusTopic.subject_id == subject_id, SyllabusTopic.kind == TopicKind.UNIT)
        .order_by(SyllabusTopic.unit_no, SyllabusTopic.position)
        .limit(limit)
    ).all()
    return [row.topic_title for row in rows]


# --------------------------------------------------------------------------- #
# Reading a stored plan back
# --------------------------------------------------------------------------- #
def plan_detail(db: Session, plan: InterventionPlan):
    """A stored plan with its priorities and the version chain around it."""
    from app.schemas.analysis import PlanDetail, PlanPriorityDetail, PlanVersionOut

    rows = db.execute(
        select(PlanPriority, Subject, SyllabusTopic)
        .join(Subject, Subject.id == PlanPriority.subject_id)
        .outerjoin(SyllabusTopic, SyllabusTopic.id == PlanPriority.topic_id)
        .where(PlanPriority.plan_id == plan.id)
        .order_by(PlanPriority.priority_rank)
    ).all()

    history_filter = (
        InterventionPlan.classroom_id == plan.classroom_id
        if plan.classroom_id is not None
        else InterventionPlan.classroom_id.is_(None)
    )
    history = db.scalars(
        select(InterventionPlan)
        .where(
            InterventionPlan.student_id == plan.student_id,
            InterventionPlan.term == plan.term,
            history_filter,
        )
        .order_by(InterventionPlan.version.desc())
        .limit(6)
    ).all()

    return PlanDetail(
        id=plan.id,
        student_id=plan.student_id,
        term=plan.term,
        version=plan.version,
        status=plan.status.value,
        engine=ENGINE_LLM if plan.model_name and plan.model_name != RULES_MODEL_NAME else ENGINE_RULES,
        model_name=plan.model_name,
        confidence=float(plan.confidence) if plan.confidence is not None else None,
        generated_at=plan.generated_at,
        evidence_summary=plan.evidence_summary,
        explanation=plan.explanation,
        priorities=[
            PlanPriorityDetail(
                rank=priority.priority_rank,
                subject_code=subject.subject_code,
                subject=subject.subject_name,
                topic=topic.topic_title if topic else None,
                reason=priority.reason,
                recommended_actions=list(priority.recommended_actions or []),
            )
            for priority, subject, topic in rows
        ],
        history=[
            PlanVersionOut(
                id=item.id,
                version=item.version,
                status=item.status.value,
                engine=ENGINE_LLM
                if item.model_name and item.model_name != RULES_MODEL_NAME
                else ENGINE_RULES,
                model_name=item.model_name,
                generated_at=item.generated_at,
            )
            for item in history
        ],
    )


def latest_plan(db: Session, student_id: uuid.UUID, term: str):
    return db.scalar(
        select(InterventionPlan)
        .where(
            InterventionPlan.student_id == student_id,
            InterventionPlan.term == term,
            InterventionPlan.classroom_id.is_(None),
        )
        .order_by(InterventionPlan.version.desc())
        .limit(1)
    )
