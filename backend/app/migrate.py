"""Versioned SQLite migration for the local request database.

``create_all`` creates missing tables and does not add columns to a table
that already exists. Version 1 adds the Phase C1 columns, ``request_events``,
and one ``created`` backfill row per request that does not already have one.
Version 2 adds ``users``, ``sessions``, ``requests.owner_user_id``, and the
activity actor columns. Version 3 adds nullable ``users.student_id`` and
``users.student_email`` plus unique indexes. It does not fill those columns
and it does not rewrite requests or activity rows. Version 4 adds
``follow_ups`` and a nullable ``request_events.followup_id``. The activity
event-type check cannot grow with ``ALTER TABLE``, so a pre-version-4
``request_events`` table is rebuilt in the same transaction. Event ids,
timestamps, actors, and values are copied. Old rows keep a null follow-up id.

Nothing here deletes requests, users, sessions, or activity rows, and nothing
writes a ``user_version`` lower than the value already stored. ``user_version``
0 is the unstamped Phase B file. The runner chains version 0 to 1 to 2 to 3
to 4. ``_V3_VERSION`` stays 3. ``SCHEMA_VERSION`` is the latest version.

The Phase C1 ``actor`` check allowed only ``demo-system``. SQLite cannot drop
a CHECK, so a version-1 ``request_events`` table is rebuilt inside the same
transaction: new table, copy, row-count check, foreign-key check, integrity
check, swap, and indexes. A table that already has ``actor_user_id`` is left
for the version-4 rebuild when ``followup_id`` or the expanded event check is
missing. Append-only is still an API rule. A trigger that blocked UPDATE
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
    FollowUp,
    RequestAssignee,
    RequestEvent,
    RequestEventType,
    RequestStatus,
    StudentRequest,
    User,
    UserSession,
)

SCHEMA_VERSION = 4
_V1_VERSION = 1
_V2_VERSION = 2
_V3_VERSION = 3
_EVENT_SNAPSHOT_SQL = (
    "id, request_id, event_type, previous_value, new_value, "
    "actor, actor_type, actor_user_id, created_at"
)


def _sql_string_list(values: tuple[str, ...]) -> str:
    return ", ".join("'" + value.replace("'", "''") + "'" for value in values)


def _sqlite_file(database_url: str) -> Path | None:
    if not database_url.startswith("sqlite:///") or ":memory:" in database_url:
        return None
    return Path(database_url.removeprefix("sqlite:///"))


def _column_names(connection: Connection, table: str) -> set[str]:
    if table not in {"requests", "request_events", "users", "sessions", "follow_ups"}:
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
            return version < _V3_VERSION
        columns = {row[1] for row in connection.execute("PRAGMA table_info(users)")}
        if (
            version >= _V3_VERSION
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


def _needs_v4_backup(path: Path) -> bool:
    """True when an on-disk database is not yet at schema version 4."""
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
        event_columns: set[str] = set()
        if "request_events" in tables:
            event_columns = {row[1] for row in connection.execute("PRAGMA table_info(request_events)")}
        if (
            version >= SCHEMA_VERSION
            and "follow_ups" in tables
            and "followup_id" in event_columns
        ):
            return False
        return True
    finally:
        connection.close()


def backup_pre_v4_sqlite_file(database_url: str) -> Path | None:
    """Copy a database that is not yet schema version 4.

    The copy is ``<stem>.d1c-premigration-<utc timestamp><suffix>``. A file
    that is already version 4, with ``follow_ups`` and
    ``request_events.followup_id``, is not copied. A second startup does not
    write another copy. The original is never deleted. Existing request rows,
    users, sessions, and activity rows stay in place.
    """
    path = _sqlite_file(database_url)
    if path is None or not _needs_v4_backup(path):
        return None
    return _backup_sqlite_file(path, "d1c-premigration")


def _apply_v1(connection: Connection) -> None:
    """Add C1 columns, create activity when missing, and backfill later.

    The backfill runs after version 2 has given ``request_events`` its final
    columns. See ``_backfill_created_events``.
    """
    tables = _table_names(connection)
    if "requests" not in tables:
        raise RuntimeError("requests table is missing; refusing to migrate")

    _ensure_follow_ups_table(connection)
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


def _ensure_follow_ups_table(connection: Connection) -> None:
    """Create ``follow_ups`` when it is missing. Rows are never backfilled."""
    if "requests" not in _table_names(connection):
        return
    FollowUp.__table__.create(connection, checkfirst=True)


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
    FollowUp.__table__.to_metadata(metadata)
    replacement = RequestEvent.__table__.to_metadata(metadata, name="request_events_v2")
    replacement.indexes.clear()
    connection.execute(text("DROP TABLE IF EXISTS request_events_v2"))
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


def _event_snapshot(connection: Connection, table: str) -> list[tuple[object, ...]]:
    if table not in {"request_events", "request_events_v4"}:
        raise ValueError(f"Unexpected event table: {table}")
    return list(
        connection.execute(
            text(f"SELECT {_EVENT_SNAPSHOT_SQL} FROM {table} ORDER BY id")
        ).fetchall()
    )


def _followup_links(connection: Connection, table: str) -> list[tuple[object, ...]]:
    if table not in {"request_events", "request_events_v4"}:
        raise ValueError(f"Unexpected event table: {table}")
    return list(
        connection.execute(
            text(f"SELECT id, followup_id FROM {table} ORDER BY id")
        ).fetchall()
    )


def _rebuild_request_events_for_followups(connection: Connection) -> None:
    """Expand the event-type check and add nullable ``followup_id``.

    SQLite cannot change a CHECK with ``ALTER TABLE``. The rebuild copies
    every existing event inside the caller's transaction, then checks the
    copied ids, timestamps, actors, and values before swapping the tables.
    Historical rows get a null ``followup_id``. A table that already has the
    column and the follow-up event types is left in place.
    """
    if "request_events" not in _table_names(connection):
        _ensure_follow_ups_table(connection)
        RequestEvent.__table__.create(connection)
        return
    columns = _column_names(connection, "request_events")
    table_sql = connection.execute(
        text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'request_events'")
    ).scalar_one()
    if "followup_id" in columns and "followup_created" in (table_sql or ""):
        return
    if "actor_type" not in columns or "actor_user_id" not in columns:
        raise RuntimeError(
            "Refusing to rebuild request_events for follow-ups because actor columns are missing"
        )

    _ensure_follow_ups_table(connection)
    old_rows = _event_snapshot(connection, "request_events")
    had_followup_id = "followup_id" in columns
    old_links = _followup_links(connection, "request_events") if had_followup_id else None
    followup_select = "followup_id" if had_followup_id else "NULL"
    metadata = MetaData()
    User.__table__.to_metadata(metadata)
    StudentRequest.__table__.to_metadata(metadata)
    FollowUp.__table__.to_metadata(metadata)
    replacement = RequestEvent.__table__.to_metadata(metadata, name="request_events_v4")
    replacement.indexes.clear()
    # A previous attempt that autocommitted this name must not block the rebuild.
    # The drop is inside the DDL transaction, so a later failure restores it.
    connection.execute(text("DROP TABLE IF EXISTS request_events_v4"))
    replacement.create(connection)
    connection.execute(
        text(
            f"""
            INSERT INTO request_events_v4 (
                id,
                request_id,
                event_type,
                previous_value,
                new_value,
                actor,
                actor_type,
                actor_user_id,
                created_at,
                followup_id
            )
            SELECT
                id,
                request_id,
                event_type,
                previous_value,
                new_value,
                actor,
                actor_type,
                actor_user_id,
                created_at,
                {followup_select}
            FROM request_events
            """
        )
    )
    copied_rows = _event_snapshot(connection, "request_events_v4")
    if copied_rows != old_rows:
        raise RuntimeError(
            "request_events rebuild did not preserve event ids, timestamps, actors, and values"
        )
    if had_followup_id:
        if _followup_links(connection, "request_events_v4") != old_links:
            raise RuntimeError("request_events rebuild did not preserve followup_id values")
    else:
        linked = connection.execute(
            text("SELECT COUNT(*) FROM request_events_v4 WHERE followup_id IS NOT NULL")
        ).scalar_one()
        if int(linked) != 0:
            raise RuntimeError("request_events rebuild invented a follow-up id")
    _check_integrity(connection)
    connection.execute(text("DROP TABLE request_events"))
    connection.execute(text("ALTER TABLE request_events_v4 RENAME TO request_events"))
    swapped = _event_snapshot(connection, "request_events")
    if swapped != old_rows:
        raise RuntimeError(
            f"request_events rebuild kept {len(swapped)} rows; expected {len(old_rows)}"
        )
    if had_followup_id and _followup_links(connection, "request_events") != old_links:
        raise RuntimeError("request_events rebuild lost followup_id values during rename")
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
            "CREATE INDEX IF NOT EXISTS ix_request_events_followup_id "
            "ON request_events (followup_id)"
        )
    )
    connection.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_requests_owner_user_id "
            "ON requests (owner_user_id)"
        )
    )
    if "follow_ups" in _table_names(connection):
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_follow_ups_request_id "
                "ON follow_ups (request_id)"
            )
        )
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_follow_ups_assigned_user_id "
                "ON follow_ups (assigned_user_id)"
            )
        )
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_follow_ups_status ON follow_ups (status)"
            )
        )
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_follow_ups_due_date ON follow_ups (due_date)"
            )
        )
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_follow_ups_assigned_status_due "
                "ON follow_ups (assigned_user_id, status, due_date)"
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


def _ensure_ddl_transaction(connection: Connection) -> None:
    """Open a SQLite transaction that includes DDL.

    With sqlite3's legacy transaction control, ``CREATE``, ``DROP``, and
    ``ALTER`` do not start a transaction. Each such statement commits on its
    own unless ``BEGIN`` is already open. A rebuild that failed after an
    autocommitted ``CREATE TABLE request_events_v4`` would leave that table
    behind, and a failure after an autocommitted ``DROP`` would destroy
    activity rows. ``BEGIN`` makes the copy, drop, and rename one transaction.
    ``PRAGMA foreign_keys`` is enabled on connect, before this begins.
    ``PRAGMA user_version`` is updated only after the rebuild, in the same
    transaction, so a rollback leaves the previous version in place.
    """
    raw = connection.connection.dbapi_connection
    if getattr(raw, "in_transaction", False):
        return
    connection.exec_driver_sql("BEGIN")


def apply_schema_migrations(connection: Connection) -> None:
    """Apply versions 1, 2, 3, and 4 inside the caller's transaction.

    Idempotent column and table checks make a second call a no-op aside from
    the created-event backfill, which still skips requests that already have
    a ``created`` row. ``user_version`` is raised toward 4 when it was lower.
    It is never lowered, including when it is already above 4. Version 3 does
    not write student ids or emails. Version 4 does not invent follow-ups.
    DDL runs inside an explicit ``BEGIN`` so a failure rolls the rebuild back.
    """
    _ensure_ddl_transaction(connection)
    current = _user_version(connection)
    _ensure_account_tables(connection)
    _apply_v1(connection)
    _add_owner_column(connection)
    _ensure_follow_ups_table(connection)
    _rebuild_request_events_if_needed(connection)
    _rebuild_request_events_for_followups(connection)
    _ensure_indexes(connection)
    _add_student_identity_columns(connection)
    _backfill_created_events(connection)
    if current < _V1_VERSION:
        _set_user_version(connection, _V1_VERSION)
        current = _V1_VERSION
    if current < _V2_VERSION:
        _set_user_version(connection, _V2_VERSION)
        current = _V2_VERSION
    if current < _V3_VERSION:
        _set_user_version(connection, _V3_VERSION)
        current = _V3_VERSION
    if current < SCHEMA_VERSION:
        _set_user_version(connection, SCHEMA_VERSION)
