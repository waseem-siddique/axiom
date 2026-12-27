"""Bounded PLAN -> TOOL_CALL -> OBSERVE -> ANSWER runtime with replay & fallback."""
from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.guardrails import (
    FinalAnswerAction, RedactionMap, ToolCallAction, parse_agent_action, verify_grounding,
)
from app.agents.registry import ToolContext, ToolExecutionError
from app.agents.specialists import SPECIALISTS, SpecialistSpec, deterministic_sequence, summarize_observations
from app.agents.tools import REGISTRY
from app.core.config import Settings, get_settings
from app.models import AgentFeedback, AgentRun, AgentStep, Classroom, ClassroomEnrollment, Role, StudentProfile, Subject, User
from app.services import ai_progress, llm
from app.services.classrooms import ClassroomScopeError, classroom_scope
from app.services.faculty_scope import find_student
from app.services.reports import jsonable

COST_PER_1K_PROMPT = 0.00015
COST_PER_1K_COMPLETION = 0.00060

_TOOL_ACTIVITY = {
    "get_classification_evidence": "Reviewing the assessment evidence",
    "get_student_analysis": "Checking saved learning progress",
    "get_student_marks": "Checking recorded assessment results",
    "get_student_attendance": "Checking attendance records",
    "get_student_target": "Checking the learning target",
    "get_plan_history": "Reviewing the intervention plan",
    "get_study_tasks": "Checking the study schedule",
    "get_study_progress": "Checking topic completion progress",
    "search_syllabus": "Searching the registered syllabus and notes",
    "list_syllabus_units": "Checking the registered unit and topic map",
    "list_critical_students": "Reviewing classroom assessment evidence",
    "list_notes": "Finding faculty course notes",
    "list_periodic_tests": "Reviewing quiz and test attempts",
    "create_plan_version": "Preparing an updated intervention plan",
    "create_study_week": "Preparing a study schedule",
    "recover_tasks": "Checking missed-task recovery options",
    "generate_follow_up_report": "Preparing a classroom follow-up summary",
    "write_followup_note": "Preparing a follow-up note",
    "scan_data_quality": "Checking classroom data quality",
    "send_notice": "Preparing a classroom notice",
}


def _activity_label(phase: str, tool_name: str | None = None) -> str:
    """Translate an internal agent step into a safe, user-facing action label."""
    if phase == "TOOL_CALL":
        return _TOOL_ACTIVITY.get(tool_name or "", "Checking AXIOM classroom records")
    if phase == "PLAN":
        return "Selecting relevant AXIOM evidence"
    if phase == "OBSERVE":
        return "Reviewing the retrieved evidence"
    if phase == "REPAIR":
        return "Validating the response and its evidence"
    if phase == "FALLBACK":
        return "Switching to the available fallback workflow"
    if phase == "ANSWER":
        return "Preparing an evidence-grounded answer"
    return "Working with AXIOM evidence"


