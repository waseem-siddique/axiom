"""Guided Micro-Lesson + Mastery Check generation and grading for study tasks."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import re
import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.config import Settings, get_settings
from app.models import (
    Classroom, Document, DocumentChunk, StudyTask, Subject, SyllabusTopic, TopicKind, User,
)
from app.services import ai_progress, rag
from app.services.llm import LLMError, chat_json_with_messages, is_configured


class ClassworkError(ValueError):
    pass


_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_unit_no(topic: SyllabusTopic | None, unit_ref: str | None) -> int | None:
    if topic is not None and topic.unit_no:
        return int(topic.unit_no)
    if not unit_ref:
        return None
    cleaned = str(unit_ref).lower().replace("unit", "").strip()
    return int(cleaned) if cleaned.isdigit() else None


def _retrieve_evidence(
    db: Session,
    classroom: Classroom,
    task: StudyTask,
    *,
    actor: User | None,
    settings: Settings,
) -> dict:
    subject = db.get(Subject, classroom.subject_id)
    topic = db.get(SyllabusTopic, task.topic_id) if task.topic_id is not None else None
    unit_no = _parse_unit_no(topic, task.unit_ref)
    unit_row = (
        db.scalar(
            select(SyllabusTopic).where(
                SyllabusTopic.subject_id == classroom.subject_id,
                SyllabusTopic.kind == TopicKind.UNIT,
                SyllabusTopic.unit_no == unit_no,
            )
        )
        if unit_no is not None
        else None
    )
    focus_label = (
        topic.topic_title
        if topic is not None
        else (unit_row.topic_title if unit_row is not None else (task.unit_ref or "Study session"))
    )
    ai_progress.emit_step(
        "classwork_retrieve",
        f"Retrieving uploaded notes · {focus_label}",
        detail=f"Unit {unit_no or '—'} · loading teacher study material for this session",
    )

    if topic is not None and topic.kind is TopicKind.TOPIC:
        rows = rag.retrieve_topic_study_chunks(
            db, classroom_id=classroom.id, subject_id=classroom.subject_id, topic=topic, limit=10,
        )
    else:
        rows = rag.retrieve_unit_study_chunks(
            db, classroom_id=classroom.id, subject_id=classroom.subject_id, unit_no=unit_no, limit=10,
        )

    sources: list[dict] = []
    seen_prefixes: set[str] = set()
    material_parts: list[str] = []

    for chunk, doc in rows:
        clean = rag.sanitize_text(chunk.text or "").strip()
        if not clean:
            continue
        key = clean[:100].lower()
        if key in seen_prefixes:
            continue
        seen_prefixes.add(key)
        sources.append({
            "title": doc.title,
            "unit_no": chunk.unit_no or doc.unit_no,
            "page": chunk.page,
            "snippet": clean[:260],
        })
        material_parts.append(
            f"[Source: {doc.title}; unit={chunk.unit_no or 'n/a'}; page={chunk.page or 'n/a'}]\n{clean[:2200]}"
        )
        if len(sources) >= 6:
            break

    return {
        "subject_code": subject.subject_code if subject else "",
        "subject_name": subject.subject_name if subject else "",
        "unit_no": unit_no,
        "unit_title": unit_row.topic_title if unit_row else (f"Unit {unit_no}" if unit_no else "Course Review"),
        "focus_label": focus_label,
        "sources": sources[:6],
        "source_text": "\n\n".join(material_parts)[:14000],
        "syllabus_notes": "",
    }


def _clean_text_list(value, *, max_items: int, max_len: int = 500) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        text = str(item or "").strip()
        if text:
            out.append(text[:max_len])
        if len(out) >= max_items:
            break
    return out


def _normalize_llm_payload(raw: dict, *, focus_label: str, sources: list[dict], model: str) -> dict:
    if not isinstance(raw, dict):
        raise ClassworkError("Model returned an empty classwork payload")
    summary = str(raw.get("summary") or "").strip()
    takeaways = _clean_text_list(raw.get("key_takeaways"), max_items=5, max_len=360)
    raw_examples = raw.get("worked_examples")
    if len(summary) < 40 or not takeaways or not isinstance(raw_examples, list) or not raw_examples:
        raise ClassworkError("Model response lacked required micro-lesson sections")

    worked_examples = []
    for idx, ex in enumerate(raw_examples[:2], start=1):
        if not isinstance(ex, dict):
            continue
        problem = str(ex.get("problem") or "").strip()
        answer = str(ex.get("answer") or "").strip()
        steps = _clean_text_list(ex.get("steps"), max_items=6, max_len=360)
        if problem and steps and answer:
            worked_examples.append({
                "title": str(ex.get("title") or f"Worked Example {idx}").strip()[:140],
                "problem": problem[:700],
                "steps": steps,
                "answer": answer[:500],
            })
    if not worked_examples:
        raise ClassworkError("Model response lacked valid worked examples")

    raw_questions = raw.get("mastery_questions")
    if not isinstance(raw_questions, list) or not (3 <= len(raw_questions) <= 5):
        raise ClassworkError("Mastery check needs 3 to 5 questions")

    questions = []
    for idx, q in enumerate(raw_questions[:5], start=1):
        if not isinstance(q, dict):
            raise ClassworkError("Incomplete mastery question")
        prompt_text = str(q.get("question") or "").strip()
        options = q.get("options")
        correct = q.get("correct_option")
        if (
            not prompt_text
            or not isinstance(options, list)
            or len(options) != 4
            or not isinstance(correct, int)
            or not (0 <= correct <= 3)
        ):
            raise ClassworkError("Invalid mastery question format")
        cleaned_opts = [str(opt or "").strip()[:300] for opt in options]
        if any(not opt for opt in cleaned_opts):
            raise ClassworkError("Empty mastery option")
        questions.append({
            "id": f"m{idx}",
            "question": prompt_text[:700],
            "options": cleaned_opts,
            "correct_option": correct,
            "explanation": str(q.get("explanation") or "Review the micro-lesson takeaway above.").strip()[:600],
        })

    return {
        "version": 1,
        "lesson": {
            "title": str(raw.get("title") or f"Micro-Lesson · {focus_label}").strip()[:160],
            "summary": summary[:3200],
            "key_takeaways": takeaways,
            "worked_examples": worked_examples,
            "sources": sources,
            "model": model,
            "mode": "llm",
            "fallback_reason": None,
            "generated_at": _now_iso(),
        },
        "mastery_questions": questions,
        "attempt": None,
    }


def _extract_sentences(text: str) -> list[str]:
    cleaned = re.sub(r"\[Source:[^\]]+\]", " ", text)
    cleaned = re.sub(r"\[Syllabus outline\]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    sentences = []
    for piece in _SENTENCE_SPLIT.split(cleaned):
        piece = piece.strip(" -•\t\r\n")
        if 32 <= len(piece) <= 220:
            sentences.append(piece)
        if len(sentences) >= 10:
            break
    return sentences


def _deterministic_lesson(
    evidence: dict,
    task: StudyTask,
    *,
    mode: str,
    fallback_reason: str | None = None,
) -> dict:
    focus = evidence["focus_label"]
    unit_label = (
        f"Unit {evidence['unit_no']} ({evidence['unit_title']})"
        if evidence["unit_no"] is not None
        else evidence["unit_title"]
    )
    sentences = _extract_sentences(evidence["source_text"] or evidence["syllabus_notes"] or "")
    snippets = [src["snippet"] for src in evidence["sources"] if src.get("snippet")]

    if sentences:
        summary_body = " ".join(sentences[:4])
    elif snippets:
        summary_body = " ".join(snippets[:2])
    else:
        summary_body = (
            f"This session reinforces {focus} under {unit_label} in "
            f"{evidence['subject_code']} {evidence['subject_name']}. "
            f"Focus on definitions, underlying mechanism, and step-by-step problem application."
        )

    summary = (
        f"{summary_body}\n\n"
        f"Study goal: {task.activity}"
    )

    takeaways = sentences[1:5] if len(sentences) >= 3 else [
        f"Identify the core definitions and role of {focus} within {unit_label}.",
        f"Trace at least one concrete example without looking at notes first.",
        f"Connect {focus} to common exam/quiz pitfalls before marking the session complete.",
    ]

    worked_examples = [
        {
            "title": f"Worked Walkthrough · Applying {focus}",
            "problem": (
                f"Suppose an assessment asks you to explain {focus} ({unit_label}) cleanly and avoid "
                f"common conceptual errors using your course material."
            ),
            "steps": [
                f"State the core principle of {focus}: {takeaways[0]}",
                f"Outline how it operates step-by-step or where it applies in {evidence['subject_code']}.",
                f"Verify edge cases or assumptions against the source material before finalizing.",
            ],
            "answer": (
                sentences[0]
                if sentences
                else f"A complete answer defines {focus}, walks through each step clearly, and verifies the result."
            ),
        }
    ]
    if len(sentences) >= 5:
        worked_examples.append({
            "title": f"Verification Example · Concept Check on {focus}",
            "problem": f"How would you contrast the primary rule of {focus} against a common misconception?",
            "steps": [
                f"Recall the retrieved note statement: \"{sentences[2]}\"",
                f"Check boundary conditions or prerequisites before selecting an answer.",
            ],
            "answer": sentences[min(3, len(sentences) - 1)],
        })

    # Build 3 grounded comprehension questions derived directly from the session facts above.
    source_titles = [src["title"] for src in evidence["sources"] if src.get("title")]
    primary_source = source_titles[0] if source_titles else f"{evidence['subject_code']} syllabus & notes"
    fact_a = takeaways[0]
    fact_b = takeaways[1] if len(takeaways) > 1 else takeaways[0]

    mastery_questions = [
        {
            "id": "m1",
            "question": f"Which key idea best summarizes the focus of {focus} in this micro-lesson?",
            "options": [
                fact_a[:260],
                f"Skipping {focus} completely and memorizing unrelated unit formulas only.",
                f"Treating {unit_label} as optional with no connection to {evidence['subject_code']}.",
                "Relying only on guesswork without reviewing retrieved course material.",
            ],
            "correct_option": 0,
            "explanation": f"As covered in {primary_source}, this micro-lesson directly builds on: {fact_a}",
        },
        {
            "id": "m2",
            "question": f"During the worked walkthrough for {focus}, what should you do right after stating the core rule?",
            "options": [
                "Submit without checking any conditions or steps.",
                f"Trace how {focus} applies step-by-step and verify assumptions against notes.",
                "Ignore prerequisites and skip intermediate reasoning steps.",
                "Replace retrieved evidence with unverified assumptions.",
            ],
            "correct_option": 1,
            "explanation": "Following a structured step-by-step trace and checking edge conditions prevents repeatable quiz mistakes.",
        },
        {
            "id": "m3",
            "question": f"What secondary check helps confirm mastery of {focus} before completing this study task?",
            "options": [
                "Re-reading only the cover page without solving any example.",
                "Avoiding self-testing until the end-of-semester examination.",
                fact_b[:260],
                f"Removing {focus} from {unit_label} revision completely.",
            ],
            "correct_option": 2,
            "explanation": f"Active recall and verification reinforce {focus}: {fact_b}",
        },
    ]

    return {
        "version": 1,
        "lesson": {
            "title": f"Micro-Lesson · {focus}",
            "summary": summary[:3200],
            "key_takeaways": takeaways[:5],
            "worked_examples": worked_examples[:2],
            "sources": evidence["sources"],
            "model": "deterministic-grounded" if mode == "demo" else "grounded-extract",
            "mode": mode,
            "fallback_reason": fallback_reason,
            "generated_at": _now_iso(),
        },
        "mastery_questions": mastery_questions,
        "attempt": None,
    }


def serialize_classwork(payload: dict | None, *, include_solutions: bool = False) -> dict:
    data = payload if isinstance(payload, dict) else {}
    lesson = data.get("lesson")
    questions = data.get("mastery_questions") or []
    attempt = data.get("attempt")
    if not isinstance(lesson, dict) or not questions:
        return {
            "generated": False,
            "lesson": None,
            "mastery_questions": [],
            "attempt": None,
        }

    reveal = include_solutions or isinstance(attempt, dict)
    public_questions = []
    for q in questions:
        item = {
            "id": q["id"],
            "question": q["question"],
            "options": q["options"],
        }
        if reveal:
            item["correct_option"] = q["correct_option"]
            item["explanation"] = q.get("explanation") or ""
        public_questions.append(item)

    return {
        "generated": True,
        "lesson": lesson,
        "mastery_questions": public_questions,
        "attempt": attempt,
    }


def get_task_classwork(
    task: StudyTask,
    *,
    is_faculty: bool = False,
) -> dict:
    return serialize_classwork(getattr(task, "classwork_payload", None), include_solutions=is_faculty)


def generate_task_classwork(
    db: Session,
    classroom: Classroom,
    task: StudyTask,
    *,
    actor: User | None = None,
    force: bool = False,
    settings: Settings | None = None,
) -> dict:
    cfg = settings or get_settings()
    is_faculty = actor is not None and actor.role.value in {"FACULTY", "ADMIN"}
    existing = getattr(task, "classwork_payload", None)
    if not force and isinstance(existing, dict) and existing.get("lesson") and existing.get("mastery_questions"):
        ai_progress.finish_operation("Loaded saved guided micro-lesson and mastery check.")
        return serialize_classwork(existing, include_solutions=is_faculty)

    evidence = _retrieve_evidence(db, classroom, task, actor=actor, settings=cfg)
    focus = evidence["focus_label"]
    if not evidence["sources"] or len((evidence["source_text"] or "").strip()) < 40:
        raise ClassworkError(
            f"No uploaded study notes found for {focus} "
            f"(Unit {evidence['unit_no'] or '—'}). Ask your faculty to upload unit or topic notes in Stream → Materials."
        )

    if cfg.demo_mode or not is_configured(cfg):
        mode = "demo" if cfg.demo_mode else "grounded-extract"
        reason = (
            "DEMO_MODE is enabled; generated offline from classroom material."
            if cfg.demo_mode
            else "No live AI model configured; generated offline from classroom material."
        )
        ai_progress.emit_step(
            "classwork_author",
            f"Building grounded micro-lesson · {focus}",
            detail="Synthesizing summary, worked example, and 3 mastery questions from indexed notes",
        )
        stored = _deterministic_lesson(evidence, task, mode=mode, fallback_reason=reason)
    else:
        ai_progress.emit_step(
            "classwork_author",
            f"Drafting guided micro-lesson · {focus}",
            detail="Generating summary, 1-2 worked examples, and 3-5 mastery questions",
        )
        prompt_payload = {
            "subject": f"{evidence['subject_code']} {evidence['subject_name']}",
            "unit": f"Unit {evidence['unit_no'] or '—'} · {evidence['unit_title']}",
            "topic": focus,
            "task_activity": task.activity,
            "indexed_sources": evidence["source_text"] or evidence["syllabus_notes"] or focus,
        }
        try:
            raw, model, _usage = chat_json_with_messages([
                {"role": "system", "content": _CLASSWORK_PROMPT},
                {"role": "user", "content": json.dumps(prompt_payload, ensure_ascii=False)},
            ], cfg, max_tokens=2600, timeout=180, total_timeout=300)
            stored = _normalize_llm_payload(
                raw, focus_label=focus, sources=evidence["sources"], model=model,
            )
        except (LLMError, ClassworkError) as exc:
            stored = _deterministic_lesson(
                evidence, task, mode="grounded-fallback", fallback_reason=str(exc),
            )

    task.classwork_payload = stored
    if hasattr(task, "_sa_instance_state"):
        flag_modified(task, "classwork_payload")
    db.commit()
    db.refresh(task)

    summary_msg = (
        f"Ready: {stored['lesson']['title']} with "
        f"{len(stored['lesson']['worked_examples'])} worked example(s) and "
        f"{len(stored['mastery_questions'])} mastery check question(s)."
    )
    ai_progress.finish_operation(summary_msg)
    return serialize_classwork(stored, include_solutions=is_faculty)


def submit_mastery_check(
    db: Session,
    task: StudyTask,
    student_id: uuid.UUID,
    answers: list[dict],
) -> dict:
    if task.student_id != student_id:
        raise ClassworkError("Task not found for this student")
    payload = dict(getattr(task, "classwork_payload", None) or {})
    questions = payload.get("mastery_questions") or []
    if not questions:
        raise ClassworkError("Generate the guided micro-lesson before submitting the mastery check")

    by_id = {q["id"]: q for q in questions}
    selected_by_id: dict[str, int] = {}
    for row in answers:
        qid = str(row.get("question_id") or "")
        option = row.get("selected_option")
        if qid not in by_id:
            raise ClassworkError(f"Unknown question '{qid}'")
        if not isinstance(option, int) or not (0 <= option <= 3):
            raise ClassworkError("Select a valid answer option")
        if qid in selected_by_id:
            raise ClassworkError("Answer each question only once")
        selected_by_id[qid] = option

    if len(selected_by_id) != len(questions):
        raise ClassworkError("Answer every mastery check question before submitting")

    graded_answers = []
    correct_count = 0
    for q in questions:
        chosen = selected_by_id[q["id"]]
        is_correct = chosen == int(q["correct_option"])
        correct_count += int(is_correct)
        graded_answers.append({
            "question_id": q["id"],
            "selected_option": chosen,
            "is_correct": is_correct,
        })

    total = len(questions)
    percent = round(correct_count * 100.0 / total, 1)
    attempt = {
        "answers": graded_answers,
        "correct_count": correct_count,
        "total_questions": total,
        "percent": percent,
        "passed": percent >= 60.0,
        "submitted_at": _now_iso(),
    }
    payload["attempt"] = attempt
    task.classwork_payload = payload
    if hasattr(task, "_sa_instance_state"):
        flag_modified(task, "classwork_payload")
    db.commit()
    db.refresh(task)

    from app.services.study_tasks import task_rows

    return {
        "attempt": attempt,
        "classwork": serialize_classwork(payload, include_solutions=True),
        "task": task_rows(db, [task])[0],
    }


_CLASSWORK_PROMPT = """Create a Guided Micro-Lesson and short Mastery Check grounded strictly in the supplied course material.
Return valid JSON matching this exact structure:
{
  "title": "Micro-Lesson: <Topic>",
  "summary": "2-3 concise paragraphs summarizing the retrieved course notes clearly for a struggling student.",
  "key_takeaways": ["3 to 5 clear bullet strings"],
  "worked_examples": [
    {
      "title": "Worked Example 1: ...",
      "problem": "Concrete question or scenario",
      "steps": ["Step 1 ...", "Step 2 ...", "Step 3 ..."],
      "answer": "Final answer and brief takeaway"
    }
  ],
  "mastery_questions": [
    {
      "question": "Short concept/application MCQ question",
      "options": ["Option A", "Option B", "Option C", "Option D"],
      "correct_option": 0,
      "explanation": "Why this option is right and why distractors are wrong"
    }
  ]
}
Requirements:
- Include 1 or 2 worked_examples with concrete, step-by-step solutions.
- Include 3 to 5 mastery_questions with 4 distinct options each and integer correct_option (0-3).
- Base every explanation only on supplied sources; return pure JSON without markdown fences."""
