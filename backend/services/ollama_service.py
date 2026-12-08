"""LLM client supporting Google Gemini API (with v1beta & auto-model fallback) and local Ollama."""

import logging
import time

import requests
from google import genai
from google.genai import types

from config import (
    APP_ENV,
    FLASK_DEBUG,
    GEMINI_API_KEY,
    GEMINI_MODEL,
    HEALTH_TIMEOUT,
    LLM_PROVIDER,
    OLLAMA_BASE_URL,
    OLLAMA_DEBUG_LOGS,
    OLLAMA_MODEL,
    OLLAMA_NUM_CTX,
    OLLAMA_NUM_PREDICT,
    OLLAMA_REPEAT_PENALTY,
    OLLAMA_TEMPERATURE,
    OLLAMA_TIMEOUT,
    OLLAMA_TOP_K,
    OLLAMA_TOP_P,
)
from utils.logger import exception_status_code, sanitize_log_text

logger = logging.getLogger(__name__)
_DISCOVERED_MODELS = []


_VALID_PROVIDERS = {"auto", "gemini", "ollama"}


class OllamaError(RuntimeError):
    """Raised when the configured LLM provider is unavailable, misconfigured, or returns an invalid response."""


def _is_production():
    return (APP_ENV or "").strip().lower() == "production"


def active_provider():
    """Select LLM provider with strict production safety and local Ollama support."""
    provider = (LLM_PROVIDER or "auto").strip().lower()
    if _is_production():
        if provider == "ollama":
            raise OllamaError("Configuration error: Ollama provider is not allowed in production")
        if provider not in {"auto", "gemini"}:
            raise OllamaError("Configuration error: invalid LLM_PROVIDER")
        if not GEMINI_API_KEY:
            raise OllamaError("Configuration error: GEMINI_API_KEY is required in production")
        return "gemini"

    if provider not in _VALID_PROVIDERS:
        raise OllamaError("Configuration error: invalid LLM_PROVIDER")
    if provider == "gemini":
        if not GEMINI_API_KEY:
            raise OllamaError("Configuration error: GEMINI_API_KEY is required when LLM_PROVIDER=gemini")
        return "gemini"
    if provider == "ollama":
        return "ollama"
    return "gemini" if GEMINI_API_KEY else "ollama"


def _get_candidate_models(client):
    global _DISCOVERED_MODELS
    if not _DISCOVERED_MODELS:
        try:
            available = []
            for m in client.models.list():
                actions = getattr(m, "supported_actions", None) or []
                name = m.name.replace("models/", "")
                if (not actions or "generateContent" in actions) and (
                    "flash" in name or "gemma-3" in name
                ):
                    available.append(name)
            _DISCOVERED_MODELS = available
        except Exception as exc:
            logger.warning(
                "Failed to list Gemini models: error_type=%s status_code=%s",
                type(exc).__name__, exception_status_code(exc) or "unknown",
            )

    base = [
        GEMINI_MODEL,
        "gemini-flash-latest",
        "gemini-flash-lite-latest",
        "gemini-2.5-flash-lite",
        "gemma-3-27b-it",
    ]
    return list(dict.fromkeys(base + _DISCOVERED_MODELS))


def _chat_gemini(messages, json_mode=False, max_tokens=None, temperature=None):
    started = time.perf_counter()
    system_parts = []
    contents = []

    for msg in messages:
        role = msg.get("role", "user")
        text = msg.get("content", "")
        if not text:
            continue
        if role == "system":
            system_parts.append(text)
        else:
            gemini_role = "model" if role == "assistant" else "user"
            contents.append(
                types.Content(
                    role=gemini_role,
                    parts=[types.Part.from_text(text=text)],
                )
            )

    client = genai.Client(
        api_key=GEMINI_API_KEY,
        http_options=types.HttpOptions(api_version="v1beta"),
    )
    candidate_models = _get_candidate_models(client)
    last_exc = None

    for model_name in candidate_models:
        is_gemma = model_name.startswith("gemma-")
        config_kwargs = {
            "temperature": OLLAMA_TEMPERATURE if temperature is None else temperature,
            "top_p": OLLAMA_TOP_P,
            "top_k": OLLAMA_TOP_K,
            "max_output_tokens": max_tokens if max_tokens is not None else max(OLLAMA_NUM_PREDICT, 800),
        }
        run_contents = list(contents)

        if is_gemma and system_parts:
            sys_prefix = "INSTRUKSI SISTEM:\n" + "\n\n".join(system_parts) + "\n\n---\n"
            if run_contents:
                first_text = run_contents[0].parts[0].text
                run_contents[0] = types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=sys_prefix + first_text)],
                )
        else:
            if system_parts:
                config_kwargs["system_instruction"] = "\n\n".join(system_parts)
            if json_mode:
                config_kwargs["response_mime_type"] = "application/json"

        try:
            response = client.models.generate_content(
                model=model_name,
                contents=run_contents,
                config=types.GenerateContentConfig(**config_kwargs),
            )
            content = response.text
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Gemini response content is empty")
            cleaned = content.strip()
            if cleaned.startswith("```"):
                lines = cleaned.splitlines()
                if lines[0].startswith("```"):
                    lines = lines[1:]
                if lines and lines[-1].strip() == "```":
                    lines = lines[:-1]
                content = "\n".join(lines).strip()
            logger.info(
                "Gemini request completed: model=%s duration_ms=%d messages=%d output_chars=%d json=%s",
                sanitize_log_text(model_name, max_len=80),
                int((time.perf_counter() - started) * 1000),
                len(messages),
                len(content),
                json_mode,
            )
            return content
        except Exception as exc:
            last_exc = exc
            logger.warning(
                "Gemini attempt failed: model=%s duration_ms=%d error_type=%s",
                sanitize_log_text(model_name, max_len=80),
                int((time.perf_counter() - started) * 1000),
                type(exc).__name__,
            )
            continue

    raise OllamaError(f"Gemini provider failed ({type(last_exc).__name__})") from last_exc


