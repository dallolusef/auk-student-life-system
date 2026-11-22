"""Idempotent SQLite migration from the Phase B3 schema to Phase C1.

``create_all`` creates missing tables and does not add columns to a table
that already exists. This module adds ``assigned_to`` and
``clarification_note`` only when ``PRAGMA table_info`` shows they are
absent, creates ``request_events`` when that table is absent, and backfills
one ``created`` event per request that does not already have one.

Nothing here drops or rebuilds ``requests``. Running it twice does not add
columns, events, or a second backup.

Schema version lives in ``PRAGMA user_version``. Phase B1 wrote ``0`` on
every ``init_db`` call, so version 0 means "not yet stamped", not "this
file is already current". Column inspection decides what to change.
Version 1 means the C1 columns, the activity table, and the creation
backfill have been applied.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.models import (
    ASSIGNEE_MAX_LENGTH,
    CLARIFICATION_NOTE_MAX_LENGTH,
    DEMO_ACTOR,
    RequestAssignee,
    RequestEvent,
    RequestEventType,
    RequestStatus,
)

SCHEMA_VERSION = 1


def _sql_string_list(values: tuple[str, ...]) -> str:
    return ", ".join("'" + value.replace("'", "''") + "'" for value in values)


def _sqlite_file(database_url: str) -> Path | None:
    if not database_url.startswith("sqlite:///") or ":memory:" in database_url:
        return None
    return Path(database_url.removeprefix("sqlite:///"))


def _column_names(connection: Connection, table: str) -> set[str]:
    if table not in {"requests", "request_events"}:
        raise ValueError(f"Unexpected table name: {table}")
    rows = connection.execute(text(f"PRAGMA table_info({table})")).fetchall()
    return {row[1] for row in rows}


def _is_pre_c1_file(path: Path) -> bool:
    """True when an on-disk database still has the Phase B3 request shape."""
    if not path.is_file() or path.stat().st_size == 0:
        return False
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        if "requests" not in tables:
            return False
        columns = {row[1] for row in connection.execute("PRAGMA table_info(requests)")}
        return (
            "assigned_to" not in columns
            or "clarification_note" not in columns
            or "request_events" not in tables
        )
    finally:
        connection.close()


def backup_legacy_sqlite_file(database_url: str) -> Path | None:
    """Copy a pre-C1 database file before it is changed.

    The copy sits beside the original and is named
    ``<stem>.c1-premigration-<utc timestamp><suffix>``. Fresh files and
    databases that already have the C1 columns are not copied. The original
    is never deleted. ``init_db`` runs on every startup, so a second start
    does not write another copy.
    """
    path = _sqlite_file(database_url)
    if path is None or not _is_pre_c1_file(path):
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destination = path.with_name(f"{path.stem}.c1-premigration-{stamp}{path.suffix}")
    if destination.exists():
        destination = path.with_name(
            f"{path.stem}.c1-premigration-{stamp}-{destination.stat().st_mtime_ns}{path.suffix}"
        )
    source = sqlite3.connect(path)
    try:
        target = sqlite3.connect(destination)
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()
    return destination


def apply_schema_migrations(connection: Connection) -> None:
    """Apply C1 changes inside the caller's transaction.

    Column and table checks make a second call a no-op aside from leaving
    ``user_version`` at ``SCHEMA_VERSION`` when it was already there.
    """
    tables = {
        row[0]
        for row in connection.execute(
            text("SELECT name FROM sqlite_master WHERE type = 'table'")
        ).fetchall()
    }
    if "requests" not in tables:
        raise RuntimeError("requests table is missing; refusing to migrate")

    columns = _column_names(connection, "requests")
    if "assigned_to" not in columns:
        allowed = _sql_string_list(tuple(item.value for item in RequestAssignee))
        connection.execute(
            text(
                "ALTER TABLE requests ADD COLUMN assigned_to "
                f"VARCHAR({ASSIGNEE_MAX_LENGTH}) "
                f"CHECK (assigned_to IS NULL OR assigned_to IN ({allowed}))"
            )
        )
    if "clarification_note" not in columns:
        connection.execute(
            text(
                "ALTER TABLE requests ADD COLUMN clarification_note "
                f"VARCHAR({CLARIFICATION_NOTE_MAX_LENGTH}) "
                "CHECK (clarification_note IS NULL OR "
                f"length(clarification_note) <= {CLARIFICATION_NOTE_MAX_LENGTH})"
            )
        )

    if "request_events" not in tables:
        RequestEvent.__table__.create(connection)

    connection.execute(
        text(
            """
            INSERT INTO request_events (
                request_id,
                event_type,
                previous_value,
                new_value,
                actor,
                created_at
            )
            SELECT
                requests.id,
                :event_type,
                NULL,
                :new_value,
                :actor,
                requests.created_at
            FROM requests
            WHERE NOT EXISTS (
                SELECT 1
                FROM request_events
                WHERE request_events.request_id = requests.id
                  AND request_events.event_type = :event_type
            )
            """
        ),
        {
            "event_type": RequestEventType.CREATED.value,
            "new_value": RequestStatus.NEW.value,
            "actor": DEMO_ACTOR,
        },
    )

    current = connection.execute(text("PRAGMA user_version")).scalar_one()
    if int(current) != SCHEMA_VERSION:
        connection.execute(text(f"PRAGMA user_version = {SCHEMA_VERSION}"))
