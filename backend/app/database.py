"""SQLAlchemy 2.x setup for the local SQLite database.

Phase A declares no tables. ``init_db`` still creates the database file and
runs ``create_all`` so later phases can add models without a new bootstrap.
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_database_url


class Base(DeclarativeBase):
    """Declarative base. No mapped tables in Phase A."""


engine: Engine | None = None
SessionLocal: sessionmaker[Session] | None = None


def _ensure_sqlite_directory(url: str) -> None:
    if not url.startswith("sqlite:///") or ":memory:" in url:
        return
    path = Path(url.removeprefix("sqlite:///"))
    path.parent.mkdir(parents=True, exist_ok=True)


def init_engine(url: str | None = None) -> Engine:
    """Create the global engine and session factory."""
    global engine, SessionLocal
    database_url = url or get_database_url()
    _ensure_sqlite_directory(database_url)
    connect_args: dict[str, object] = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    if engine is not None:
        engine.dispose()
    engine = create_engine(database_url, connect_args=connect_args)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return engine


def init_db(url: str | None = None) -> Engine:
    """Create the SQLite file, if needed, and any declared tables.

    Phase A has no mapped tables. A ``user_version`` write forces SQLite to
    store a real database header instead of leaving a zero-byte file.
    """
    bound = init_engine(url)
    Base.metadata.create_all(bind=bound)
    with bound.begin() as connection:
        connection.execute(text("PRAGMA user_version = 0"))
    return bound


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a session and closes it."""
    if SessionLocal is None:
        init_db()
    assert SessionLocal is not None
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database() -> dict[str, str | None]:
    """Run ``SELECT 1``. Never raises; failures are reported in the payload."""
    if engine is None:
        init_db()
    assert engine is not None
    dialect = engine.dialect.name
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        return {"status": "error", "dialect": dialect, "detail": str(exc)}
    return {"status": "ok", "dialect": dialect, "detail": None}
