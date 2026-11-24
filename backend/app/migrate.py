"""Versioned SQLite migration for the local request database.

``create_all`` creates missing tables and does not add columns to a table
that already exists. Version 1 adds the Phase C1 columns, ``request_events``,
and one ``created`` backfill row per request that does not already have one.
Version 2 adds ``users``, ``sessions``, ``requests.owner_user_id``, and the
activity actor columns. Version 3 adds nullable ``users.student_id`` and
``users.student_email`` plus unique indexes. It does not fill those columns
and it does not rewrite requests or activity rows.

Nothing here deletes requests or activity rows, and nothing writes a
``user_version`` lower than the value already stored. ``user_version`` 0 is
the unstamped Phase B file. The runner chains version 0 to 1 to 2 to 3.

The Phase C1 ``actor`` check allowed only ``demo-system``. SQLite cannot drop
a CHECK, so a version-1 ``request_events`` table is rebuilt inside the same
transaction: new table, copy, row-count check, foreign-key check, integrity
check, swap, and indexes. A table that already has ``actor_user_id`` is left
in place. Append-only is still an API rule. A trigger that blocked UPDATE
would also block the ordering test that rewrites a fixture timestamp, so no
trigger is installed.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import MetaData, text
from sqlalchemy.engine import Connection

from app.models import (
    ASSIGNEE_MAX_LENGTH,
    ACTOR_TYPE_SYSTEM,
    CLARIFICATION_NOTE_MAX_LENGTH,
    DEMO_ACTOR,
    RequestAssignee,
    RequestEvent,
    RequestEventType,
    RequestStatus,
    StudentRequest,
    User,
    UserSession,
)

SCHEMA_VERSION = 3
_V1_VERSION = 1
_V2_VERSION = 2


def _sql_string_list(values: tuple[str, ...]) -> str:
    return ", ".join("'" + value.replace("'", "''") + "'" for value in values)


def _sqlite_file(database_url: str) -> Path | None:
    if not database_url.startswith("sqlite:///") or ":memory:" in database_url:
        return None
    return Path(database_url.removeprefix("sqlite:///"))


def _column_names(connection: Connection, table: str) -> set[str]:
    if table not in {"requests", "request_events", "users", "sessions"}:
        raise ValueError(f"Unexpected table name: {table}")
    rows = connection.execute(text(f"PRAGMA table_info({table})")).fetchall()
    return {row[1] for row in rows}


def _table_names(connection: Connection) -> set[str]:
    return {
        row[0]
        for row in connection.execute(
            text("SELECT name FROM sqlite_master WHERE type = 'table'")
        ).fetchall()
    }


def _user_version(connection: Connection) -> int:
    return int(connection.execute(text("PRAGMA user_version")).scalar_one())


def _set_user_version(connection: Connection, version: int) -> None:
    current = _user_version(connection)
    if version < current:
        raise RuntimeError(f"Refusing to lower PRAGMA user_version from {current} to {version}")
    if version != current:
        connection.execute(text(f"PRAGMA user_version = {int(version)}"))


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


def _needs_v2_backup(path: Path) -> bool:
    """True when an on-disk database is not yet at schema version 2."""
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
        version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        columns = {row[1] for row in connection.execute("PRAGMA table_info(requests)")}
        if version >= _V2_VERSION and "owner_user_id" in columns and "users" in tables:
            return False
        return True
    finally:
        connection.close()


def _backup_sqlite_file(path: Path, label: str) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destination = path.with_name(f"{path.stem}.{label}-{stamp}{path.suffix}")
    if destination.exists():
        destination = path.with_name(
            f"{path.stem}.{label}-{stamp}-{destination.stat().st_mtime_ns}{path.suffix}"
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
    return _backup_sqlite_file(path, "c1-premigration")


def backup_pre_v2_sqlite_file(database_url: str) -> Path | None:
    """Copy a database that is not yet schema version 2.

    The copy is ``<stem>.d1a-premigration-<utc timestamp><suffix>``. A file
    that is already version 2, with ``owner_user_id`` and ``users``, is not
    copied. A second startup does not write another copy. The original is
    never deleted. A pre-C1 file is also copied by
    ``backup_legacy_sqlite_file``; this copy is the additional version-2
    snapshot of that same original.
    """
    path = _sqlite_file(database_url)
    if path is None or not _needs_v2_backup(path):
        return None
    return _backup_sqlite_file(path, "d1a-premigration")


def _needs_v3_backup(path: Path) -> bool:
    """True when an on-disk database is not yet at schema version 3."""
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
        version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        if "users" not in tables:
            return version < SCHEMA_VERSION
        columns = {row[1] for row in connection.execute("PRAGMA table_info(users)")}
        if (
            version >= SCHEMA_VERSION
            and "student_id" in columns
            and "student_email" in columns
        ):
            return False
        return True
    finally:
        connection.close()


def backup_pre_v3_sqlite_file(database_url: str) -> Path | None:
    """Copy a database that is not yet schema version 3.

    The copy is ``<stem>.d1b-premigration-<utc timestamp><suffix>``. A file
    that is already version 3, with both identity columns, is not copied. A
    second startup does not write another copy. The original is never deleted.
    Existing request rows, users, sessions, and activity rows stay in place.
    """
    path = _sqlite_file(database_url)
    if path is None or not _needs_v3_backup(path):
        return None
    return _backup_sqlite_file(path, "d1b-premigration")


def _apply_v1(connection: Connection) -> None:
    """Add C1 columns, create activity when missing, and backfill later.

    The backfill runs after version 2 has given ``request_events`` its final
    columns. See ``_backfill_created_events``.
    """
    tables = _table_names(connection)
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


def _ensure_account_tables(connection: Connection) -> None:
    User.__table__.create(connection, checkfirst=True)
    UserSession.__table__.create(connection, checkfirst=True)


def _add_student_identity_columns(connection: Connection) -> None:
    """Add the nullable student identity columns and their unique indexes.

    ``CREATE UNIQUE INDEX`` allows many NULLs in SQLite, so accounts without
    an identity, including every staff and student-employee row, stay valid.
    The columns are not backfilled.
    """
    if "users" not in _table_names(connection):
        return
    columns = _column_names(connection, "users")
    if "student_id" not in columns:
        connection.execute(text("ALTER TABLE users ADD COLUMN student_id VARCHAR(32)"))
    if "student_email" not in columns:
        connection.execute(text("ALTER TABLE users ADD COLUMN student_email VARCHAR(254)"))
    connection.execute(
        text("CREATE UNIQUE INDEX IF NOT EXISTS uq_users_student_id ON users (student_id)")
    )
    connection.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_student_email ON users (student_email)"
        )
    )


def _add_owner_column(connection: Connection) -> None:
    columns = _column_names(connection, "requests")
    if "owner_user_id" in columns:
        return
    connection.execute(
        text("ALTER TABLE requests ADD COLUMN owner_user_id INTEGER REFERENCES users(id)")
    )


def _check_integrity(connection: Connection) -> None:
    integrity = connection.execute(text("PRAGMA integrity_check")).scalar_one()
    if integrity != "ok":
        raise RuntimeError(f"SQLite integrity_check failed: {integrity}")
    violations = connection.execute(text("PRAGMA foreign_key_check")).fetchall()
    if violations:
        raise RuntimeError(f"SQLite foreign_key_check failed: {violations!r}")


def _rebuild_request_events_if_needed(connection: Connection) -> None:
    """Replace a version-1 activity table whose actor check is demo-system only."""
    if "request_events" not in _table_names(connection):
        RequestEvent.__table__.create(connection)
        return
    columns = _column_names(connection, "request_events")
    if "actor_user_id" in columns and "actor_type" in columns:
        return

    unexpected = connection.execute(
        text("SELECT COUNT(*) FROM request_events WHERE actor <> :actor"),
        {"actor": DEMO_ACTOR},
    ).scalar_one()
    if int(unexpected) != 0:
        raise RuntimeError(
            "Refusing to rebuild request_events because an actor is not demo-system"
        )

    old_count = int(connection.execute(text("SELECT COUNT(*) FROM request_events")).scalar_one())
    # The copy needs the referenced tables in its own metadata so SQLite can
    # render the foreign keys. Indexes are created after the swap so they do
    # not collide with the names still attached to the old table.
    metadata = MetaData()
    User.__table__.to_metadata(metadata)
    StudentRequest.__table__.to_metadata(metadata)
    replacement = RequestEvent.__table__.to_metadata(metadata, name="request_events_v2")
    replacement.indexes.clear()
    replacement.create(connection)
    connection.execute(
        text(
            """
            INSERT INTO request_events_v2 (
                id,
                request_id,
                event_type,
                previous_value,
                new_value,
                actor,
                actor_type,
                actor_user_id,
                created_at
            )
            SELECT
                id,
                request_id,
                event_type,
                previous_value,
                new_value,
                actor,
                :actor_type,
                NULL,
                created_at
            FROM request_events
            """
        ),
        {"actor_type": ACTOR_TYPE_SYSTEM},
    )
    new_count = int(
        connection.execute(text("SELECT COUNT(*) FROM request_events_v2")).scalar_one()
    )
    if new_count != old_count:
        raise RuntimeError(
            f"request_events rebuild copied {new_count} rows; expected {old_count}"
        )
    _check_integrity(connection)
    connection.execute(text("DROP TABLE request_events"))
    connection.execute(text("ALTER TABLE request_events_v2 RENAME TO request_events"))
    copied = int(connection.execute(text("SELECT COUNT(*) FROM request_events")).scalar_one())
    if copied != old_count:
        raise RuntimeError(
            f"request_events rebuild kept {copied} rows; expected {old_count}"
        )
    _check_integrity(connection)


def _ensure_indexes(connection: Connection) -> None:
    connection.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_request_events_request_id "
            "ON request_events (request_id)"
        )
    )
    connection.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_request_events_actor_user_id "
            "ON request_events (actor_user_id)"
        )
    )
    connection.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_requests_owner_user_id "
            "ON requests (owner_user_id)"
        )
    )


def _backfill_created_events(connection: Connection) -> None:
    connection.execute(
        text(
            """
            INSERT INTO request_events (
                request_id,
                event_type,
                previous_value,
                new_value,
                actor,
                actor_type,
                actor_user_id,
                created_at
            )
            SELECT
                requests.id,
                :event_type,
                NULL,
                :new_value,
                :actor,
                :actor_type,
                NULL,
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
            "actor_type": ACTOR_TYPE_SYSTEM,
        },
    )


def apply_schema_migrations(connection: Connection) -> None:
    """Apply versions 1, 2, and 3 inside the caller's transaction.

    Idempotent column and table checks make a second call a no-op aside from
    the created-event backfill, which still skips requests that already have
    a ``created`` row. ``user_version`` is raised toward 3 when it was lower.
    It is never lowered, including when it is already above 3. Version 3 does
    not write student ids or emails.
    """
    current = _user_version(connection)
    _ensure_account_tables(connection)
    _apply_v1(connection)
    _add_owner_column(connection)
    _rebuild_request_events_if_needed(connection)
    _ensure_indexes(connection)
    _add_student_identity_columns(connection)
    _backfill_created_events(connection)
    if current < _V1_VERSION:
        _set_user_version(connection, _V1_VERSION)
        current = _V1_VERSION
    if current < _V2_VERSION:
        _set_user_version(connection, _V2_VERSION)
        current = _V2_VERSION
    if current < SCHEMA_VERSION:
        _set_user_version(connection, SCHEMA_VERSION)
