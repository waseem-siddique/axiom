"""Live-discovered NVIDIA, OpenAI-compatible, Ollama, and LM Studio routes."""
from __future__ import annotations

from dataclasses import dataclass
import json
import logging
import time
import urllib.error
import urllib.request

from app.core.config import Settings
from app.services import ai_progress

logger = logging.getLogger("axiom.models")


class LLMError(RuntimeError):
    """No configured model completed a valid response."""


@dataclass(frozen=True)
class Candidate:
    provider: str
    base_url: str
    model: str
    api_key: str
    loaded: bool | None = None


_LOCAL_LOADED_CACHE: dict[tuple[str, str], bool] = {}


def _get_json(url: str, api_key: str, timeout: int) -> dict:
    headers = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _ids(body: dict) -> list[str]:
    values = body.get("data") or body.get("models") or []
    return [str(row.get("id") or row.get("key")) for row in values
            if isinstance(row, dict) and (row.get("id") or row.get("key"))]


def _local_models(provider: str, base_url: str, api_key: str, timeout: int,
                  *, kind: str = "llm") -> list[str]:
    """Discover server-side local models, preferring models already in memory."""
    if not base_url.strip():
        return []
    root = base_url.rstrip("/")
    origin = root[:-3] if root.endswith("/v1") else root
    try:
        if provider == "lmstudio":
            # Native endpoint distinguishes LLM and embedding models and reports
            # which models are actually loaded. Fall back to OpenAI's model list
            # for older LM Studio versions.
            try:
                body = _get_json(f"{origin}/api/v1/models", api_key, timeout)
                rows = body.get("models") or []
                wanted = "embedding" if kind == "embedding" else "llm"
                typed = [row for row in rows if row.get("type") == wanted]
                loaded = [row for row in typed if row.get("loaded_instances")]
                for row in typed:
                    key = str(row.get("key") or row.get("id") or "")
                    if key:
                        _LOCAL_LOADED_CACHE[(provider, key)] = bool(row.get("loaded_instances"))
                rows = loaded or typed
                return [str(row.get("key") or row.get("id")) for row in rows
                        if row.get("key") or row.get("id")]
            except urllib.error.HTTPError:
                pass
            except urllib.error.URLError as exc:
                if isinstance(exc.reason, (ConnectionRefusedError, TimeoutError)):
                    raise
            except (TimeoutError, OSError):
                raise
            except (ValueError, KeyError):
                pass
            return _ids(_get_json(f"{root}/models", api_key, timeout))

        # Ollama's running-model endpoint gives a strong preference to what is
        # already loaded. /api/tags supplies installed models for first launch.
        if kind == "embedding":
            tags = _get_json(f"{origin}/api/tags", api_key, timeout).get("models", [])
            names = [str(row.get("name")) for row in tags if row.get("name")]
            return sorted((name for name in names if "embed" in name.lower()), key=str.lower)
        try:
            running = _get_json(f"{origin}/api/ps", api_key, timeout).get("models", [])
            names = [str(row.get("name") or row.get("model")) for row in running
                     if row.get("name") or row.get("model")]
            if names:
                for name in names:
                    _LOCAL_LOADED_CACHE[(provider, name)] = True
                return names
        except urllib.error.HTTPError:
            pass
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (ConnectionRefusedError, TimeoutError)):
                raise
        except (TimeoutError, OSError):
            raise
        except (ValueError, KeyError):
            pass
        tags = _get_json(f"{origin}/api/tags", api_key, timeout).get("models", [])
        names = [str(row.get("name")) for row in tags if row.get("name")]
        for name in names:
            _LOCAL_LOADED_CACHE[(provider, name)] = False
        return names
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
        logger.info("%s model discovery unavailable: %s", provider, exc)
        return []


