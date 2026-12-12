"""Provider adapters and session-scoped API controls for the FAERS app.

No secrets are read for visitors unless the application has authenticated the
current session. Users can still supply a provider key in their own session.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import socket
import time
import urllib.error
import urllib.request
from typing import Callable, Optional

LLM_MODEL = "claude-sonnet-5-5"
GEMINI_TIMEOUT = 40
GEMINI_FALLBACK_MODELS = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.5-flash"]
OPENAI_TIMEOUT = 60
OPENAI_FALLBACK_MODELS = ["gpt-5-mini", "gpt-5.4-mini", "gpt-4.1-mini", "gpt-4o-mini"]
LLM_SESSION_LIMIT = 20
MAX_PROMPT_CHARS = 24_000


def provider_api_key(provider: str, st_module, providers: dict) -> str:
    """Return a visitor-provided key, or a server key for authenticated users only."""
    if provider not in providers:
        return ""
    meta = providers[provider]
    key = str(st_module.session_state.get(meta["input"]) or "").strip()
    if key:
        return key
    if st_module.session_state.get("server_keys_enabled", False):
        key = os.environ.get(meta["env"], "").strip()
        if not key and provider == "gemini":
            key = os.environ.get("GOOGLE_API_KEY", "").strip()
        if not key:
            try:
                key = str(st_module.secrets.get(meta["env"], "") or "").strip()
                if not key and provider == "gemini":
                    key = str(st_module.secrets.get("GOOGLE_API_KEY", "") or "").strip()
            except Exception:
                key = ""
    return key


def _post_json(url: str, payload: dict, headers: dict, timeout: int):
    """POST JSON using urllib; return (data, error, HTTP status)."""
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers=dict({"Content-Type": "application/json"}, **headers),
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8")), None, 200
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore")[:400]
        return None, f"HTTP {exc.code}: {detail}", exc.code
    except (TimeoutError, socket.timeout):
        return None, "timeout", None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            return None, "timeout", None
        return None, f"Network error: {exc.reason}", None


def _call_claude(key: str, system: str, prompt: str, max_tokens: int):
    import anthropic

    client = anthropic.Anthropic(api_key=key)
    message = client.messages.create(
        model=LLM_MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(block.text for block in message.content if block.type == "text"), None


def _gemini_one_model(model: str, key: str, system: str, prompt: str, max_tokens: int):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    base = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
    }
    attempts = [
        {"thinkingConfig": {"thinkingLevel": "minimal"}},
        {"thinkingConfig": {"thinkingLevel": "low"}},
        {"thinkingConfig": {"thinkingBudget": 0}},
        {},
    ]
    last_error, last_code = "Gemini request failed.", None
    for extra in attempts:
        generation = {"maxOutputTokens": max(max_tokens * 4, 1024)}
        generation.update(extra)
        data, error, code = _post_json(
            url,
            dict(base, generationConfig=generation),
            {"x-goog-api-key": key},
            GEMINI_TIMEOUT,
        )
        if error:
            last_error, last_code = error, code
            if code == 400 and extra and "think" in error.lower():
                continue
            return None, error, code
        parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
        answer = "".join(part.get("text", "") for part in parts if not part.get("thought"))
        if answer.strip():
            return answer, None, 200
        return None, "Empty response (the answer may have been blocked).", 200
    return None, last_error, last_code


def _openai_one_model(model: str, key: str, system: str, prompt: str, max_tokens: int):
    url = "https://api.openai.com/v1/chat/completions"
    messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
    attempts = [{"reasoning_effort": "minimal"}, {"reasoning_effort": "low"}, {}]
    last_error, last_code = "OpenAI request failed.", None
    for extra in attempts:
        payload = {
            "model": model,
            "messages": messages,
            "max_completion_tokens": max(max_tokens * 3, 1024),
        }
        payload.update(extra)
        data, error, code = _post_json(
            url, payload, {"Authorization": f"Bearer {key}"}, OPENAI_TIMEOUT
        )
        if error:
            last_error, last_code = error, code
            low = error.lower()
            if code == 400 and extra and any(word in low for word in ("reasoning", "unsupported", "unrecognized")):
                continue
            return None, error, code
        choices = data.get("choices") or []
        answer = ((choices[0].get("message") or {}).get("content") or "") if choices else ""
        if answer.strip():
            return answer, None, 200
        return None, "Empty response.", 200
    return None, last_error, last_code


def _call_model_chain(
    provider: str,
    configured: str,
    fallbacks: list[str],
    model_call: Callable,
    key: str,
    system: str,
    prompt: str,
    max_tokens: int,
    st_module,
    providers: dict,
):
    """Try a configured model, then supported fallbacks for transient/retired IDs."""
    queue, tried, log = [configured], set(), []
    last_error = f"{providers[provider]['name']} request failed."
    while queue:
        model = queue.pop(0)
        if not model or model in tried:
            continue
        tried.add(model)
        started = time.perf_counter()
        answer, error, code = model_call(model, key, system, prompt, max_tokens)
        elapsed = time.perf_counter() - started
        log.append(f"{model} ({'OK' if answer else (error or '')[:40]}, {elapsed:.0f}s)")
        st_module.session_state[f"{provider}_log"] = log
        if answer:
            st_module.session_state[f"{provider}_model_used"] = (model, elapsed)
            return answer, None
        last_error = error
        if code == 404:
            model_match = re.search(r"use models/([A-Za-z0-9._-]+)", error or "")
            queue = ([model_match.group(1)] if model_match else []) + queue + fallbacks
            continue
        # Google may return 400/403 when a legacy Gemini model is listed but
        # generation is not enabled for a new project/account. Try supported
        # current models before giving up, but do not mask authentication errors.
        if provider == "gemini" and code in (400, 403):
            low_error = (error or "").lower()
            if any(term in low_error for term in ("model", "not available", "not supported", "not enabled", "permission")):
                queue.extend(fallbacks)
                continue
        if error == "timeout" or code in (429, 500, 503):
            queue.extend(fallbacks)
            continue
        return None, error
    return None, last_error


def call_provider_llm(
    system: str,
    prompt: str,
    max_tokens: int = 700,
    provider: Optional[str] = None,
    st_module=None,
    providers: Optional[dict] = None,
):
    """Call one configured provider and enforce a session/day request cap."""
    if st_module is None or providers is None:
        raise ValueError("st_module and providers are required")
    provider = provider or st_module.session_state.get("ai_provider", "claude")
    if provider not in providers:
        return None, "unsupported_provider"
    key = provider_api_key(provider, st_module, providers)
    if not key:
        return None, "no_key"

    prompt = str(prompt)[:MAX_PROMPT_CHARS]
    model_preference = {
        "claude": LLM_MODEL,
        "gemini": st_module.session_state.get("gemini_model", GEMINI_FALLBACK_MODELS[0]),
        "openai": st_module.session_state.get("openai_model", OPENAI_FALLBACK_MODELS[0]),
    }.get(provider, "")
    # Cache successful replies per session. The cache key contains only a hash of
    # the provider key; raw credentials and prompt text are not used as dict keys.
    cache_material = "\0".join((
        provider, str(model_preference), str(max_tokens), system, prompt,
        hashlib.sha256(key.encode("utf-8")).hexdigest(),
    ))
    cache_key = hashlib.sha256(cache_material.encode("utf-8")).hexdigest()
    response_cache = st_module.session_state.get("llm_response_cache", {})
    if cache_key in response_cache:
        return response_cache[cache_key], None

    today = datetime.date.today().isoformat()
    usage = st_module.session_state.get("llm_usage", {"date": today, "calls": 0})
    if usage.get("date") != today:
        usage = {"date": today, "calls": 0}
    if int(usage.get("calls", 0)) >= LLM_SESSION_LIMIT:
        st_module.session_state["llm_usage"] = usage
        return None, "session_limit"
    usage["calls"] = int(usage.get("calls", 0)) + 1
    st_module.session_state["llm_usage"] = usage

    try:
        if provider == "gemini":
            configured = (
                st_module.session_state.get("gemini_model") or GEMINI_FALLBACK_MODELS[0]
            ).strip().replace("models/", "")
            answer, error = _call_model_chain(
                "gemini", configured, GEMINI_FALLBACK_MODELS, _gemini_one_model,
                key, system, prompt, max_tokens, st_module, providers,
            )
            if answer:
                response_cache[cache_key] = answer
                while len(response_cache) > 40:
                    response_cache.pop(next(iter(response_cache)))
                st_module.session_state["llm_response_cache"] = response_cache
            return answer, error
        if provider == "openai":
            configured = (st_module.session_state.get("openai_model") or OPENAI_FALLBACK_MODELS[0]).strip()
            answer, error = _call_model_chain(
                "openai", configured, OPENAI_FALLBACK_MODELS, _openai_one_model,
                key, system, prompt, max_tokens, st_module, providers,
            )
            if answer:
                response_cache[cache_key] = answer
                while len(response_cache) > 40:
                    response_cache.pop(next(iter(response_cache)))
                st_module.session_state["llm_response_cache"] = response_cache
            return answer, error
        answer, error = _call_claude(key, system, prompt, max_tokens)
        if answer:
            response_cache[cache_key] = answer
            while len(response_cache) > 40:
                response_cache.pop(next(iter(response_cache)))
            st_module.session_state["llm_response_cache"] = response_cache
        return answer, error
    except ImportError:
        return None, "no_pkg"
    except Exception as exc:
        return None, str(exc)
