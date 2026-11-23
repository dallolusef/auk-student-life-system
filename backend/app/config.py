"""Non-secret local configuration.

Values come from the process environment, with defaults that work for a
local demo. A ``.env`` file in ``backend/`` is loaded when present.
Do not put secrets in this project.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_ROOT / ".env")

APP_NAME = os.getenv(
    "APP_NAME",
    "AUK Student Life Request & Follow-Up System",
)
APP_VERSION = os.getenv("APP_VERSION", "0.1.0")
DEFAULT_SQLITE_PATH = BACKEND_ROOT / "data" / "auk_student_life.db"


def _sqlite_url(path: Path) -> str:
    return "sqlite:///" + path.resolve().as_posix()


def get_database_url() -> str:
    """Return the SQLAlchemy database URL.

    Relative SQLite paths are resolved from ``backend/`` so the file location
    does not depend on the shell's working directory.
    """
    raw = os.getenv("DATABASE_URL")
    if not raw:
        return _sqlite_url(DEFAULT_SQLITE_PATH)
    if raw.startswith("sqlite:///"):
        path_part = raw.removeprefix("sqlite:///")
        if path_part == ":memory:" or path_part.startswith(":memory:"):
            return raw
        path = Path(path_part)
        if not path.is_absolute():
            path = BACKEND_ROOT / path
        return _sqlite_url(path)
    return raw


COOKIE_NAME = "auk_session"
DEFAULT_SESSION_TTL_SECONDS = 8 * 60 * 60
_TRUE_VALUES = {"1", "true", "yes", "on"}


def get_cors_origins() -> list[str]:
    """Trusted browser origins for CORS and for the Origin check.

    ``AUK_CORS_ORIGINS`` wins when it is set. ``CORS_ORIGINS`` remains as the
    Phase A name so an existing local ``.env`` still works. ``*`` is rejected
    because credentialed CORS cannot use a wildcard.
    """
    raw = os.getenv("AUK_CORS_ORIGINS")
    if raw is None:
        raw = os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        )
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    if any(origin == "*" for origin in origins):
        raise RuntimeError(
            "CORS origins must not include * while cookies are used. "
            "Set AUK_CORS_ORIGINS to explicit origins."
        )
    return origins


def cookie_secure() -> bool:
    """Whether the session cookie sets ``Secure``.

    Default is false so local ``http://127.0.0.1`` works. Set
    ``AUK_COOKIE_SECURE=true`` whenever the API is served over HTTPS.
    """
    return os.getenv("AUK_COOKIE_SECURE", "false").strip().lower() in _TRUE_VALUES


def session_ttl_seconds() -> int:
    """Absolute session lifetime in seconds. Default is 8 hours."""
    raw = os.getenv("AUK_SESSION_TTL_SECONDS", str(DEFAULT_SESSION_TTL_SECONDS))
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError("AUK_SESSION_TTL_SECONDS must be an integer") from exc
    if value <= 0:
        raise RuntimeError("AUK_SESSION_TTL_SECONDS must be positive")
    return value


def session_idle_timeout_seconds() -> int | None:
    """Idle timeout in seconds. ``0`` or unset disables it."""
    raw = os.getenv("AUK_SESSION_IDLE_TIMEOUT_SECONDS", "0").strip()
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError("AUK_SESSION_IDLE_TIMEOUT_SECONDS must be an integer") from exc
    if value < 0:
        raise RuntimeError("AUK_SESSION_IDLE_TIMEOUT_SECONDS must be zero or positive")
    if value == 0:
        return None
    return value


def production_mode() -> bool:
    """True when demo-account seeding must refuse to run."""
    if os.getenv("AUK_PRODUCTION", "").strip().lower() in _TRUE_VALUES:
        return True
    return os.getenv("AUK_ENV", "").strip().lower() == "production"
