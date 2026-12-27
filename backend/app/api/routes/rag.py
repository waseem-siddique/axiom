"""RAG knowledge search, indexing, and SSE-streaming Ask AXIOM / Mentor Copilot chat."""
from __future__ import annotations

import json
import logging
from queue import Empty, Queue
from threading import Thread
import uuid
from typing import Iterator, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import runtime
from app.agents.guardrails import off_topic_reply
from app.api.deps import get_current_user, require_faculty, require_roles, require_student
from app.core.config import get_settings
from app.core.rate_limit import rate_limit_agent
from app.db.session import SessionLocal, get_db
from app.models import AgentMessage, AuditLog, Role, User
from app.services import ai_progress, email_adapter, llm, planner, rag, runtime_modes
from app.services.classrooms import ClassroomScopeError, classroom_scope

router = APIRouter(tags=["rag", "chat"])
logger = logging.getLogger("axiom.chat")


class RagIngestIn(BaseModel):
    classroom_id: uuid.UUID | None = None
    subject_id: uuid.UUID | None = None


class ChatStreamIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    classroom_id: uuid.UUID | None = None
    subject_id: uuid.UUID | None = None
    student_id: uuid.UUID | None = None
    specialist: str | None = Field(default=None, max_length=32)
    confirm_mutations: bool = False


class RuntimeModesIn(BaseModel):
    demo_mode: bool | None = None
    llm_provider: Literal["auto", "nvidia", "api", "ollama", "lmstudio", "local"] | None = None
    plan_engine: Literal["auto", "llm", "rules"] | None = None
    agent_mode: Literal["auto", "llm", "deterministic", "off"] | None = None
    embedding_provider: Literal["auto", "nvidia", "api", "ollama", "lmstudio"] | None = None
    email_mode: Literal["outbox", "off", "smtp"] | None = None


def _mode_snapshot(user: User) -> dict:
    settings = get_settings()
    return {
        "demo_mode": bool(settings.demo_mode),
        "llm_provider": settings.llm_provider,
        "plan_engine": settings.plan_engine,
        "agent_mode": settings.agent_mode,
        "embedding_provider": settings.embedding_provider,
        "email_mode": settings.email_mode,
        "overrides": runtime_modes.current_overrides(settings),
        "can_edit": user.role in {Role.FACULTY, Role.ADMIN},
        "effective": {
            "plan_engine": planner.engine_info(settings),
            "agent": runtime.agent_status(settings),
            "email": email_adapter.email_status(settings),
            "embeddings": rag.embedding_status(settings),
            "model": llm.configured_model(settings),
        },
    }


@router.get("/ai/modes")
def get_ai_modes(
    user: User = Depends(get_current_user),
) -> dict:
    """Return active runtime modes and effective subsystems without leaking secrets."""
    return _mode_snapshot(user)


@router.put("/ai/modes")
def update_ai_modes(
    body: RuntimeModesIn,
    user: User = Depends(require_roles(Role.FACULTY, Role.ADMIN)),
    db: Session = Depends(get_db),
) -> dict:
    """Apply live runtime mode overrides across AI, planning, agent, and email services."""
    patch = body.model_dump(exclude_none=True)
    try:
        overrides = runtime_modes.update_overrides(patch, base=get_settings())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    db.add(
        AuditLog(
            actor_id=user.id,
            action="RUNTIME_MODES_UPDATED",
            entity_type="RuntimeModes",
            entity_id=None,
            meta={"patch": patch, "overrides": overrides},
        )
    )
    db.commit()
    return _mode_snapshot(user)


@router.post("/ai/modes/reset")
def reset_ai_modes(
    user: User = Depends(require_roles(Role.FACULTY, Role.ADMIN)),
    db: Session = Depends(get_db),
) -> dict:
    """Reset runtime mode overrides back to configured environment defaults."""
    runtime_modes.reset_overrides(base=get_settings())
    db.add(
        AuditLog(
            actor_id=user.id,
            action="RUNTIME_MODES_RESET",
            entity_type="RuntimeModes",
            entity_id=None,
            meta={},
        )
    )
    db.commit()
    return _mode_snapshot(user)