def chat(messages, json_mode=False, max_tokens=None, temperature=None):
    provider = active_provider()
    if provider == "gemini":
        return _chat_gemini(messages, json_mode=json_mode, max_tokens=max_tokens, temperature=temperature)

    started = time.perf_counter()
    payload = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "keep_alive": "10m",
        "options": {
            "temperature": OLLAMA_TEMPERATURE if temperature is None else temperature,
            "top_p": OLLAMA_TOP_P,
            "top_k": OLLAMA_TOP_K,
            "repeat_penalty": OLLAMA_REPEAT_PENALTY,
            "num_predict": max_tokens if max_tokens is not None else OLLAMA_NUM_PREDICT,
            "num_ctx": OLLAMA_NUM_CTX,
        },
    }
    if json_mode:
        payload["format"] = "json"
    try:
        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/chat", json=payload, timeout=OLLAMA_TIMEOUT
        )
        response.raise_for_status()
        content = response.json()["message"]["content"]
        if not isinstance(content, str):
            raise ValueError("Ollama response content is not text")
        logger.info(
            "Ollama request completed: model=%s duration_ms=%d messages=%d input_chars=%d output_chars=%d json=%s",
                sanitize_log_text(OLLAMA_MODEL, max_len=80),
                int((time.perf_counter() - started) * 1000),
                len(messages),
                sum(len(item.get("content", "")) for item in messages),
                len(content),
                json_mode,
        )
        if FLASK_DEBUG and OLLAMA_DEBUG_LOGS:
            logger.debug(
                "Ollama debug summary: model=%s messages=%d input_chars=%d output_chars=%d",
                sanitize_log_text(OLLAMA_MODEL, max_len=80),
                len(messages),
                sum(len(item.get("content", "")) for item in messages),
                len(content),
            )
        return content
    except requests.Timeout as exc:
        logger.warning(
            "Ollama request timed out: model=%s duration_ms=%d timeout_s=%s messages=%d",
            sanitize_log_text(OLLAMA_MODEL, max_len=80),
            int((time.perf_counter() - started) * 1000),
            OLLAMA_TIMEOUT,
            len(messages),
        )
        raise OllamaError("Ollama request timed out") from exc
    except requests.RequestException as exc:
        logger.warning(
            "Ollama provider unavailable: model=%s duration_ms=%d messages=%d error_type=%s",
            sanitize_log_text(OLLAMA_MODEL, max_len=80),
            int((time.perf_counter() - started) * 1000),
            len(messages),
            type(exc).__name__,
        )
        raise OllamaError("Ollama request failed") from exc
    except (ValueError, KeyError, TypeError) as exc:
        logger.warning(
            "Ollama invalid response: model=%s duration_ms=%d messages=%d error_type=%s",
            sanitize_log_text(OLLAMA_MODEL, max_len=80),
            int((time.perf_counter() - started) * 1000),
            len(messages),
            type(exc).__name__,
        )
        raise OllamaError("Ollama returned invalid response") from exc


def is_available():
    try:
        provider = active_provider()
    except OllamaError:
        return False
    if provider == "gemini":
        return bool(GEMINI_API_KEY)
    try:
        response = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=HEALTH_TIMEOUT)
        return response.status_code == 200
    except requests.RequestException:
        return False
