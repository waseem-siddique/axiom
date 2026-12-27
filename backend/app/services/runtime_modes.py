"""Thread-safe live runtime mode overrides layered cleanly over Settings."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import threading
from typing import Any

STORAGE_PATH = Path(__file__).resolve().parents[1] / "storage" / "runtime_modes.json"

ALLOWED_MODES: dict[str, set[str]] = {
    "llm_provider": {"auto", "nvidia", "api", "ollama", "lmstudio", "local"},
    "plan_engine": {"auto", "llm", "rules"},
    "agent_mode": {"auto", "llm", "deterministic", "off"},
    "embedding_provider": {"auto", "nvidia", "api", "ollama", "lmstudio"},
    "email_mode": {"outbox", "off", "smtp"},
}

_LOCK = threading.Lock()
_LOADED = False
_OVERRIDES: dict[str, Any] = {}


def _is_test_context(base: Any = None) -> bool:
    if base is not None and getattr(base, "is_testing", False):
        return True
    if os.environ.get("ENVIRONMENT", "").strip().lower() in {"test", "testing"}:
        return True
    return "unittest" in sys.modules or "pytest" in sys.modules


def _sanitize_patch(raw: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    if "demo_mode" in raw and raw["demo_mode"] is not None:
        val = raw["demo_mode"]
        if not isinstance(val, bool):
            raise ValueError("demo_mode must be a boolean.")
        cleaned["demo_mode"] = val
    for field, allowed in ALLOWED_MODES.items():
        if field in raw and raw[field] is not None:
            val = str(raw[field]).strip().lower()
            if val not in allowed:
                raise ValueError(f"Unsupported {field} '{val}'. Expected one of: {', '.join(sorted(allowed))}.")
            cleaned[field] = val
    return cleaned


def _ensure_loaded_locked(base: Any = None) -> None:
    global _LOADED
    if _LOADED:
        return
    _LOADED = True
    if _is_test_context(base):
        return
    if STORAGE_PATH.is_file():
        try:
            payload = json.loads(STORAGE_PATH.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                _OVERRIDES.update(_sanitize_patch(payload))
        except Exception:
            _OVERRIDES.clear()
    # Explicit launcher -DemoMode takes precedence at process startup.
    if os.environ.get("AXIOM_LAUNCHER_DEMO_MODE", "").strip().lower() == "true":
        _OVERRIDES["demo_mode"] = True


def _persist_locked(base: Any = None) -> None:
    if _is_test_context(base):
        return
    try:
        if _OVERRIDES:
            STORAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
            STORAGE_PATH.write_text(json.dumps(_OVERRIDES, indent=2), encoding="utf-8")
        elif STORAGE_PATH.is_file():
            STORAGE_PATH.unlink()
    except OSError:
        pass


def current_overrides(base: Any = None) -> dict[str, Any]:
    with _LOCK:
        _ensure_loaded_locked(base)
        return dict(_OVERRIDES)


def update_overrides(patch: dict[str, Any], *, base: Any = None) -> dict[str, Any]:
    cleaned = _sanitize_patch(patch)
    with _LOCK:
        _ensure_loaded_locked(base)
        _OVERRIDES.update(cleaned)
        _persist_locked(base)
        return dict(_OVERRIDES)


def reset_overrides(*, base: Any = None) -> dict[str, Any]:
    with _LOCK:
        _LOADED = True
        _OVERRIDES.clear()
        _persist_locked(base)
        return {}


def reset_for_tests() -> None:
    """Clear in-memory overrides between unit tests."""
    global _LOADED
    with _LOCK:
        _OVERRIDES.clear()
        _LOADED = False
