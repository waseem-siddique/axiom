"""Thread-safe real-time AI operation progress tracking for SSE and polling."""
from __future__ import annotations

from contextvars import ContextVar
from queue import Queue
import threading
import time
import uuid
from typing import Any, Callable

_OP_ID_CTX: ContextVar[str | None] = ContextVar("axiom_ai_op_id", default=None)
_CHAT_CB_CTX: ContextVar[Callable[[dict[str, Any]], None] | None] = ContextVar(
    "axiom_chat_progress_cb", default=None
)

_LOCK = threading.Lock()
_OPS: dict[str, dict[str, Any]] = {}
_SUBSCRIBERS: dict[str, list[Queue[dict[str, Any] | None]]] = {}
_MAX_OPS = 200
_TTL_SECONDS = 1800


def current_op_id() -> str | None:
    return _OP_ID_CTX.get()


def set_current_op_id(op_id: str | None):
    return _OP_ID_CTX.set(op_id)


def reset_current_op_id(token) -> None:
    _OP_ID_CTX.reset(token)


def set_chat_progress_callback(cb: Callable[[dict[str, Any]], None] | None):
    return _CHAT_CB_CTX.set(cb)


def reset_chat_progress_callback(token) -> None:
    _CHAT_CB_CTX.reset(token)


def _prune_locked(now: float) -> None:
    if len(_OPS) <= _MAX_OPS:
        return
    expired = [
        key
        for key, op in _OPS.items()
        if op.get("status") in {"completed", "error"}
        and (now - (op.get("updated_at") or now)) > _TTL_SECONDS
    ]
    for key in expired:
        _OPS.pop(key, None)
        _SUBSCRIBERS.pop(key, None)
    if len(_OPS) > _MAX_OPS:
        oldest = sorted(
            _OPS.items(),
            key=lambda item: item[1].get("updated_at") or 0,
        )
        for key, _ in oldest[: len(_OPS) - _MAX_OPS]:
            _OPS.pop(key, None)
            _SUBSCRIBERS.pop(key, None)


def _snapshot(op: dict[str, Any]) -> dict[str, Any]:
    return {
        "op_id": op["op_id"],
        "status": op["status"],
        "provider_kind": op.get("provider_kind"),
        "model": op.get("model"),
        "summary": op.get("summary") or "",
        "error": op.get("error") or "",
        "steps": [dict(step) for step in op.get("steps") or []],
        "updated_at": op.get("updated_at"),
    }


def _notify_locked(op: dict[str, Any], *, close: bool = False) -> None:
    snap = _snapshot(op)
    queues = list(_SUBSCRIBERS.get(op["op_id"]) or [])
    for q in queues:
        q.put(snap)
        if close:
            q.put(None)


def ensure_operation(op_id: str, *, owner_id: str | None = None) -> dict[str, Any]:
    clean = (op_id or "").strip()[:80]
    if not clean:
        clean = uuid.uuid4().hex
    now = time.time()
    with _LOCK:
        _prune_locked(now)
        op = _OPS.get(clean)
        if op is None:
            op = {
                "op_id": clean,
                "owner_id": owner_id,
                "status": "running",
                "provider_kind": None,
                "model": None,
                "summary": "",
                "error": "",
                "steps": [],
                "created_at": now,
                "updated_at": now,
            }
            _OPS[clean] = op
        elif owner_id and not op.get("owner_id"):
            op["owner_id"] = owner_id
        return _snapshot(op)


def bind_actor(owner_id: str) -> None:
    op_id = _OP_ID_CTX.get()
    if not op_id:
        return
    ensure_operation(op_id, owner_id=str(owner_id))


def get_operation(op_id: str, *, owner_id: str | None = None) -> dict[str, Any] | None:
    clean = (op_id or "").strip()[:80]
    if not clean:
        return None
    with _LOCK:
        op = _OPS.get(clean)
        if op is None:
            return None
        if owner_id and op.get("owner_id") and str(op["owner_id"]) != str(owner_id):
            raise PermissionError("This AI operation belongs to another account.")
        return _snapshot(op)


