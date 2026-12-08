"""Shared logging setup and structured pipeline trace logger."""

from dataclasses import asdict, dataclass, field
import json
import logging
import re

_EMAIL_OR_PHONE_RE = re.compile(
    r"([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+|\b(?:\+62|08)\d{8,12}\b)"
)
_AUTHORIZATION_HEADER_RE = re.compile(
    r"(?im)(\b(?:authorization|proxy-authorization)\s*[:=]\s*)[^\r\n,;]+"
)
_BEARER_TOKEN_RE = re.compile(r"(?i)\bbearer\s+[a-z0-9._~+/-]+=*")
_JWT_RE = re.compile(
    r"(?<![a-z0-9_-])[a-z0-9_-]{8,}\.[a-z0-9_-]{8,}\.[a-z0-9_-]{8,}(?![a-z0-9_-])",
    re.IGNORECASE,
)
_GEMINI_API_KEY_RE = re.compile(r"\bAIza[a-z0-9_-]{20,}\b", re.IGNORECASE)
_SECRET_ASSIGNMENT_RE = re.compile(
    r"""(?ix)
    (?P<key>["']?\b(?:[a-z0-9]+[_\-\s])*
        (?:api[_\-\s]?key|access[_\-\s]?token|refresh[_\-\s]?token|
           auth[_\-\s]?token|bearer[_\-\s]?token|token|jwt|password|passwd|
           secret(?:[_\-\s]?key)?|client[_\-\s]?secret|service[_\-\s]?role[_\-\s]?key|
           anon[_\-\s]?key|private[_\-\s]?key|key)\b["']?\s*[:=]\s*)
    (?P<value>"[^"]*"|'[^']*'|[^\s,;&}]+)
    """
)


def configure_logging(level=logging.INFO):
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def _redact(text: str | None, max_len: int = 240) -> str | None:
    if text is None:
        return None
    cleaned = text.strip()
    cleaned = _AUTHORIZATION_HEADER_RE.sub(r"\1[REDACTED]", cleaned)
    cleaned = _BEARER_TOKEN_RE.sub("Bearer [REDACTED]", cleaned)
    cleaned = _SECRET_ASSIGNMENT_RE.sub(r"\g<key>[REDACTED]", cleaned)
    cleaned = _JWT_RE.sub("[REDACTED]", cleaned)
    cleaned = _GEMINI_API_KEY_RE.sub("[REDACTED]", cleaned)
    cleaned = _EMAIL_OR_PHONE_RE.sub("[REDACTED]", cleaned)
    return cleaned[:max_len]


def sanitize_log_text(text: str | None, max_len: int = 240) -> str | None:
    return _redact(text, max_len=max_len)


def _sanitize_log_payload(value):
    if isinstance(value, str):
        return _redact(value)
    if isinstance(value, dict):
        return {
            _redact(str(key), max_len=80) or "": _sanitize_log_payload(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_sanitize_log_payload(item) for item in value]
    return value


def exception_status_code(exc):
    response = getattr(exc, "response", None)
    status_code = getattr(response, "status_code", None)
    if not isinstance(status_code, int) or isinstance(status_code, bool):
        status_code = getattr(exc, "status_code", None)
    if (
        isinstance(status_code, int)
        and not isinstance(status_code, bool)
        and 100 <= status_code <= 599
    ):
        return status_code
    return None


@dataclass
class PipelineTrace:
    request_id: str
    conversation_id: str | None = None
    incoming_message: str = ""
    history_length: int = 0
    resolved_context: str | None = None
    detected_intent: str | None = None
    scope_result: str | None = None
    symptoms: dict | None = None
    fuzzy_result: dict | None = None
    retrieved_docs: list[str] = field(default_factory=list)
    retrieved_products: list[str] = field(default_factory=list)
    ollama_status: str = "not_called"
    model_response_preview: str | None = None
    validation_result: str = "not_run"
    fallback_reason: str | None = None

    @property
    def is_fallback(self):
        return bool(self.fallback_reason)

    def set_message(self, message: str):
        self.incoming_message = sanitize_log_text(message, max_len=200) or ""

    def set_model_response(self, raw_response: str | None):
        self.model_response_preview = sanitize_log_text(raw_response, max_len=200)

    def emit(self, logger: logging.Logger, level: int = logging.INFO):
        payload = _sanitize_log_payload(asdict(self))
        payload["is_fallback"] = self.is_fallback
        logger.log(level, "PIPELINE_TRACE %s", json.dumps(payload, ensure_ascii=False))
