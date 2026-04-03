"""
Centralized configuration for the Hotel AI system.
All settings are read from environment variables (loaded from .env).
"""

import os
import secrets
from dotenv import load_dotenv

load_dotenv()


def _ensure_secret_key() -> str:
    """
    Return a stable Flask secret key.

    If FLASK_SECRET_KEY is already set in the environment (loaded from .env),
    use it as-is. Otherwise auto-generate a cryptographically strong key,
    persist it to .env so it survives restarts, and return it.

    This prevents session invalidation on every app restart.
    """
    key = os.getenv("FLASK_SECRET_KEY", "").strip()
    if key:
        return key

    new_key = secrets.token_hex(32)
    env_path = os.path.join(os.path.dirname(__file__), ".env")
    try:
        with open(env_path, "a", encoding="utf-8") as f:
            f.write(f"\nFLASK_SECRET_KEY={new_key}\n")
    except OSError:
        pass  # read-only filesystem — key will be ephemeral this run only

    os.environ["FLASK_SECRET_KEY"] = new_key
    return new_key


class Config:
    # ── Flask ──────────────────────────────────────────────────────
    SECRET_KEY: str     = _ensure_secret_key()
    ENV: str            = os.getenv("FLASK_ENV", "production")
    DEBUG: bool         = ENV == "development"

    # ── Server ─────────────────────────────────────────────────────
    HOST: str           = os.getenv("HOST", "0.0.0.0")
    PORT: int           = int(os.getenv("PORT", "5000"))

    # ── CORS ───────────────────────────────────────────────────────
    # Comma-separated list of allowed origins, e.g. "https://hotel.com,http://localhost:5000"
    _cors_raw: str      = os.getenv("CORS_ORIGINS", "http://localhost:5000,http://127.0.0.1:5000")
    CORS_ORIGINS: list  = [o.strip() for o in _cors_raw.split(",") if o.strip()]

    # ── Database ───────────────────────────────────────────────────
    DB_PATH: str        = os.getenv(
        "DB_PATH",
        os.path.join(os.path.dirname(__file__), "data", "hotel.db"),
    )

    # ── WhatsApp Meta Cloud API ────────────────────────────────────
    META_PHONE_NUMBER_ID: str      = os.getenv("META_PHONE_NUMBER_ID", "")
    META_ACCESS_TOKEN: str         = os.getenv("META_ACCESS_TOKEN", "")
    META_WEBHOOK_VERIFY_TOKEN: str = os.getenv("META_WEBHOOK_VERIFY_TOKEN", "hotel_verify_token")
    META_API_VERSION: str          = os.getenv("META_API_VERSION", "v19.0")
    META_API_TIMEOUT: int          = int(os.getenv("META_API_TIMEOUT", "15"))

    # ── AI Agent ───────────────────────────────────────────────────
    OLLAMA_URL: str             = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
    OLLAMA_MODEL: str           = os.getenv("OLLAMA_MODEL", "mistral")
    OLLAMA_TIMEOUT: int         = int(os.getenv("OLLAMA_TIMEOUT", "30"))
    # Minimum keyword-match ratio to accept a rule-based answer (0.0–1.0)
    AGENT_RULE_THRESHOLD: float = float(os.getenv("AGENT_RULE_THRESHOLD", "0.15"))

    # ── Scheduler ──────────────────────────────────────────────────
    # Hours before check-in to send automated message
    CHECKIN_SEND_WINDOW_HOURS: int   = int(os.getenv("CHECKIN_SEND_WINDOW_HOURS", "6"))
    SCHEDULER_INTERVAL_SECONDS: int  = int(os.getenv("SCHEDULER_INTERVAL_SECONDS", "60"))

    # ── Logging ────────────────────────────────────────────────────
    LOG_LEVEL: str      = os.getenv("LOG_LEVEL", "INFO")
    LOG_DIR: str        = os.path.join(os.path.dirname(__file__), "logs")

    @classmethod
    def is_simulation_mode(cls) -> bool:
        """True when Meta credentials are not configured."""
        placeholder = "your_phone_number_id_here"
        return (
            not cls.META_PHONE_NUMBER_ID
            or cls.META_PHONE_NUMBER_ID.strip() == placeholder
        )

    @classmethod
    def validate(cls) -> list[str]:
        """Return a list of configuration warnings (non-fatal)."""
        warnings = []
        if cls.is_simulation_mode():
            warnings.append("META_PHONE_NUMBER_ID not set — running in simulation mode")
        return warnings