def subscribe(op_id: str, *, owner_id: str) -> tuple[Queue[dict[str, Any] | None], dict[str, Any]]:
    clean = (op_id or "").strip()[:80]
    if not clean:
        raise ValueError("Missing operation ID.")
    q: Queue[dict[str, Any] | None] = Queue()
    with _LOCK:
        op = _OPS.get(clean)
        if op is None:
            now = time.time()
            op = {
                "op_id": clean,
                "owner_id": str(owner_id),
                "status": "running",
                "provider_kind": None,
                "model": None,
                "summary": "",
                "error": "",
                "steps": [],
                "created_at": now,
                "updated_at": now,
            }
            _OPS[clean] = op
        elif op.get("owner_id") and str(op["owner_id"]) != str(owner_id):
            raise PermissionError("This AI operation belongs to another account.")
        elif not op.get("owner_id"):
            op["owner_id"] = str(owner_id)
        _SUBSCRIBERS.setdefault(clean, []).append(q)
        snap = _snapshot(op)
        if op.get("status") in {"completed", "error"}:
            q.put(snap)
            q.put(None)
    return q, snap


def unsubscribe(op_id: str, q: Queue[dict[str, Any] | None]) -> None:
    clean = (op_id or "").strip()[:80]
    with _LOCK:
        subs = _SUBSCRIBERS.get(clean)
        if subs and q in subs:
            subs.remove(q)
        if subs is not None and not subs:
            _SUBSCRIBERS.pop(clean, None)


def emit_step(
    key: str,
    label: str,
    *,
    status: str = "running",
    detail: str = "",
    meta: dict[str, Any] | None = None,
    provider_kind: str | None = None,
    model: str | None = None,
    complete_previous: bool = True,
) -> None:
    chat_cb = _CHAT_CB_CTX.get()
    if callable(chat_cb):
        try:
            chat_cb(
                {
                    "activity": f"{label} — {detail}" if detail and status == "running" else label,
                    "step_key": key,
                    "label": label,
                    "detail": detail,
                    "status": status,
                    "provider_kind": provider_kind,
                    "model": model,
                    "meta": meta,
                }
            )
        except Exception:
            pass

    op_id = _OP_ID_CTX.get()
    if not op_id:
        return
    now = time.time()
    with _LOCK:
        op = _OPS.get(op_id)
        if op is None:
            op = {
                "op_id": op_id,
                "owner_id": None,
                "status": "running",
                "provider_kind": None,
                "model": None,
                "summary": "",
                "error": "",
                "steps": [],
                "created_at": now,
                "updated_at": now,
            }
            _OPS[op_id] = op
        if provider_kind:
            op["provider_kind"] = provider_kind
        if model:
            op["model"] = model
        steps = op["steps"]
        existing_idx = next((idx for idx, item in enumerate(steps) if item["key"] == key), None)
        if existing_idx is not None:
            if complete_previous:
                for idx, item in enumerate(steps):
                    if idx < existing_idx and item["status"] == "running":
                        item["status"] = "done"
            existing = steps[existing_idx]
            existing["label"] = label or existing["label"]
            existing["status"] = status
            if detail:
                existing["detail"] = detail
            if meta is not None:
                existing["meta"] = meta
            if status == "running":
                # Reset downstream steps when looping back for a new PDF section/pass
                # while keeping provider switch logs marked done.
                for item in steps[existing_idx + 1 :]:
                    if not str(item.get("key") or "").startswith("llm_switch_"):
                        item["status"] = "pending"
                        item["detail"] = ""
        else:
            if complete_previous:
                for item in steps:
                    if item["status"] == "running":
                        item["status"] = "done"
            steps.append(
                {
                    "key": key,
                    "label": label,
                    "detail": detail,
                    "status": status,
                    "meta": meta,
                }
            )
        op["updated_at"] = now
        _notify_locked(op, close=False)


def finish_operation(summary: str = "") -> None:
    op_id = _OP_ID_CTX.get()
    if not op_id:
        return
    now = time.time()
    with _LOCK:
        op = _OPS.get(op_id)
        if op is None:
            return
        for item in op["steps"]:
            if item["status"] in {"running", "pending"}:
                item["status"] = "done"
        op["status"] = "completed"
        if summary:
            op["summary"] = summary
        op["updated_at"] = now
        _notify_locked(op, close=True)


def fail_operation(error: str) -> None:
    op_id = _OP_ID_CTX.get()
    if not op_id:
        return
    now = time.time()
    with _LOCK:
        op = _OPS.get(op_id)
        if op is None:
            return
        marked = False
        for item in op["steps"]:
            if item["status"] == "running":
                item["status"] = "error"
                if error and not item.get("detail"):
                    item["detail"] = error
                marked = True
        if not marked:
            op["steps"].append(
                {
                    "key": "error",
                    "label": "Operation could not complete",
                    "detail": error,
                    "status": "error",
                    "meta": None,
                }
            )
        op["status"] = "error"
        op["error"] = error
        op["updated_at"] = now
        _notify_locked(op, close=True)