def local_models(settings: Settings, provider: str, *, kind: str = "llm") -> list[str]:
    """Discover local model IDs for generation or embeddings."""
    if provider == "ollama":
        return _local_models("ollama", settings.ollama_base_url, settings.ollama_api_key,
                             min(settings.llm_timeout_seconds, 5), kind=kind)
    if provider == "lmstudio":
        return _local_models("lmstudio", settings.lm_studio_base_url, settings.lm_studio_api_key,
                             min(settings.llm_timeout_seconds, 5), kind=kind)
    return []


def _cloud_catalog(base_url: str, api_key: str, timeout: int) -> list[str] | None:
    """Fetch a provider's model catalog once; None means the preflight failed."""
    if not base_url.strip() or not api_key.strip():
        return None
    try:
        body = _get_json(f"{base_url.rstrip('/')}/models", api_key, timeout)
        return _ids(body)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
        logger.info("Cloud model preflight failed: %s", exc)
        return None


def _cloud_model_id(base_url: str, model: str, api_key: str, timeout: int) -> str | None:
    if not base_url.strip() or not api_key.strip() or not model.strip():
        return None
    catalog = _cloud_catalog(base_url, api_key, timeout)
    if catalog is None:
        return None
    # Some compatible services intentionally hide their model catalog. A
    # healthy list endpoint still counts as a successful preflight.
    if not catalog:
        return model
    return next((item for item in catalog if item.casefold() == model.casefold()), None)


def _cloud_available(base_url: str, model: str, api_key: str, timeout: int) -> bool:
    return _cloud_model_id(base_url, model, api_key, timeout) is not None


def _provider_candidates(settings: Settings, *, preflight: bool = True) -> list[Candidate]:
    providers: dict[str, tuple[str, str, str]] = {
        "nvidia": (settings.nvidia_base_url, settings.nvidia_model, settings.nvidia_api_key),
        "api": (settings.llm_base_url, settings.llm_model, settings.llm_api_key),
    }
    preferred = settings.llm_provider.strip().lower()
    cloud_order = ["nvidia", "api"]
    local_order = ["ollama", "lmstudio"]
    if preferred in {"nvidia", "api"}:
        cloud_order = [preferred] + [name for name in cloud_order if name != preferred]
    elif preferred in {"ollama", "lmstudio"}:
        local_order = [preferred] + [name for name in local_order if name != preferred]
    order = cloud_order + local_order if preferred in {"auto", "nvidia", "api"} else local_order + cloud_order

    candidates: list[Candidate] = []
    for name in order:
        if name in providers:
            base, model, key = providers[name]
            if name == "nvidia":
                wanted_models = [model, *settings.nvidia_fallback_models.split(",")]
            else:
                wanted_models = [model]
            seen: set[str] = set()
            catalog = _cloud_catalog(base, key, min(settings.llm_timeout_seconds, 5)) if preflight else []
            if preflight and catalog is None:
                continue
            for wanted in wanted_models:
                wanted = wanted.strip()
                if not wanted or wanted.casefold() in seen:
                    continue
                seen.add(wanted.casefold())
                if preflight:
                    if catalog:
                        resolved_model = next(
                            (item for item in catalog if item.casefold() == wanted.casefold()), None
                        )
                    else:
                        resolved_model = wanted
                    if resolved_model:
                        candidates.append(Candidate(name, base, resolved_model, key))
                elif base.strip() and key.strip():
                    candidates.append(Candidate(name, base, wanted, key))
            continue
        base = settings.ollama_base_url if name == "ollama" else settings.lm_studio_base_url
        key = settings.ollama_api_key if name == "ollama" else settings.lm_studio_api_key
        for model in _local_models(name, base, key, min(settings.llm_timeout_seconds, 5)):
            candidates.append(
                Candidate(name, base, model, key, loaded=_LOCAL_LOADED_CACHE.get((name, model)))
            )
    return candidates


