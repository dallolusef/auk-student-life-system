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


def get_cors_origins() -> list[str]:
    raw = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    return [origin.strip() for origin in raw.split(",") if origin.strip()]
