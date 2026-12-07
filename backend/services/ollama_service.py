"""LLM client supporting Google Gemini API (with v1beta & auto-model fallback) and local Ollama."""

import logging
import time

import requests
from google import genai
from google.genai import types

from config import (
    FLASK_DEBUG,
    GEMINI_API_KEY,
    GEMINI_MODEL,
    HEALTH_TIMEOUT,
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

logger = logging.getLogger(__name__)
_DISCOVERED_MODELS = []


class OllamaError(RuntimeError):
    """Raised when the configured LLM provider is unavailable or returns an invalid response."""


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
            logger.warning("Failed to list Gemini models: %s", exc)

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
                model_name,
                int((time.perf_counter() - started) * 1000),
                len(messages),
                len(content),
                json_mode,
            )
            return content
        except Exception as exc:
            last_exc = exc
            logger.warning(
                "Gemini attempt failed: model=%s duration_ms=%d error=%s",
                model_name,
                int((time.perf_counter() - started) * 1000),
                exc,
            )
            continue

    raise OllamaError(f"All Gemini fallback models failed: {last_exc}") from last_exc


def chat(messages, json_mode=False, max_tokens=None, temperature=None):
    if GEMINI_API_KEY:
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
            OLLAMA_MODEL, int((time.perf_counter() - started) * 1000), len(messages),
            sum(len(item.get("content", "")) for item in messages), len(content), json_mode,
        )
        if FLASK_DEBUG and OLLAMA_DEBUG_LOGS:
            logger.debug("Ollama debug messages=%r output=%r", messages, content)
        return content
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        logger.warning(
            "Ollama request failed: model=%s duration_ms=%d messages=%d",
            OLLAMA_MODEL, int((time.perf_counter() - started) * 1000), len(messages),
        )
        raise OllamaError("Ollama request failed") from exc


def is_available():
    if GEMINI_API_KEY:
        return True
    try:
        response = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=HEALTH_TIMEOUT)
        return response.status_code == 200
    except requests.RequestException:
        return False