@router.get("/ai/providers")
def ai_provider_status(
    user: User = Depends(get_current_user),
) -> dict:
    """Live-check provider endpoints and list discovered local models."""
    settings = get_settings()
    return {
        **llm.provider_status(settings),
        "embeddings": rag.embedding_status(settings),
        "modes": _mode_snapshot(user),
    }


@router.get("/ai/operations/{op_id}")
def get_ai_operation_status(
    op_id: str,
    user: User = Depends(get_current_user),
) -> dict:
    try:
        snap = ai_progress.get_operation(op_id, owner_id=str(user.id))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from None
    if snap is None:
        return {"op_id": op_id, "status": "pending", "steps": [], "summary": "", "error": ""}
    return snap


@router.get("/ai/operations/{op_id}/stream")
def stream_ai_operation_status(
    op_id: str,
    user: User = Depends(get_current_user),
) -> StreamingResponse:
    try:
        queue, initial = ai_progress.subscribe(op_id, owner_id=str(user.id))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None

    def event_stream() -> Iterator[str]:
        try:
            yield _sse_line("operation", initial)
            if initial.get("status") in {"completed", "error"}:
                return
            while True:
                try:
                    item = queue.get(timeout=8)
                except Empty:
                    yield ": keep-alive\n\n"
                    continue
                if item is None:
                    return
                yield _sse_line("operation", item)
                if item.get("status") in {"completed", "error"}:
                    return
        finally:
            ai_progress.unsubscribe(op_id, queue)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _sse_line(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


def _chunk_answer_words(text: str, size: int = 5) -> Iterator[str]:
    words = (text or "").split(" ")
    if not words:
        return
    for idx in range(0, len(words), size):
        piece = " ".join(words[idx : idx + size])
        if idx + size < len(words):
            piece += " "
        yield piece


def _enforce_classroom_if_given(db: Session, user: User, classroom_id: uuid.UUID | None) -> None:
    if classroom_id is None:
        return
    try:
        classroom_scope(db, user.id, classroom_id)
    except ClassroomScopeError as exc:
        code = status.HTTP_404_NOT_FOUND if "not found" in str(exc).lower() else status.HTTP_403_FORBIDDEN
        raise HTTPException(status_code=code, detail=str(exc)) from None


@router.get("/rag/stats")
def rag_stats(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return rag.stats(db)


@router.post("/rag/ingest", status_code=status.HTTP_202_ACCEPTED)
def trigger_ingest(
    body: RagIngestIn | None = None,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    classroom_id = body.classroom_id if body else None
    subject_id = body.subject_id if body else None
    _enforce_classroom_if_given(db, user, classroom_id)
    return rag.start_ingest_job(classroom_id=classroom_id, subject_id=subject_id)


@router.get("/rag/ingest/status")
def ingest_status(
    job_id: str | None = Query(default=None, max_length=64),
    classroom_id: uuid.UUID | None = None,
    subject_id: uuid.UUID | None = None,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    _enforce_classroom_if_given(db, user, classroom_id)
    if job_id:
        job = rag.get_ingest_job(job_id)
        if job is not None and job.get("classroom_id"):
            _enforce_classroom_if_given(db, user, uuid.UUID(job["classroom_id"]))
    else:
        job = rag.latest_ingest_job(classroom_id=classroom_id, subject_id=subject_id)
    if job is None:
        return {"status": "idle", "phase": "idle", "progress": 0,
                "message": "No knowledge indexing job has run yet."}
    return job


@router.get("/rag/search")
def search_rag(
    q: str = Query(min_length=1, max_length=500),
    subject_id: uuid.UUID | None = None,
    classroom_id: uuid.UUID | None = None,
    term: str | None = Query(default=None, max_length=60),
    top_k: int = Query(default=5, ge=1, le=20),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _enforce_classroom_if_given(db, user, classroom_id)
    return rag.search_syllabus(
        db,
        query=q,
        actor=user,
        subject_id=subject_id,
        classroom_id=classroom_id,
        term=term,
        top_k=top_k,
    )


@router.get("/chat/history")
def chat_history(
    channel: str = Query(default="ASK_AXIOM", max_length=32),
    classroom_id: uuid.UUID | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _enforce_classroom_if_given(db, user, classroom_id)
    stmt = select(AgentMessage).where(
        AgentMessage.user_id == user.id,
        AgentMessage.channel == channel,
    )
    if classroom_id is not None:
        stmt = stmt.where(AgentMessage.classroom_id == classroom_id)
    rows = list(db.scalars(stmt.order_by(AgentMessage.created_at.desc()).limit(limit)).all())
    rows.reverse()
    return {
        "messages": [
            {
                "id": str(row.id),
                "run_id": str(row.run_id) if row.run_id else None,
                "channel": row.channel,
                "role": row.role,
                "content": row.content,
                "citations": row.citations or [],
                "mode": row.mode,
                "mode_reason": row.mode_reason,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ]
    }


def _stream_copilot_reply(
    *,
    actor_id: uuid.UUID,
    channel: str,
    specialist: str,
    body: ChatStreamIn,
) -> StreamingResponse:
    settings = get_settings()
    events: Queue[tuple[str, dict]] = Queue()

    def run_request() -> None:
        db = SessionLocal()
        try:
            actor = db.get(User, actor_id)
            if actor is None:
                events.put(("error", {"message": "Your session is no longer available. Sign in again."}))
                return
            _enforce_classroom_if_given(db, actor, body.classroom_id)
            db.add(AgentMessage(
                user_id=actor.id,
                classroom_id=body.classroom_id,
                channel=channel,
                role="user",
                content=body.message.strip(),
                citations=[],
                mode=runtime.agent_status(settings)["mode"],
            ))
            db.commit()
            scope_reply = off_topic_reply(body.message.strip(), role=actor.role.value)
            if scope_reply:
                activity = "Checking that the question is in Ask AXIOM scope"
                events.put(("activity", {"activity": activity}))
                assistant_msg = AgentMessage(
                    run_id=None,
                    user_id=actor.id,
                    classroom_id=body.classroom_id,
                    channel=channel,
                    role="assistant",
                    content=scope_reply,
                    citations=[],
                    mode="deterministic",
                    mode_reason="Ask AXIOM scope guardrail: greeting or off-topic redirect.",
                )
                db.add(assistant_msg)
                db.commit()
                db.refresh(assistant_msg)
                events.put(("result", {
                    "meta": {
                        "message_id": str(assistant_msg.id),
                        "run_id": None,
                        "specialist": specialist,
                        "mode": "deterministic",
                        "mode_reason": assistant_msg.mode_reason,
                        "citations": [],
                        "trace_steps": 0,
                        "activities": [activity],
                    },
                    "answer": scope_reply,
                }))
                return
            def push_activity(payload_or_label) -> None:
                if isinstance(payload_or_label, dict):
                    events.put(("activity", payload_or_label))
                elif payload_or_label:
                    events.put(("activity", {"activity": str(payload_or_label)}))

            chat_token = ai_progress.set_chat_progress_callback(push_activity)
            db.info["axiom_progress_callback"] = push_activity
            try:
                run = runtime.run_agent(
                    db,
                    actor=actor,
                    specialist=specialist,
                    goal=body.message.strip(),
                    classroom_id=body.classroom_id,
                    student_id=body.student_id,
                    confirm_mutations=body.confirm_mutations,
                )
            finally:
                ai_progress.reset_chat_progress_callback(chat_token)
                db.info.pop("axiom_progress_callback", None)

            citations = list(run.get("citations") or [])
            if not citations:
                events.put(("activity", {"activity": "Finding matching course citations"}))
                rag_fallback = rag.search_syllabus(
                    db,
                    query=body.message.strip(),
                    actor=actor,
                    subject_id=body.subject_id,
                    classroom_id=body.classroom_id,
                    top_k=3,
                    settings=settings,
                )
                citations = list(rag_fallback.get("citations") or [])
            elif body.subject_id is not None:
                events.put(("activity", {"activity": "Checking course citations for this subject"}))
                rag_subject = rag.search_syllabus(
                    db,
                    query=body.message.strip(),
                    actor=actor,
                    subject_id=body.subject_id,
                    classroom_id=body.classroom_id,
                    top_k=4,
                    settings=settings,
                )
                if rag_subject.get("citations"):
                    citations = list(rag_subject["citations"])

            mode = run.get("effective_mode") or "deterministic"
            mode_reason = run.get("fallback_reason") or runtime.agent_status(settings)["reason"]
            answer = (run.get("final_answer") or "").strip()
            assistant_msg = AgentMessage(
                run_id=uuid.UUID(run["id"]),
                user_id=actor.id,
                classroom_id=body.classroom_id,
                channel=channel,
                role="assistant",
                content=answer,
                citations=citations,
                mode=mode,
                mode_reason=mode_reason,
            )
            db.add(assistant_msg)
            db.commit()
            db.refresh(assistant_msg)
            activities = [step["activity"] for step in run.get("steps", []) if step.get("activity")]
            events.put(("result", {
                "meta": {
                    "message_id": str(assistant_msg.id),
                    "run_id": run["id"],
                    "specialist": run["specialist"],
                    "mode": mode,
                    "mode_reason": mode_reason,
                    "citations": citations,
                    "trace_steps": len(run.get("steps") or []),
                    "activities": activities,
                },
                "answer": answer,
            }))
        except HTTPException as exc:
            db.rollback()
            events.put(("error", {"message": str(exc.detail)}))
        except (PermissionError, LookupError, ValueError) as exc:
            db.rollback()
            events.put(("error", {"message": str(exc)}))
        except Exception:  # noqa: BLE001 - keep the stream useful without leaking internals
            db.rollback()
            logger.exception("Ask AXIOM request failed")
            events.put(("error", {"message": "AXIOM could not complete that request. Please try again."}))
        finally:
            db.info.pop("axiom_progress_callback", None)
            db.close()

    def event_stream() -> Iterator[str]:
        yield _sse_line("activity", {"activity": "Checking your question and choosing the relevant AXIOM evidence"})
        worker = Thread(target=run_request, name="axiom-chat-run", daemon=True)
        worker.start()
        while True:
            try:
                kind, payload = events.get(timeout=8)
            except Empty:
                yield ": keep-alive\n\n"
                continue
            if kind == "activity":
                yield _sse_line("activity", payload)
            elif kind == "error":
                yield _sse_line("error", payload)
                return
            else:
                meta = payload["meta"]
                answer = payload["answer"]
                yield _sse_line("meta", meta)
                for piece in _chunk_answer_words(answer):
                    yield _sse_line("delta", {"text": piece})
                yield _sse_line("done", {**meta, "answer": answer})
                return

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/chat/student/stream", dependencies=[Depends(rate_limit_agent)])
def student_chat_stream(
    body: ChatStreamIn,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    _enforce_classroom_if_given(db, user, body.classroom_id)
    return _stream_copilot_reply(
        actor_id=user.id,
        channel="ASK_AXIOM",
        specialist="coach",
        body=ChatStreamIn(
            message=body.message,
            classroom_id=body.classroom_id,
            subject_id=body.subject_id,
            student_id=user.id,
            confirm_mutations=False,
        ),
    )


@router.post("/chat/faculty/stream", dependencies=[Depends(rate_limit_agent)])
def faculty_chat_stream(
    body: ChatStreamIn,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    _enforce_classroom_if_given(db, user, body.classroom_id)
    chosen = (body.specialist or "mentor").strip().lower()
    if chosen not in {"mentor", "supervisor", "analyst", "planner", "scheduler", "reporter", "quality"}:
        chosen = "mentor"
    if chosen == "mentor" and body.confirm_mutations and body.student_id is not None:
        # Allow free-text requests with confirmed mutations to chain cleanly when asked to plan/schedule.
        lowered = body.message.lower()
        if any(tok in lowered for tok in ("plan", "week", "schedule")):
            chosen = "supervisor"
    return _stream_copilot_reply(
        actor_id=user.id,
        channel="MENTOR_COPILOT",
        specialist=chosen,
        body=body,
    )
