"""Structured JSON logging and zero-buffering ASGI request-ID middleware."""
from __future__ import annotations

from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
import time
import uuid

REQUEST_ID_CTX: ContextVar[str] = ContextVar("axiom_request_id", default="-")


class JsonLogFormatter(logging.Formatter):
    """Render structured single-line JSON log records including request_id."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": REQUEST_ID_CTX.get(),
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger("axiom")
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    if not any(isinstance(h.formatter, JsonLogFormatter) for h in root.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(JsonLogFormatter())
        root.handlers = [handler]
    root.propagate = False


class RequestIDMiddleware:
    """Pure ASGI middleware propagating X-Request-ID without buffering SSE streams."""

    def __init__(self, app) -> None:
        self.app = app
        self._logger = logging.getLogger("axiom.http")

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        req_id = ""
        op_id = ""
        for raw_name, raw_val in scope.get("headers") or []:
            lower = raw_name.lower()
            if lower == b"x-request-id":
                req_id = raw_val.decode("latin-1", errors="ignore").strip()[:64]
            elif lower == b"x-axiom-operation-id":
                op_id = raw_val.decode("latin-1", errors="ignore").strip()[:80]
        if not req_id:
            req_id = uuid.uuid4().hex

        from app.services import ai_progress

        token = REQUEST_ID_CTX.set(req_id)
        op_token = ai_progress.set_current_op_id(op_id or None)
        if op_id:
            ai_progress.ensure_operation(op_id)
        started = time.perf_counter()
        status_code = 500

        async def send_wrapper(message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message.get("status", 200))
                headers = list(message.get("headers") or [])
                if not any(name.lower() == b"x-request-id" for name, _ in headers):
                    headers.append((b"x-request-id", req_id.encode("ascii")))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            if op_id:
                snap = ai_progress.get_operation(op_id)
                if snap and snap.get("status") == "running":
                    if status_code >= 400:
                        ai_progress.fail_operation(f"Request returned status {status_code}")
                    else:
                        ai_progress.finish_operation()
            ai_progress.reset_current_op_id(op_token)
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            method = scope.get("method", "GET")
            path = scope.get("path", "")
            self._logger.info("%s %s -> %d (%dms)", method, path, status_code, elapsed_ms)
            REQUEST_ID_CTX.reset(token)