def provider_status(settings: Settings) -> dict:
    """Return a live readiness report; local models are not fixed in settings."""
    if settings.demo_mode:
        return {"demo_mode": True, "providers": [], "message": "External model calls are disabled in DEMO_MODE."}
    results = []
    for name, (base, model, key) in {
        "nvidia": (settings.nvidia_base_url, settings.nvidia_model, settings.nvidia_api_key),
        "api": (settings.llm_base_url, settings.llm_model, settings.llm_api_key),
    }.items():
        resolved_model = _cloud_model_id(base, model, key, min(settings.llm_timeout_seconds, 5))
        results.append({"provider": name, "ready": resolved_model is not None,
                        "models": [resolved_model] if resolved_model else [],
                        "reason": "Live model catalog check passed" if resolved_model else "Key, model, endpoint, or live model check unavailable"})
    for name, base, key in (
        ("ollama", settings.ollama_base_url, settings.ollama_api_key),
        ("lmstudio", settings.lm_studio_base_url, settings.lm_studio_api_key),
    ):
        models = _local_models(name, base, key, min(settings.llm_timeout_seconds, 5))
        results.append({
            "provider": name, "ready": bool(models), "models": models,
            "reason": (
                "Model server is reachable"
                if models
                else "Server unavailable or no models discovered; start Ollama/LM Studio "
                     "and load a small model (for example qwen2.5:3b)"
            ),
            "hint": "For limited RAM use one small quantized chat model and a compact embedding model.",
        })
    return {"demo_mode": False, "providers": results}


def is_configured(settings: Settings) -> bool:
    """True when at least one provider is configured; actual reachability is live-checked."""
    return not settings.demo_mode and bool(
        (settings.nvidia_api_key.strip() and settings.nvidia_model.strip())
        or (settings.llm_api_key.strip() and settings.llm_model.strip())
        or settings.ollama_base_url.strip()
        or settings.lm_studio_base_url.strip()
    )


def configured_model(settings: Settings) -> str:
    """Best-effort current model label for status displays."""
    preferred = settings.llm_provider.strip().lower()
    if preferred == "nvidia" or (preferred == "auto" and settings.nvidia_api_key.strip()):
        return f"nvidia:{settings.nvidia_model}"
    if preferred == "api" or (preferred == "auto" and settings.llm_api_key.strip()):
        return f"api:{settings.llm_model}"
    if preferred == "lmstudio":
        return "lmstudio:auto-detect"
    return "ollama:auto-detect"


