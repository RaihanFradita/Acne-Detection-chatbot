"""Environment based backend configuration."""

import os
from dotenv import load_dotenv

load_dotenv()


def _resolve_app_env(environ=None):
    """Resolve environment with production signals first, then APP_ENV > ENVIRONMENT > FLASK_ENV."""
    env = os.environ if environ is None else environ
    configured = {
        key: str(env.get(key, "")).strip().lower()
        for key in ("APP_ENV", "ENVIRONMENT", "FLASK_ENV")
    }
    vercel_production = (
        str(env.get("VERCEL", "")).strip().lower() in {"1", "true", "yes"}
        or str(env.get("VERCEL_ENV", "")).strip().lower() == "production"
    )
    if vercel_production or "production" in configured.values():
        return "production"
    return configured["APP_ENV"] or configured["ENVIRONMENT"] or configured["FLASK_ENV"] or "development"


APP_ENV = _resolve_app_env()

FLASK_HOST = os.getenv("FLASK_HOST", "127.0.0.1")
FLASK_PORT = int(os.getenv("FLASK_PORT", "5000"))
FLASK_DEBUG = os.getenv("FLASK_DEBUG", "false").lower() in {"1", "true", "yes"}
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma3:4b")
OLLAMA_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "120"))
OLLAMA_TEMPERATURE = float(os.getenv("OLLAMA_TEMPERATURE", "0.1"))
OLLAMA_TOP_P = float(os.getenv("OLLAMA_TOP_P", "0.8"))
OLLAMA_TOP_K = int(os.getenv("OLLAMA_TOP_K", "20"))
OLLAMA_REPEAT_PENALTY = float(os.getenv("OLLAMA_REPEAT_PENALTY", "1.1"))
OLLAMA_NUM_PREDICT = int(os.getenv("OLLAMA_NUM_PREDICT", "300"))
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "2048"))
OLLAMA_DEBUG_LOGS = os.getenv("OLLAMA_DEBUG_LOGS", "false").lower() in {"1", "true", "yes"}
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
OLLAMA_EMBED_TIMEOUT = float(os.getenv("OLLAMA_EMBED_TIMEOUT", "10"))
HEALTH_TIMEOUT = float(os.getenv("HEALTH_TIMEOUT", "3"))

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest").strip()
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "auto").strip().lower()
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "").strip()
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
