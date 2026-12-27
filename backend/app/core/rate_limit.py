"""Sliding-window in-memory rate limiting for authentication and AI agent endpoints."""
from __future__ import annotations

from collections import defaultdict, deque
import threading
import time

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class SlidingWindowLimiter:
    """Thread-safe fixed-horizon sliding window limiter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def check(self, *, bucket: str, key: str, limit: int, window_seconds: int = 60) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        full_key = (bucket, key)
        with self._lock:
            q = self._hits[full_key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(round(window_seconds - (now - q[0]))))
                return False, retry_after
            q.append(now)
            return True, 0

    def reset(self, bucket: str | None = None) -> None:
        with self._lock:
            if bucket is None:
                self._hits.clear()
            else:
                for k in [key for key in self._hits if key[0] == bucket]:
                    del self._hits[k]


LIMITER = SlidingWindowLimiter()


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limit_auth(request: Request) -> None:
    cfg = get_settings()
    if not cfg.rate_limit_enabled:
        return
    ok, retry_after = LIMITER.check(
        bucket="auth",
        key=_client_key(request),
        limit=cfg.rate_limit_auth_per_minute,
        window_seconds=60,
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please wait a moment.",
            headers={"Retry-After": str(retry_after)},
        )


def rate_limit_agent(request: Request) -> None:
    cfg = get_settings()
    if not cfg.rate_limit_enabled:
        return
    ok, retry_after = LIMITER.check(
        bucket="agent",
        key=_client_key(request),
        limit=cfg.rate_limit_agent_per_minute,
        window_seconds=60,
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="AI agent rate limit exceeded. Please wait before launching more runs.",
            headers={"Retry-After": str(retry_after)},
        )