def _estimate_input_tokens(messages: list[dict]) -> int:
    text_parts: list[str] = []
    for msg in messages:
        content = msg.get("content")
        if isinstance(content, str):
            text_parts.append(content)
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    text_parts.append(str(part.get("text") or ""))
    joined = "\n".join(text_parts)
    if not joined:
        return 0
    try:
        import tiktoken

        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(joined, disallowed_special=()))
    except Exception:
        return max(1, len(joined) // 4)


def chat_json_with_messages(
    messages: list[dict],
    settings: Settings,
    *,
    max_tokens: int | None = None,
    timeout: int | None = None,
    total_timeout: int | None = None,
) -> tuple[dict, str, dict]:
    """Check providers live, then fail over until a provider returns valid JSON."""
    if settings.demo_mode:
        raise LLMError("DEMO_MODE is enabled; external model calls are disabled")
    ai_progress.emit_step(
        "llm_discover",
        "Checking model availability",
        detail="Verifying configured API and local model endpoints",
    )
    failures: list[str] = []
    candidates = _provider_candidates(settings, preflight=True)
    if not candidates:
        status = provider_status(settings)
        summary = "; ".join(f"{row['provider']}: {row['reason']}" for row in status["providers"])
        raise LLMError("No healthy model provider was found. " + summary)

    started = time.monotonic()
    request_timeout = timeout or settings.llm_timeout_seconds
    input_tokens_est = _estimate_input_tokens(messages)
    for index, candidate in enumerate(candidates):
        remaining = None if total_timeout is None else total_timeout - (time.monotonic() - started)
        if remaining is not None and remaining < 5:
            failures.append("stopped after reaching the total generation time budget")
            break
        local_candidate = candidate.provider in {"ollama", "lmstudio"}
        provider_kind = "local" if local_candidate else "api"
        model_label = f"{candidate.provider}:{candidate.model}"
        candidate_timeout = request_timeout
        if local_candidate and timeout is None:
            candidate_timeout = max(request_timeout, settings.local_llm_timeout_seconds)
        attempt_timeout = candidate_timeout if remaining is None else min(candidate_timeout, remaining)
        requested_tokens = max_tokens or settings.llm_max_tokens
        if local_candidate and settings.local_llm_max_tokens > 0:
            requested_tokens = min(requested_tokens, settings.local_llm_max_tokens)

        if index > 0:
            ai_progress.emit_step(
                f"llm_switch_{index}",
                f"Switching to fallback model ({candidate.model})",
                detail=f"Previous candidate unavailable; routing via {candidate.provider}",
                provider_kind=provider_kind,
                model=model_label,
            )

        if local_candidate:
            load_note = (
                "Already loaded in local memory"
                if candidate.loaded is True
                else "Loading selected model into local memory"
                if candidate.loaded is False
                else "Initializing selected local model"
            )
            ai_progress.emit_step(
                "llm_load",
                f"Initializing local model · {candidate.model}",
                detail=f"{candidate.provider.upper()} · {load_note}",
                provider_kind="local",
                model=model_label,
            )
            ai_progress.emit_step(
                "llm_prompt",
                "Preparing context and prompt tokens",
                detail=f"~{input_tokens_est} input tokens · cap {requested_tokens} output tokens",
                provider_kind="local",
                model=model_label,
                meta={"input_tokens": input_tokens_est, "max_tokens": requested_tokens},
            )
            ai_progress.emit_step(
                "llm_infer",
                f"Performing local inference · {candidate.model}",
                detail="Processing input tokens and generating structured output",
                provider_kind="local",
                model=model_label,
            )
        else:
            ai_progress.emit_step(
                "llm_infer",
                f"Requesting model completion · {candidate.model}",
                detail=f"{candidate.provider.upper()} API · ~{input_tokens_est} input tokens",
                provider_kind="api",
                model=model_label,
                meta={"input_tokens": input_tokens_est},
            )

        payload = {
            "model": candidate.model,
            "temperature": 0.2,
            "max_tokens": requested_tokens,
            "response_format": {"type": "json_object"},
            "messages": messages,
        }
        request = urllib.request.Request(
            url=f"{candidate.base_url.rstrip('/')}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {candidate.api_key}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=attempt_timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
            choices = body.get("choices") or [{}]
            message = choices[0].get("message") or {}
            content = message.get("content")
            if not isinstance(content, str) or not content.strip():
                raise LLMError("The model returned an empty reply")
            parsed = json.loads(content)
            if not isinstance(parsed, dict):
                raise LLMError("The model reply was JSON but not an object")
            usage = body.get("usage") or {}
            used_model = body.get("model") or candidate.model
            usage_stats = {
                "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "completion_tokens": int(usage.get("completion_tokens") or 0),
                "total_tokens": int(usage.get("total_tokens") or 0),
            }
            token_summary = (
                f"{usage_stats['prompt_tokens']} prompt + {usage_stats['completion_tokens']} output tokens"
                if usage_stats["total_tokens"]
                else f"Structured output received from {used_model}"
            )
            ai_progress.emit_step(
                "llm_response",
                "Validated model response",
                status="done",
                detail=token_summary,
                provider_kind=provider_kind,
                model=f"{candidate.provider}:{used_model}",
                meta=usage_stats,
            )
            return parsed, f"{candidate.provider}:{used_model}", usage_stats
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:180]
            failures.append(f"{candidate.provider}/{candidate.model} HTTP {error.code}: {detail}")
        except (urllib.error.URLError, TimeoutError, OSError, KeyError, IndexError, TypeError,
                json.JSONDecodeError, LLMError) as error:
            failures.append(f"{candidate.provider}/{candidate.model}: {error}")
    raise LLMError("All live-checked model providers failed: " + " | ".join(failures))


def chat_json(system: str, user: str, settings: Settings) -> tuple[dict, str]:
    parsed, model, _usage = chat_json_with_messages(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        settings,
    )
    return parsed, model
