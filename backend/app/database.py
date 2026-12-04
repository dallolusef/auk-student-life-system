"""SQLAlchemy 2.x setup for the local SQLite database.

``init_db`` creates the database file, runs ``create_all`` for missing tables,
then runs the idempotent migration through schema version 4. ``create_all``
does not add columns to a table that already exists. The migration does that
with ``ALTER TABLE`` and, when an activity check must change, rebuilds
``request_events`` without deleting its rows. It does not drop ``requests``
and it does not create accounts.
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_database_url


class Base(DeclarativeBase):
    """Declarative base shared by every mapped table."""


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection: object, _connection_record: object) -> None:
    """Turn on SQLite foreign keys for activity rows.

    SQLite leaves them off unless every connection asks. Other dialects are
    left alone.
    """
    if not type(dbapi_connection).__module__.startswith("sqlite3"):
        return
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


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
    """Create the SQLite file, missing tables, and any pending schema changes.

    Importing the models registers them on ``Base`` before ``create_all``.
    ``create_all`` adds a missing table and does not drop rows or rewrite
    ``requests``. The migration then applies versions 1, 2, 3, and 4 when
    needed, backfills creation events, and raises ``PRAGMA user_version``
    without ever lowering it. Version 3 adds nullable account identity
    columns and does not fill them. Version 4 adds ``follow_ups`` and links
    new activity rows with ``followup_id``. It does not invent follow-ups.

    Phase B1 set ``user_version`` back to 0 on every call. That write is
    gone. This function does not create user accounts.
    """
    import app.models  # noqa: F401  Registers tables on Base.metadata.
    from app.migrate import (
        apply_schema_migrations,
        backup_legacy_sqlite_file,
        backup_pre_v2_sqlite_file,
        backup_pre_v3_sqlite_file,
        backup_pre_v4_sqlite_file,
    )

    database_url = url or get_database_url()
    backup_legacy_sqlite_file(database_url)
    backup_pre_v2_sqlite_file(database_url)
    backup_pre_v3_sqlite_file(database_url)
    backup_pre_v4_sqlite_file(database_url)
    bound = init_engine(database_url)
    Base.metadata.create_all(bind=bound)
    with bound.begin() as connection:
        apply_schema_migrations(connection)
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