def agent_status(settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    configured = settings.agent_mode.lower().strip()
    if configured not in {"off", "deterministic", "llm", "auto"}:
        configured = "auto"
    llm_ok = llm.is_configured(settings)

    if configured == "off":
        mode = "off"
        reason = "AGENT_MODE is set to off."
    elif settings.demo_mode:
        mode = "deterministic"
        reason = "DEMO_MODE=true forces offline deterministic agent execution."
    elif configured == "deterministic":
        mode = "deterministic"
        reason = "AGENT_MODE=deterministic runs the heuristic tool loop offline."
    elif configured == "llm":
        if llm_ok:
            mode = "llm"
            reason = f"AGENT_MODE=llm using the {settings.llm_provider} provider order with Ollama/API failover and deterministic fallback."
        else:
            mode = "deterministic"
            reason = "AGENT_MODE=llm without a configured model provider; falling back to deterministic mode."
    else:  # auto
        if llm_ok:
            mode = "llm"
            reason = f"AGENT_MODE=auto using the {settings.llm_provider} provider order with Ollama/API failover and deterministic fallback."
        else:
            mode = "deterministic"
            reason = "AGENT_MODE=auto with no model provider configured; running deterministic offline tool loop."

    return {
        "mode": mode,
        "configured_mode": configured,
        "llm_configured": llm_ok,
        "demo_mode": settings.demo_mode,
        "model": llm.configured_model(settings),
        "reason": reason,
        "limits": {
            "max_steps": settings.agent_max_steps,
            "max_tool_calls": settings.agent_max_tool_calls,
            "wall_time_seconds": settings.agent_wall_time_seconds,
            "max_tokens": settings.agent_max_tokens,
        },
        "specialists": [
            {
                "name": spec.name,
                "title": spec.title,
                "description": spec.description,
                "goal_hint": spec.goal_hint,
                "allowed_roles": list(spec.allowed_roles),
                "tools": list(spec.tools),
            }
            for spec in SPECIALISTS.values()
        ],
    }


def _build_redactor(
    db: Session,
    actor: User,
    classroom_id: uuid.UUID | None,
    student_id: uuid.UUID | None,
) -> RedactionMap:
    redactor = RedactionMap()
    redactor.add(actor.full_name, "[ACTOR_NAME]")
    redactor.add(actor.email, "[ACTOR_EMAIL]")
    if student_id is not None:
        user = db.get(User, student_id)
        profile = db.get(StudentProfile, student_id)
        if user:
            redactor.add(user.full_name, "[STUDENT_1]")
            redactor.add(user.email, "[STUDENT_EMAIL_1]")
        if profile:
            redactor.add(profile.roll_number, "[ROLL_1]")
            redactor.add(profile.phone, "[PHONE_1]")
    if classroom_id is not None:
        rows = db.execute(
            select(User, StudentProfile)
            .join(ClassroomEnrollment, ClassroomEnrollment.student_id == User.id)
            .join(StudentProfile, StudentProfile.user_id == User.id)
            .where(ClassroomEnrollment.classroom_id == classroom_id)
            .order_by(StudentProfile.roll_number)
            .limit(80)
        ).all()
        for idx, (user, profile) in enumerate(rows, start=1):
            redactor.add(user.full_name, f"[STUDENT_{idx}]")
            redactor.add(user.email, f"[EMAIL_{idx}]")
            redactor.add(profile.roll_number, f"[ROLL_{idx}]")
            redactor.add(profile.phone, f"[PHONE_{idx}]")
    return redactor


def _catalog_codes(db: Session, classroom_id: uuid.UUID | None, student_id: uuid.UUID | None) -> set[str]:
    if classroom_id is not None:
        room = db.get(Classroom, classroom_id)
        if room:
            subj = db.get(Subject, room.subject_id)
            return {subj.subject_code} if subj else set()
    if student_id is not None:
        profile = db.get(StudentProfile, student_id)
        if profile:
            return set(db.scalars(select(Subject.subject_code).where(
                Subject.programme_id == profile.programme_id,
                Subject.semester == profile.semester,
            )).all())
    return set(db.scalars(select(Subject.subject_code)).all())


def _record_step(
    db: Session,
    run_id: uuid.UUID,
    step_no: int,
    phase: str,
    thought: str,
    *,
    tool_name: str | None = None,
    tool_args: dict | None = None,
    tool_result: dict | None = None,
    error: str | None = None,
    tokens_used: int = 0,
    latency_ms: int = 0,
) -> AgentStep:
    step = AgentStep(
        run_id=run_id,
        step_no=step_no,
        phase=phase,
        # Keep only an action label in storage; private model reasoning is not needed
        # to animate progress or audit which evidence tools ran.
        thought=_activity_label(phase, tool_name),
        tool_name=tool_name,
        tool_args=jsonable(tool_args) if tool_args is not None else None,
        tool_result=jsonable(tool_result) if tool_result is not None else None,
        error=error[:1000] if error else None,
        tokens_used=tokens_used,
        latency_ms=latency_ms,
    )
    db.add(step)
    db.flush()
    progress = db.info.get("axiom_progress_callback")
    label = _activity_label(phase, tool_name)
    if callable(progress):
        try:
            progress(label)
        except Exception:  # a disconnected activity stream must not fail an agent run
            pass
    if ai_progress.current_op_id():
        ai_progress.emit_step(
            f"agent_step_{step_no}",
            label,
            status="error" if error else ("done" if phase == "ANSWER" else "running"),
            detail=error or (f"Tool: {tool_name}" if tool_name else ""),
        )
    return step


def _validate_run_scope(
    db: Session,
    actor: User,
    spec: SpecialistSpec,
    classroom_id: uuid.UUID | None,
    student_id: uuid.UUID | None,
) -> None:
    if actor.role.value not in spec.allowed_roles:
        raise PermissionError(f"Your role cannot run the '{spec.name}' specialist.")
    if actor.role is Role.STUDENT and student_id is not None and student_id != actor.id:
        raise PermissionError("Students can only run the coach agent for themselves.")
    if classroom_id is not None and actor.role.value != "ADMIN":
        try:
            classroom_scope(db, actor.id, classroom_id, write=False)
        except ClassroomScopeError as exc:
            raise PermissionError(str(exc)) from None
    if student_id is not None and actor.role is Role.FACULTY:
        if classroom_id is not None:
            if db.get(ClassroomEnrollment, (classroom_id, student_id)) is None:
                raise LookupError("Student not found in this classroom.")
        elif find_student(db, actor.id, student_id) is None:
            enrolled = db.scalar(
                select(ClassroomEnrollment.classroom_id)
                .join(Classroom, Classroom.id == ClassroomEnrollment.classroom_id)
                .where(Classroom.owner_id == actor.id, ClassroomEnrollment.student_id == student_id)
                .limit(1)
            )
            if enrolled is None:
                raise LookupError("Student not found in your classroom or roster scope.")


def _run_deterministic_steps(
    db: Session,
    run: AgentRun,
    spec: SpecialistSpec,
    goal: str,
    ctx: ToolContext,
    start_step_no: int,
    max_steps: int,
    max_tool_calls: int,
) -> tuple[str, dict[str, Any], int, int]:
    step_no = start_step_no
    turn_count = 0
    tool_calls = run.tool_calls_count
    observations: list[tuple[str, dict[str, Any]]] = []
    sequence = deterministic_sequence(spec, goal, ctx)

    step_no += 1
    _record_step(
        db, run.id, step_no, "PLAN",
        f"Deterministic {spec.name} workflow selected {len(sequence)} tool step(s) for goal.",
    )

    for thought, tool_name, raw_args in sequence:
        if turn_count >= max_steps or tool_calls >= max_tool_calls:
            break
        turn_count += 1
        step_no += 1
        t0 = time.perf_counter()
        try:
            result = REGISTRY.execute(tool_name, raw_args, ctx, spec.tools)
            elapsed = int((time.perf_counter() - t0) * 1000)
            tool_calls += 1
            observations.append((tool_name, result))
            _record_step(
                db, run.id, step_no, "TOOL_CALL", thought,
                tool_name=tool_name, tool_args=raw_args, tool_result=result, latency_ms=elapsed,
            )
            step_no += 1
            _record_step(
                db, run.id, step_no, "OBSERVE",
                f"Observed output from {tool_name}.",
                tool_name=tool_name,
            )
        except ToolExecutionError as exc:
            elapsed = int((time.perf_counter() - t0) * 1000)
            tool_calls += 1
            _record_step(
                db, run.id, step_no, "TOOL_CALL", thought,
                tool_name=tool_name, tool_args=raw_args, error=str(exc), latency_ms=elapsed,
            )

    answer, structured = summarize_observations(spec, goal, observations, ctx)
    step_no += 1
    _record_step(db, run.id, step_no, "ANSWER", "Synthesized grounded response from observed tool results.")
    return answer, structured, step_no, tool_calls


def run_agent(
    db: Session,
    *,
    actor: User,
    specialist: str,
    goal: str,
    classroom_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
    confirm_mutations: bool = False,
    replay_of_run_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    spec = SPECIALISTS.get((specialist or "").strip().lower())
    if spec is None:
        raise ValueError(f"Unknown specialist '{specialist}'.")
    if actor.role is Role.STUDENT and student_id is None:
        student_id = actor.id
    _validate_run_scope(db, actor, spec, classroom_id, student_id)

    settings = get_settings()
    status_info = agent_status(settings)
    started = time.perf_counter()

    run = AgentRun(
        specialist=spec.name,
        goal=(goal or spec.goal_hint).strip()[:2000],
        actor_id=actor.id,
        actor_role=actor.role.value,
        classroom_id=classroom_id,
        student_id=student_id,
        configured_mode=status_info["configured_mode"],
        effective_mode=status_info["mode"],
        model_name=llm.configured_model(settings) if status_info["mode"] == "llm" else "axiom-agent-deterministic-v1",
        status="RUNNING",
        replay_of_run_id=replay_of_run_id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    if status_info["mode"] == "off":
        run.status = "BLOCKED"
        run.fallback_reason = status_info["reason"]
        run.final_answer = "Agent runtime is disabled (AGENT_MODE=off)."
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        return run_detail(db, run)

    ctx = ToolContext(
        db=db,
        actor=actor,
        classroom_id=classroom_id,
        student_id=student_id,
        allow_mutations=bool(confirm_mutations),
    )
    catalog_codes = _catalog_codes(db, classroom_id, student_id)
    step_no = 0
    tool_calls = 0
    prompt_tokens = 0
    completion_tokens = 0
    total_tokens = 0
    final_answer = ""
    structured_output: dict[str, Any] = {}
    fallback_reason: str | None = None

    if status_info["mode"] == "llm":
        redactor = _build_redactor(db, actor, classroom_id, student_id)
        tool_schemas = REGISTRY.prompt_schema(spec.tools)
        system_msg = (
            f"{spec.system_prompt}\n"
            f"Respond ONLY with a valid JSON object matching either:\n"
            f'{{"action": "tool_call", "thought": "...", "tool": "<tool_name>", "args": {{...}}}}\n'
            f'OR\n'
            f'{{"action": "answer", "thought": "...", "answer": "...", "structured": {{...}}}}\n'
            f"The thought field is a brief user-safe action label, not hidden reasoning. Do not provide chain-of-thought or detailed deliberation.\n"
            f"Answer style: write well-formatted Markdown (short opening, headings, bold key terms, bullets or numbered steps, concise tables when comparing). Keep it clear and mentor-like. "
            f"If the user's message is unrelated to AXIOM, academics, courses, study skills, student mentoring, or classroom teaching, do not answer the unrelated topic; instead reply briefly and politely as Ask AXIOM explaining what academic/mentoring help you can provide. For greetings, introduce yourself as Ask AXIOM.\n"
            f"Context ids (use when calling tools): classroom_id={classroom_id}, student_id={student_id}, "
            f"confirm_mutations={confirm_mutations}.\n"
            f"Allowed tools: {json.dumps(tool_schemas)}"
        )
        messages: list[dict[str, str]] = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": redactor.redact_text(run.goal)},
        ]
        repair_used = False
        try:
            while step_no < settings.agent_max_steps:
                if time.perf_counter() - started > settings.agent_wall_time_seconds:
                    raise TimeoutError("Agent wall-time budget exceeded")
                if total_tokens >= settings.agent_max_tokens:
                    raise RuntimeError("Agent token budget exceeded")

                t0 = time.perf_counter()
                raw_reply, used_model, usage = llm.chat_json_with_messages(
                    messages, settings, max_tokens=min(settings.llm_max_tokens, settings.agent_max_tokens - total_tokens)
                )
                llm_ms = int((time.perf_counter() - t0) * 1000)
                run.model_name = used_model
                prompt_tokens += usage["prompt_tokens"]
                completion_tokens += usage["completion_tokens"]
                total_tokens += usage["total_tokens"] or (usage["prompt_tokens"] + usage["completion_tokens"])

                try:
                    parsed = parse_agent_action(raw_reply)
                except ValidationError as exc:
                    if not repair_used:
                        repair_used = True
                        step_no += 1
                        _record_step(db, run.id, step_no, "REPAIR", "LLM JSON schema error; attempting 1 repair.", error=str(exc), tokens_used=usage["total_tokens"], latency_ms=llm_ms)
                        messages.append({"role": "assistant", "content": json.dumps(raw_reply)})
                        messages.append({"role": "user", "content": f"Repair your JSON to match the exact schema: {exc}"})
                        continue
                    raise RuntimeError(f"Model failed JSON protocol after repair: {exc}") from exc

                if isinstance(parsed, ToolCallAction):
                    if tool_calls >= settings.agent_max_tool_calls:
                        raise RuntimeError("Agent tool-call limit reached without final answer")
                    step_no += 1
                    t_tool = time.perf_counter()
                    try:
                        args = dict(parsed.args)
                        if classroom_id and "classroom_id" not in args:
                            args["classroom_id"] = str(classroom_id)
                        if student_id and "student_id" not in args:
                            args["student_id"] = str(student_id)
                        result = REGISTRY.execute(parsed.tool, args, ctx, spec.tools)
                        tool_ms = int((time.perf_counter() - t_tool) * 1000)
                        tool_calls += 1
                        _record_step(
                            db, run.id, step_no, "TOOL_CALL", parsed.thought,
                            tool_name=parsed.tool, tool_args=args, tool_result=result,
                            tokens_used=usage["total_tokens"], latency_ms=llm_ms + tool_ms,
                        )
                        messages.append({"role": "assistant", "content": json.dumps(raw_reply)})
                        messages.append({"role": "user", "content": f"TOOL_RESULT ({parsed.tool}): {json.dumps(redactor.redact_value(result))}"})
                    except ToolExecutionError as exc:
                        tool_ms = int((time.perf_counter() - t_tool) * 1000)
                        tool_calls += 1
                        _record_step(
                            db, run.id, step_no, "TOOL_CALL", parsed.thought,
                            tool_name=parsed.tool, tool_args=parsed.args, error=str(exc),
                            tokens_used=usage["total_tokens"], latency_ms=llm_ms + tool_ms,
                        )
                        if not repair_used:
                            repair_used = True
                            step_no += 1
                            _record_step(db, run.id, step_no, "REPAIR", "Tool call failed guardrail; requesting repair.", error=str(exc))
                            messages.append({"role": "assistant", "content": json.dumps(raw_reply)})
                            messages.append({"role": "user", "content": f"Tool error: {exc}. Choose another valid read tool or fix arguments."})
                            continue
                        raise RuntimeError(f"Tool execution blocked after repair: {exc}") from exc
                elif isinstance(parsed, FinalAnswerAction):
                    restored_answer = redactor.restore_text(parsed.answer)
                    violations = verify_grounding(
                        answer=restored_answer,
                        structured=parsed.structured,
                        observed_subject_codes=ctx.observed_subject_codes,
                        allowed_catalog_codes=catalog_codes,
                        observed_topic_test=ctx.observed_topic_test,
                    )
                    if violations:
                        if not repair_used:
                            repair_used = True
                            step_no += 1
                            _record_step(db, run.id, step_no, "REPAIR", "Grounding check failed; requesting 1 repair.", error="; ".join(violations))
                            messages.append({"role": "assistant", "content": json.dumps(raw_reply)})
                            messages.append({"role": "user", "content": "Grounding guardrail rejected your answer: " + "; ".join(violations) + ". Revise strictly using observed evidence."})
                            continue
                        raise RuntimeError("; ".join(violations))
                    step_no += 1
                    _record_step(db, run.id, step_no, "ANSWER", parsed.thought, tokens_used=usage["total_tokens"], latency_ms=llm_ms)
                    final_answer = restored_answer
                    structured_output = dict(parsed.structured or {})
                    break

            if not final_answer:
                raise RuntimeError("Agent step budget exhausted before final answer")
        except Exception as exc:  # noqa: BLE001 - intentional deterministic fallback
            fallback_reason = str(exc)
            run.effective_mode = "deterministic"
            run.model_name = "axiom-agent-deterministic-v1"
            step_no += 1
            _record_step(db, run.id, step_no, "FALLBACK", "Model execution fell back to deterministic tool loop.", error=fallback_reason)
            final_answer, structured_output, step_no, tool_calls = _run_deterministic_steps(
                db, run, spec, run.goal, ctx, step_no,
                step_no + settings.agent_max_steps, tool_calls + settings.agent_max_tool_calls,
            )
    else:
        final_answer, structured_output, step_no, tool_calls = _run_deterministic_steps(
            db, run, spec, run.goal, ctx, step_no,
            settings.agent_max_steps, settings.agent_max_tool_calls,
        )

    total_ms = int((time.perf_counter() - started) * 1000)
    cost = (Decimal(prompt_tokens) / Decimal(1000) * Decimal(str(COST_PER_1K_PROMPT))) + (
        Decimal(completion_tokens) / Decimal(1000) * Decimal(str(COST_PER_1K_COMPLETION))
    )

    run.status = "COMPLETED"
    run.fallback_reason = fallback_reason
    run.final_answer = final_answer
    run.structured_output = jsonable(structured_output)
    run.citations = jsonable(ctx.observed_citations)
    run.steps_count = step_no
    run.tool_calls_count = tool_calls
    run.prompt_tokens = prompt_tokens
    run.completion_tokens = completion_tokens
    run.total_tokens = total_tokens
    run.estimated_cost_usd = cost.quantize(Decimal("0.000001"))
    run.latency_ms = total_ms
    run.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(run)
    return run_detail(db, run)


def run_summary(db: Session, run: AgentRun) -> dict[str, Any]:
    actor = db.get(User, run.actor_id)
    return {
        "id": str(run.id),
        "specialist": run.specialist,
        "goal": run.goal,
        "actor_id": str(run.actor_id),
        "actor_name": actor.full_name if actor else "",
        "actor_role": run.actor_role,
        "classroom_id": str(run.classroom_id) if run.classroom_id else None,
        "student_id": str(run.student_id) if run.student_id else None,
        "configured_mode": run.configured_mode,
        "effective_mode": run.effective_mode,
        "model_name": run.model_name,
        "fallback_reason": run.fallback_reason,
        "fell_back": bool(run.fallback_reason),
        "status": run.status,
        "final_answer": run.final_answer,
        "citations": run.citations or [],
        "steps_count": run.steps_count,
        "tool_calls_count": run.tool_calls_count,
        "prompt_tokens": run.prompt_tokens,
        "completion_tokens": run.completion_tokens,
        "total_tokens": run.total_tokens,
        "estimated_cost_usd": float(run.estimated_cost_usd or 0),
        "latency_ms": run.latency_ms,
        "replay_of_run_id": str(run.replay_of_run_id) if run.replay_of_run_id else None,
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
    }


def run_detail(db: Session, run: AgentRun) -> dict[str, Any]:
    data = run_summary(db, run)
    steps = db.scalars(
        select(AgentStep).where(AgentStep.run_id == run.id).order_by(AgentStep.step_no)
    ).all()
    feedback = db.scalars(
        select(AgentFeedback).where(AgentFeedback.run_id == run.id).order_by(AgentFeedback.created_at.desc())
    ).all()
    data["structured_output"] = run.structured_output or {}
    data["steps"] = [
        {
            "id": str(step.id),
            "step_no": step.step_no,
            "phase": step.phase,
            "activity": _activity_label(step.phase, step.tool_name),
            "tool_name": step.tool_name,
            "tool_args": step.tool_args,
            "tool_result": step.tool_result,
            "error": step.error,
            "tokens_used": step.tokens_used,
            "latency_ms": step.latency_ms,
            "created_at": step.created_at.isoformat() if step.created_at else None,
        }
        for step in steps
    ]
    data["feedback"] = [
        {
            "id": str(item.id),
            "rating": item.rating,
            "comment": item.comment,
            "created_at": item.created_at.isoformat() if item.created_at else None,
        }
        for item in feedback
    ]
    return data


def _can_access_run(db: Session, actor: User, run: AgentRun) -> bool:
    if actor.role.value == "ADMIN":
        return True
    if run.actor_id == actor.id:
        return True
    if actor.role is Role.FACULTY and run.classroom_id is not None:
        room = db.get(Classroom, run.classroom_id)
        return room is not None and room.owner_id == actor.id
    return False


def list_runs(
    db: Session,
    *,
    actor: User,
    classroom_id: uuid.UUID | None = None,
    specialist: str | None = None,
    limit: int = 40,
) -> list[dict[str, Any]]:
    query = select(AgentRun).order_by(AgentRun.created_at.desc())
    if actor.role is Role.STUDENT:
        query = query.where(AgentRun.actor_id == actor.id)
    elif actor.role is Role.FACULTY:
        owned_rooms = select(Classroom.id).where(Classroom.owner_id == actor.id)
        query = query.where((AgentRun.actor_id == actor.id) | (AgentRun.classroom_id.in_(owned_rooms)))
    if classroom_id is not None:
        query = query.where(AgentRun.classroom_id == classroom_id)
    if specialist:
        query = query.where(AgentRun.specialist == specialist.lower().strip())
    rows = db.scalars(query.limit(limit)).all()
    return [run_summary(db, row) for row in rows]


def get_run_detail(db: Session, *, actor: User, run_id: uuid.UUID) -> dict[str, Any]:
    run = db.get(AgentRun, run_id)
    if run is None or not _can_access_run(db, actor, run):
        raise LookupError("Agent run not found.")
    return run_detail(db, run)


def replay_run(
    db: Session,
    *,
    actor: User,
    run_id: uuid.UUID,
    confirm_mutations: bool = False,
) -> dict[str, Any]:
    original = db.get(AgentRun, run_id)
    if original is None or not _can_access_run(db, actor, original):
        raise LookupError("Agent run not found.")
    replayed = run_agent(
        db,
        actor=actor,
        specialist=original.specialist,
        goal=original.goal,
        classroom_id=original.classroom_id,
        student_id=original.student_id,
        confirm_mutations=confirm_mutations,
        replay_of_run_id=original.id,
    )
    replayed["replay_comparison"] = {
        "original_run_id": str(original.id),
        "identical_answer": replayed["final_answer"] == original.final_answer,
        "original_mode": original.effective_mode,
        "replayed_mode": replayed["effective_mode"],
    }
    return replayed


def add_feedback(
    db: Session,
    *,
    actor: User,
    run_id: uuid.UUID,
    rating: int,
    comment: str | None = None,
) -> dict[str, Any]:
    run = db.get(AgentRun, run_id)
    if run is None or not _can_access_run(db, actor, run):
        raise LookupError("Agent run not found.")
    row = AgentFeedback(
        run_id=run.id,
        user_id=actor.id,
        rating=rating,
        comment=(comment or "").strip() or None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": str(row.id),
        "run_id": str(run.id),
        "rating": row.rating,
        "comment": row.comment,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
