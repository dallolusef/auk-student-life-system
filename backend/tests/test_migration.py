"""Migrate a Phase B3 SQLite file without dropping its fictional rows."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from app.database import init_db
from app.migrate import SCHEMA_VERSION, apply_schema_migrations
from app.models import RequestCategory, RequestStatus

LEGACY_ROWS = (
    (
        1,
        "Fictional Student",
        "00012345",
        "fictional.student@example.test",
        "General Student Life Inquiries",
        "Question about a campus club fair",
        "Fictional inquiry stored before Phase C1. No real student is involved.",
        "New",
        "2026-01-15 08:30:00.000000",
        "2026-01-15 08:30:00.000000",
    ),
    (
        2,
        "Fictional Student Two",
        "00099999",
        "second.student@example.test",
        "Clubs & Organizations",
        "Club fair booth",
        "Second fictional row used to check that migration keeps every record.",
        "New",
        "2026-02-02 12:00:00.500000",
        "2026-02-02 13:15:00.500000",
    ),
)


def _legacy_ddl() -> str:
    categories = ", ".join("'" + item.value.replace("'", "''") + "'" for item in RequestCategory)
    statuses = ", ".join("'" + item.value.replace("'", "''") + "'" for item in RequestStatus)
    return f"""
        CREATE TABLE requests (
            id INTEGER NOT NULL,
            student_name VARCHAR(200) NOT NULL,
            student_id VARCHAR(32) NOT NULL,
            student_contact VARCHAR(254) NOT NULL,
            category VARCHAR(64) NOT NULL,
            subject VARCHAR(200) NOT NULL,
            description VARCHAR(4000) NOT NULL,
            status VARCHAR(40) NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT ck_requests_category CHECK (category IN ({categories})),
            CONSTRAINT ck_requests_status CHECK (status IN ({statuses})),
            CONSTRAINT ck_requests_student_name_nonempty CHECK (length(trim(student_name)) > 0),
            CONSTRAINT ck_requests_student_id_nonempty CHECK (length(trim(student_id)) > 0),
            CONSTRAINT ck_requests_student_contact_nonempty CHECK (length(trim(student_contact)) > 0),
            CONSTRAINT ck_requests_subject_nonempty CHECK (length(trim(subject)) > 0),
            CONSTRAINT ck_requests_description_nonempty CHECK (length(trim(description)) > 0)
        )
    """


def _write_legacy_database(path: Path) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.execute(_legacy_ddl())
        connection.executemany(
            """
            INSERT INTO requests (
                id, student_name, student_id, student_contact, category,
                subject, description, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            LEGACY_ROWS,
        )
        connection.execute("PRAGMA user_version = 0")
        connection.commit()
    finally:
        connection.close()


def _request_rows(path: Path) -> list[tuple[object, ...]]:
    connection = sqlite3.connect(path)
    try:
        return list(
            connection.execute(
                """
                SELECT id, student_name, student_id, student_contact, category,
                       subject, description, status, created_at, updated_at,
                       assigned_to, clarification_note
                FROM requests
                ORDER BY id
                """
            )
        )
    finally:
        connection.close()


def _column_names(path: Path, table: str) -> list[str]:
    connection = sqlite3.connect(path)
    try:
        return [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]
    finally:
        connection.close()


def _column_signature(path: Path, table: str) -> set[tuple[object, ...]]:
    """Name, type, not-null flag, and primary-key flag. Order is ignored."""
    connection = sqlite3.connect(path)
    try:
        return {
            (row[1], row[2], row[3], row[5])
            for row in connection.execute(f"PRAGMA table_info({table})")
        }
    finally:
        connection.close()


def _table_names(path: Path) -> set[str]:
    connection = sqlite3.connect(path)
    try:
        return {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
    finally:
        connection.close()


def _events(path: Path) -> list[tuple[object, ...]]:
    connection = sqlite3.connect(path)
    try:
        return list(
            connection.execute(
                """
                SELECT request_id, event_type, previous_value, new_value, actor, created_at
                FROM request_events
                ORDER BY created_at, id
                """
            )
        )
    finally:
        connection.close()


def test_init_db_migrates_a_b3_file_and_is_idempotent(tmp_path, monkeypatch) -> None:
    db_file = tmp_path / "b3.db"
    _write_legacy_database(db_file)
    url = "sqlite:///" + db_file.resolve().as_posix()
    monkeypatch.setenv("DATABASE_URL", url)

    init_db(url)

    backups = list(tmp_path.glob("b3.c1-premigration-*.db"))
    assert len(backups) == 1
    backup = backups[0]
    assert "assigned_to" not in _column_names(backup, "requests")
    assert "request_events" not in _table_names(backup)
    with sqlite3.connect(backup) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM requests").fetchone()[0] == 2

    migrated = _request_rows(db_file)
    assert len(migrated) == 2
    for original, stored in zip(LEGACY_ROWS, migrated, strict=True):
        assert stored[:10] == original
        assert stored[10] is None
        assert stored[11] is None

    assert _events(db_file) == [
        (1, "created", None, "New", "demo-system", "2026-01-15 08:30:00.000000"),
        (2, "created", None, "New", "demo-system", "2026-02-02 12:00:00.500000"),
    ]
    with sqlite3.connect(db_file) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
        assert connection.execute(
            "SELECT owner_user_id FROM requests ORDER BY id"
        ).fetchall() == [(None,), (None,)]
        assert connection.execute(
            "SELECT actor, actor_type, actor_user_id FROM request_events ORDER BY id"
        ).fetchall() == [
            ("demo-system", "system", None),
            ("demo-system", "system", None),
        ]
        table_sql = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'requests'"
        ).fetchone()[0]
        assert "ck_requests_status" in table_sql
        assert "ck_requests_student_name_nonempty" in table_sql
        assert "assigned_to" in table_sql
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = 'requests'"
            ).fetchone()[0]
            == 1
        )
    assert len(list(tmp_path.glob("b3.d1a-premigration-*.db"))) == 1

    init_db(url)
    assert len(list(tmp_path.glob("b3.c1-premigration-*.db"))) == 1
    assert len(list(tmp_path.glob("b3.d1a-premigration-*.db"))) == 1
    assert _request_rows(db_file) == migrated
    assert len(_events(db_file)) == 2
    with sqlite3.connect(db_file) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION

    with sqlite3.connect(db_file) as connection:
        connection.execute(
            """
            INSERT INTO requests (
                id, student_name, student_id, student_contact, category,
                subject, description, status, created_at, updated_at,
                assigned_to, clarification_note
            ) VALUES (
                3, 'Fictional Student Three', '00033333', 'third.student@example.test',
                'Other Requests', 'One more fictional row',
                'Inserted after the first migration to check a later backfill.',
                'New', '2026-03-03 09:00:00.000000', '2026-03-03 09:00:00.000000',
                NULL, NULL
            )
            """
        )
        connection.commit()

    init_db(url)
    assert len(list(tmp_path.glob("b3.c1-premigration-*.db"))) == 1
    third_events = [event for event in _events(db_file) if event[0] == 3]
    assert third_events == [
        (3, "created", None, "New", "demo-system", "2026-03-03 09:00:00.000000")
    ]
    assert len(_events(db_file)) == 3
    assert _request_rows(db_file)[:2] == list(migrated)

    with sqlite3.connect(db_file) as connection:
        try:
            connection.execute("UPDATE requests SET assigned_to = 'Not A Person' WHERE id = 1")
            connection.commit()
        except sqlite3.IntegrityError:
            connection.rollback()
        else:
            raise AssertionError("assigned_to CHECK did not reject an unknown name")
        try:
            connection.execute(
                "UPDATE requests SET clarification_note = ? WHERE id = 1",
                ("n" * 2001,),
            )
            connection.commit()
        except sqlite3.IntegrityError:
            connection.rollback()
        else:
            raise AssertionError("clarification_note CHECK did not reject 2001 characters")
        assert connection.execute("SELECT assigned_to FROM requests WHERE id = 1").fetchone()[0] is None


def test_migration_runner_creates_events_without_create_all(tmp_path) -> None:
    db_file = tmp_path / "runner.db"
    _write_legacy_database(db_file)
    url = "sqlite:///" + db_file.resolve().as_posix()
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            apply_schema_migrations(connection)
        with engine.begin() as connection:
            apply_schema_migrations(connection)
    finally:
        engine.dispose()

    assert "request_events" in _table_names(db_file)
    assert _column_names(db_file, "requests")[-3:] == [
        "assigned_to",
        "clarification_note",
        "owner_user_id",
    ]
    assert len(_events(db_file)) == 2
    with sqlite3.connect(db_file) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        index_names = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'request_events'"
            )
        }
    assert "ix_request_events_request_id" in index_names


def test_fresh_database_has_the_same_column_names_as_a_migrated_file(tmp_path, monkeypatch) -> None:
    fresh = tmp_path / "fresh.db"
    legacy = tmp_path / "legacy.db"
    _write_legacy_database(legacy)
    fresh_url = "sqlite:///" + fresh.resolve().as_posix()
    legacy_url = "sqlite:///" + legacy.resolve().as_posix()
    monkeypatch.setenv("DATABASE_URL", fresh_url)

    init_db(fresh_url)
    init_db(legacy_url)

    # ALTER TABLE appends columns, so physical order can differ from a fresh CREATE.
    assert _column_signature(fresh, "requests") == _column_signature(legacy, "requests")
    assert _column_names(fresh, "request_events") == _column_names(legacy, "request_events")
    with sqlite3.connect(fresh) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert connection.execute("SELECT 1").fetchone()[0] == 1
    assert list(tmp_path.glob("fresh.c1-premigration-*.db")) == []
    assert list(tmp_path.glob("fresh.d1a-premigration-*.db")) == []


# Schema captured from a fresh Phase C1 database (PRAGMA user_version = 1).
_V1_REQUESTS_SQL = """
CREATE TABLE requests (
    id INTEGER NOT NULL,
    student_name VARCHAR(200) NOT NULL,
    student_id VARCHAR(32) NOT NULL,
    student_contact VARCHAR(254) NOT NULL,
    category VARCHAR(64) NOT NULL,
    subject VARCHAR(200) NOT NULL,
    description VARCHAR(4000) NOT NULL,
    status VARCHAR(40) NOT NULL,
    assigned_to VARCHAR(32),
    clarification_note VARCHAR(2000),
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT ck_requests_category CHECK (category IN (
        'Clubs & Organizations', 'Student Employment', 'Allowances & Payments',
        'Student Activities & Events', 'General Student Life Inquiries', 'Other Requests'
    )),
    CONSTRAINT ck_requests_status CHECK (status IN (
        'New', 'Pending', 'In Progress', 'Awaiting Student Response', 'Resolved'
    )),
    CONSTRAINT ck_requests_student_name_nonempty CHECK (length(trim(student_name)) > 0),
    CONSTRAINT ck_requests_student_id_nonempty CHECK (length(trim(student_id)) > 0),
    CONSTRAINT ck_requests_student_contact_nonempty CHECK (length(trim(student_contact)) > 0),
    CONSTRAINT ck_requests_subject_nonempty CHECK (length(trim(subject)) > 0),
    CONSTRAINT ck_requests_description_nonempty CHECK (length(trim(description)) > 0),
    CONSTRAINT ck_requests_assigned_to CHECK (
        assigned_to IS NULL OR assigned_to IN (
            'Hessa', 'Fay', 'Zainah Zakarneh', 'Anas', 'Mohammed', 'Nouriah'
        )
    ),
    CONSTRAINT ck_requests_clarification_note_length CHECK (
        clarification_note IS NULL OR length(clarification_note) <= 2000
    )
)
"""

_V1_EVENTS_SQL = """
CREATE TABLE request_events (
    id INTEGER NOT NULL,
    request_id INTEGER NOT NULL,
    event_type VARCHAR(40) NOT NULL,
    previous_value VARCHAR(64),
    new_value VARCHAR(64),
    actor VARCHAR(32) NOT NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT ck_request_events_event_type CHECK (
        event_type IN ('created', 'assignment_changed', 'status_changed')
    ),
    CONSTRAINT ck_request_events_actor CHECK (actor = 'demo-system'),
    FOREIGN KEY(request_id) REFERENCES requests (id)
)
"""

_V1_REQUEST_ROW = (
    7,
    "Fictional Historical Student",
    "00077777",
    "historical.student@example.test",
    "Student Employment",
    "Fictional historical assignment",
    "Row written under schema version 1. No real student is involved.",
    "In Progress",
    "Fay",
    "Fictional historical note",
    "2026-04-04 10:00:00.000000",
    "2026-04-04 11:00:00.000000",
)


def _write_v1_database(path: Path) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.execute(_V1_REQUESTS_SQL)
        connection.execute(_V1_EVENTS_SQL)
        connection.execute(
            "CREATE INDEX ix_request_events_request_id ON request_events (request_id)"
        )
        connection.execute(
            """
            INSERT INTO requests (
                id, student_name, student_id, student_contact, category, subject,
                description, status, assigned_to, clarification_note, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            _V1_REQUEST_ROW,
        )
        connection.execute(
            """
            INSERT INTO request_events (
                id, request_id, event_type, previous_value, new_value, actor, created_at
            ) VALUES (3, 7, 'created', NULL, 'New', 'demo-system', '2026-04-04 10:00:00.000000')
            """
        )
        connection.execute(
            """
            INSERT INTO request_events (
                id, request_id, event_type, previous_value, new_value, actor, created_at
            ) VALUES (4, 7, 'assignment_changed', NULL, 'Fay', 'demo-system', '2026-04-04 11:00:00.000000')
            """
        )
        connection.execute("PRAGMA user_version = 1")
        connection.commit()
    finally:
        connection.close()


def test_v1_database_migrates_to_v2_without_losing_rows(tmp_path, monkeypatch) -> None:
    db_file = tmp_path / "v1.db"
    _write_v1_database(db_file)
    url = "sqlite:///" + db_file.resolve().as_posix()
    monkeypatch.setenv("DATABASE_URL", url)

    init_db(url)

    backups = list(tmp_path.glob("v1.d1a-premigration-*.db"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
        assert "owner_user_id" not in _column_names(backups[0], "requests")
        event_sql = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'request_events'"
        ).fetchone()[0]
        assert "actor = 'demo-system'" in event_sql
        assert connection.execute("SELECT COUNT(*) FROM requests").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM request_events").fetchone()[0] == 2

    with sqlite3.connect(db_file) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        stored = connection.execute(
            """
            SELECT id, student_name, student_id, status, assigned_to, clarification_note, owner_user_id
            FROM requests
            """
        ).fetchone()
        assert stored == (
            7,
            "Fictional Historical Student",
            "00077777",
            "In Progress",
            "Fay",
            "Fictional historical note",
            None,
        )
        events = connection.execute(
            """
            SELECT id, request_id, event_type, previous_value, new_value, actor,
                   actor_type, actor_user_id
            FROM request_events
            ORDER BY id
            """
        ).fetchall()
        assert events == [
            (3, 7, "created", None, "New", "demo-system", "system", None),
            (4, 7, "assignment_changed", None, "Fay", "demo-system", "system", None),
        ]
        assert connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        try:
            connection.execute(
                """
                INSERT INTO request_events (
                    request_id, event_type, previous_value, new_value, actor,
                    actor_type, actor_user_id, created_at
                ) VALUES (7, 'status_changed', 'In Progress', 'Resolved', 'not-a-user', 'user', NULL,
                          '2026-04-05 00:00:00')
                """
            )
            connection.commit()
        except sqlite3.IntegrityError:
            connection.rollback()
        else:
            raise AssertionError("user event without actor_user_id was accepted")
        assert connection.execute("SELECT COUNT(*) FROM request_events").fetchone()[0] == 2

    init_db(url)
    assert len(list(tmp_path.glob("v1.d1a-premigration-*.db"))) == 1
    with sqlite3.connect(db_file) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert connection.execute("SELECT COUNT(*) FROM requests").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM request_events").fetchone()[0] == 2
        connection.execute("PRAGMA user_version = 7")
        connection.commit()

    init_db(url)
    with sqlite3.connect(db_file) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 7
        assert connection.execute("SELECT assigned_to FROM requests").fetchone()[0] == "Fay"

    fresh = tmp_path / "fresh-compare.db"
    init_db("sqlite:///" + fresh.resolve().as_posix())
    assert _column_signature(fresh, "request_events") == _column_signature(db_file, "request_events")
    assert _column_signature(fresh, "users") == _column_signature(db_file, "users")
    assert _column_signature(fresh, "sessions") == _column_signature(db_file, "sessions")


def test_migration_runner_upgrades_v1_without_create_all(tmp_path) -> None:
    db_file = tmp_path / "runner-v1.db"
    _write_v1_database(db_file)
    url = "sqlite:///" + db_file.resolve().as_posix()
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            apply_schema_migrations(connection)
        with engine.begin() as connection:
            apply_schema_migrations(connection)
            version = connection.execute(text("PRAGMA user_version")).scalar_one()
    finally:
        engine.dispose()

    assert int(version) == SCHEMA_VERSION
    with sqlite3.connect(db_file) as connection:
        assert connection.execute("SELECT COUNT(*) FROM requests").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM request_events").fetchone()[0] == 2
        assert "users" in {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert connection.execute(
            "SELECT actor FROM request_events ORDER BY id"
        ).fetchall() == [("demo-system",), ("demo-system",)]


def test_schema_version_constants_keep_v3_separate_from_latest() -> None:
    from app.migrate import _V3_VERSION

    assert _V3_VERSION == 3
    assert SCHEMA_VERSION == 4
    assert SCHEMA_VERSION > _V3_VERSION


_V3_EVENTS = (
    (
        11,
        2,
        "created",
        None,
        "New",
        "demo-system",
        "system",
        None,
        "2026-05-01 08:30:00.000000",
    ),
    (
        12,
        2,
        "status_changed",
        "New",
        "Pending",
        "hessa.demo",
        "user",
        1,
        "2026-05-01 09:45:00.250000",
    ),
)


def _write_v3_database(path: Path) -> None:
    """A schema-version-3 file with one user, one session, one request, two events."""
    connection = sqlite3.connect(path)
    try:
        connection.executescript(
            """
            PRAGMA user_version = 3;
            CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                username VARCHAR(32) NOT NULL,
                display_name VARCHAR(200) NOT NULL,
                role VARCHAR(32) NOT NULL,
                password_hash VARCHAR(512) NOT NULL,
                is_active BOOLEAN NOT NULL,
                created_at DATETIME NOT NULL,
                staff_label VARCHAR(32),
                student_id VARCHAR(32),
                student_email VARCHAR(254)
            );
            INSERT INTO users (
                id, username, display_name, role, password_hash, is_active, created_at,
                staff_label, student_id, student_email
            ) VALUES (
                1, 'hessa.demo', 'Hessa Demo', 'staff', 'hash', 1,
                '2026-04-01 00:00:00', 'Hessa', NULL, NULL
            );
            CREATE TABLE sessions (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                token_hash VARCHAR(64) NOT NULL,
                csrf_token VARCHAR(128) NOT NULL,
                created_at DATETIME NOT NULL,
                expires_at DATETIME NOT NULL,
                last_seen_at DATETIME NOT NULL,
                revoked_at DATETIME
            );
            INSERT INTO sessions (
                id, user_id, token_hash, csrf_token, created_at, expires_at, last_seen_at, revoked_at
            ) VALUES (
                4, 1, 'abc123', 'csrf-demo', '2026-05-01 08:00:00', '2026-05-01 16:00:00',
                '2026-05-01 08:00:00', NULL
            );
            CREATE TABLE requests (
                id INTEGER PRIMARY KEY,
                student_name VARCHAR(200) NOT NULL,
                student_id VARCHAR(32) NOT NULL,
                student_contact VARCHAR(254) NOT NULL,
                category VARCHAR(64) NOT NULL,
                subject VARCHAR(200) NOT NULL,
                description VARCHAR(4000) NOT NULL,
                status VARCHAR(40) NOT NULL,
                assigned_to VARCHAR(32),
                clarification_note VARCHAR(2000),
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL,
                owner_user_id INTEGER
            );
            INSERT INTO requests (
                id, student_name, student_id, student_contact, category, subject, description,
                status, assigned_to, clarification_note, created_at, updated_at, owner_user_id
            ) VALUES (
                2, 'Fictional Student', '00012345', 'fictional.student@example.test',
                'Other Requests', 'Historical subject', 'Historical description that must stay.',
                'Pending', 'Hessa', 'Historical staff note',
                '2026-05-01 08:30:00.000000', '2026-05-01 09:45:00.250000', NULL
            );
            CREATE TABLE request_events (
                id INTEGER PRIMARY KEY,
                request_id INTEGER NOT NULL,
                event_type VARCHAR(40) NOT NULL,
                previous_value VARCHAR(64),
                new_value VARCHAR(64),
                actor VARCHAR(32) NOT NULL,
                created_at DATETIME NOT NULL,
                actor_type VARCHAR(16) NOT NULL,
                actor_user_id INTEGER,
                CONSTRAINT ck_request_events_event_type CHECK (
                    event_type IN ('created', 'assignment_changed', 'status_changed')
                ),
                FOREIGN KEY(request_id) REFERENCES requests (id),
                FOREIGN KEY(actor_user_id) REFERENCES users (id)
            );
            CREATE INDEX ix_request_events_request_id ON request_events (request_id);
            CREATE INDEX ix_request_events_actor_user_id ON request_events (actor_user_id);
            """
        )
        connection.executemany(
            """
            INSERT INTO request_events (
                id, request_id, event_type, previous_value, new_value, actor,
                actor_type, actor_user_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            _V3_EVENTS,
        )
        connection.commit()
    finally:
        connection.close()


def _snapshot(path: Path, sql: str) -> list[tuple[object, ...]]:
    connection = sqlite3.connect(path)
    try:
        return list(connection.execute(sql))
    finally:
        connection.close()


def test_version_3_database_migrates_to_version_4_without_losing_rows(tmp_path, monkeypatch) -> None:
    db_file = tmp_path / "version3.db"
    _write_v3_database(db_file)
    requests_before = _snapshot(
        db_file,
        """
        SELECT id, student_name, student_id, student_contact, category, subject, description,
               status, assigned_to, clarification_note, created_at, updated_at, owner_user_id
        FROM requests ORDER BY id
        """,
    )
    users_before = _snapshot(
        db_file,
        """
        SELECT id, username, display_name, role, password_hash, is_active, created_at,
               staff_label, student_id, student_email
        FROM users ORDER BY id
        """,
    )
    sessions_before = _snapshot(
        db_file,
        """
        SELECT id, user_id, token_hash, csrf_token, created_at, expires_at, last_seen_at, revoked_at
        FROM sessions ORDER BY id
        """,
    )
    url = "sqlite:///" + db_file.resolve().as_posix()
    monkeypatch.setenv("DATABASE_URL", url)

    init_db(url)

    backups = list(tmp_path.glob("version3.d1c-premigration-*.db"))
    assert len(backups) == 1
    backup = backups[0]
    with sqlite3.connect(backup) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 3
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("SELECT COUNT(*) FROM requests").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM request_events").fetchone()[0] == 2
        assert list(
            connection.execute(
                """
                SELECT id, request_id, event_type, previous_value, new_value, actor,
                       actor_type, actor_user_id, created_at
                FROM request_events ORDER BY id
                """
            )
        ) == list(_V3_EVENTS)
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert "follow_ups" not in tables
        try:
            connection.execute(
                """
                INSERT INTO request_events (
                    request_id, event_type, previous_value, new_value, actor, created_at,
                    actor_type, actor_user_id
                ) VALUES (2, 'followup_created', NULL, 'Pending', 'demo-system',
                          '2026-05-02 00:00:00', 'system', NULL)
                """
            )
        except sqlite3.IntegrityError:
            connection.rollback()
        else:
            raise AssertionError("version 3 event check accepted a follow-up event")

    with sqlite3.connect(db_file) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert list(
            connection.execute(
                """
                SELECT id, student_name, student_id, student_contact, category, subject,
                       description, status, assigned_to, clarification_note, created_at,
                       updated_at, owner_user_id
                FROM requests ORDER BY id
                """
            )
        ) == requests_before
        assert list(
            connection.execute(
                """
                SELECT id, username, display_name, role, password_hash, is_active, created_at,
                       staff_label, student_id, student_email
                FROM users ORDER BY id
                """
            )
        ) == users_before
        assert list(
            connection.execute(
                """
                SELECT id, user_id, token_hash, csrf_token, created_at, expires_at,
                       last_seen_at, revoked_at
                FROM sessions ORDER BY id
                """
            )
        ) == sessions_before
        assert list(
            connection.execute(
                """
                SELECT id, request_id, event_type, previous_value, new_value, actor,
                       actor_type, actor_user_id, created_at
                FROM request_events ORDER BY id
                """
            )
        ) == list(_V3_EVENTS)
        assert connection.execute(
            "SELECT followup_id FROM request_events ORDER BY id"
        ).fetchall() == [(None,), (None,)]
        event_sql = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'request_events'"
        ).fetchone()[0]
        assert "followup_created" in event_sql
        assert "followup_id" in event_sql
        index_names = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'request_events'"
            )
        }
        assert "ix_request_events_request_id" in index_names
        assert "ix_request_events_actor_user_id" in index_names
        assert "ix_request_events_followup_id" in index_names
        connection.execute(
            """
            INSERT INTO request_events (
                request_id, event_type, previous_value, new_value, actor, actor_type,
                actor_user_id, created_at, followup_id
            ) VALUES (
                2, 'followup_created', NULL, 'Pending', 'demo-system', 'system', NULL,
                '2026-05-02 00:00:00', NULL
            )
            """
        )
        connection.rollback()
        assert connection.execute("SELECT COUNT(*) FROM request_events").fetchone()[0] == 2
        assert connection.execute("SELECT COUNT(*) FROM follow_ups").fetchone()[0] == 0

    init_db(url)
    assert len(list(tmp_path.glob("version3.d1c-premigration-*.db"))) == 1
    with sqlite3.connect(db_file) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert connection.execute("SELECT COUNT(*) FROM request_events").fetchone()[0] == 2
        connection.execute("PRAGMA user_version = 8")
        connection.commit()

    init_db(url)
    with sqlite3.connect(db_file) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 8
        assert connection.execute("SELECT description FROM requests").fetchone()[0] == (
            "Historical description that must stay."
        )
        assert connection.execute("SELECT COUNT(*) FROM request_events").fetchone()[0] == 2

    fresh = tmp_path / "fresh-v4.db"
    fresh_url = "sqlite:///" + fresh.resolve().as_posix()
    init_db(fresh_url)
    assert list(tmp_path.glob("fresh-v4.d1c-premigration-*.db")) == []
    assert _column_names(fresh, "request_events") == _column_names(db_file, "request_events")
    assert _column_signature(fresh, "follow_ups") == _column_signature(db_file, "follow_ups")
    with sqlite3.connect(fresh) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def _event_schema(path: Path) -> tuple[object, ...]:
    connection = sqlite3.connect(path)
    try:
        sql = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'request_events'"
        ).fetchone()[0]
        rows = list(
            connection.execute(
                """
                SELECT id, request_id, event_type, previous_value, new_value, actor,
                       actor_type, actor_user_id, created_at
                FROM request_events ORDER BY id
                """
            )
        )
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        return version, sql, rows, tables
    finally:
        connection.close()


def test_v4_rebuild_failure_preserves_activity_and_version(tmp_path, monkeypatch) -> None:
    db_file = tmp_path / "rollback.db"
    _write_v3_database(db_file)
    before = _event_schema(db_file)
    url = "sqlite:///" + db_file.resolve().as_posix()
    engine = create_engine(url)
    import app.migrate as migrate_module

    real = migrate_module._rebuild_request_events_for_followups

    def fail_after_rebuild(connection) -> None:
        real(connection)
        raise RuntimeError("injected failure after follow-up rebuild")

    monkeypatch.setattr(
        migrate_module,
        "_rebuild_request_events_for_followups",
        fail_after_rebuild,
    )
    with pytest.raises(RuntimeError, match="injected failure after follow-up rebuild"):
        with engine.begin() as connection:
            apply_schema_migrations(connection)
    engine.dispose()

    version, sql, rows, tables = _event_schema(db_file)
    assert version == before[0] == 3
    assert sql == before[1]
    assert "followup_created" not in sql
    assert "followup_id" not in sql
    assert rows == before[2] == list(_V3_EVENTS)
    assert "request_events_v4" not in tables
    assert "follow_ups" not in tables
    with sqlite3.connect(db_file) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

    monkeypatch.undo()
    init_db(url)
    with sqlite3.connect(db_file) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert list(
            connection.execute(
                """
                SELECT id, request_id, event_type, actor, actor_type, actor_user_id, created_at
                FROM request_events ORDER BY id
                """
            )
        ) == [(row[0], row[1], row[2], row[5], row[6], row[7], row[8]) for row in _V3_EVENTS]
        assert connection.execute(
            "SELECT followup_id FROM request_events ORDER BY id"
        ).fetchall() == [(None,), (None,)]
        assert "request_events_v4" not in {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }


def test_v4_rebuild_preserves_existing_followup_ids(tmp_path, monkeypatch) -> None:
    """A table that already has followup_id but the old event check keeps those ids."""
    db_file = tmp_path / "partial.db"
    connection = sqlite3.connect(db_file)
    connection.executescript(
        """
        PRAGMA user_version = 3;
        CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            username VARCHAR(32) NOT NULL,
            display_name VARCHAR(200) NOT NULL,
            role VARCHAR(32) NOT NULL,
            password_hash VARCHAR(512) NOT NULL,
            is_active BOOLEAN NOT NULL,
            created_at DATETIME NOT NULL,
            staff_label VARCHAR(32),
            student_id VARCHAR(32),
            student_email VARCHAR(254)
        );
        INSERT INTO users (
            id, username, display_name, role, password_hash, is_active, created_at, staff_label
        ) VALUES (
            1, 'hessa.demo', 'Hessa Demo', 'staff', 'hash', 1, '2026-04-01 00:00:00', 'Hessa'
        );
        CREATE TABLE requests (
            id INTEGER PRIMARY KEY,
            student_name VARCHAR(200) NOT NULL,
            student_id VARCHAR(32) NOT NULL,
            student_contact VARCHAR(254) NOT NULL,
            category VARCHAR(64) NOT NULL,
            subject VARCHAR(200) NOT NULL,
            description VARCHAR(4000) NOT NULL,
            status VARCHAR(40) NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        );
        INSERT INTO requests (
            id, student_name, student_id, student_contact, category, subject, description,
            status, created_at, updated_at
        ) VALUES (
            2, 'Fictional Student', '00012345', 'fictional.student@example.test',
            'Other Requests', 'Historical subject', 'Historical description that must stay.',
            'Pending', '2026-05-01 08:30:00', '2026-05-01 08:30:00'
        );
        CREATE TABLE follow_ups (
            id INTEGER PRIMARY KEY,
            request_id INTEGER NOT NULL,
            assigned_user_id INTEGER NOT NULL,
            description TEXT NOT NULL,
            due_date DATE NOT NULL,
            status VARCHAR(16) NOT NULL,
            created_by_user_id INTEGER NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            completed_at DATETIME,
            completed_by_user_id INTEGER,
            completion_note TEXT
        );
        INSERT INTO follow_ups (
            id, request_id, assigned_user_id, description, due_date, status,
            created_by_user_id, created_at, updated_at
        ) VALUES (
            5, 2, 1, 'Fictional follow-up already linked', '2026-06-16', 'Pending',
            1, '2026-05-01 08:30:00', '2026-05-01 08:30:00'
        );
        CREATE TABLE request_events (
            id INTEGER PRIMARY KEY,
            request_id INTEGER NOT NULL,
            event_type VARCHAR(40) NOT NULL,
            previous_value VARCHAR(64),
            new_value VARCHAR(64),
            actor VARCHAR(32) NOT NULL,
            created_at DATETIME NOT NULL,
            actor_type VARCHAR(16) NOT NULL,
            actor_user_id INTEGER,
            followup_id INTEGER,
            CONSTRAINT ck_request_events_event_type CHECK (
                event_type IN ('created', 'assignment_changed', 'status_changed')
            ),
            FOREIGN KEY(request_id) REFERENCES requests (id)
        );
        INSERT INTO request_events (
            id, request_id, event_type, previous_value, new_value, actor, created_at,
            actor_type, actor_user_id, followup_id
        ) VALUES
            (11, 2, 'created', NULL, 'New', 'demo-system', '2026-05-01 08:30:00.000000',
             'system', NULL, NULL),
            (12, 2, 'created', NULL, 'New', 'demo-system', '2026-05-01 09:00:00.000000',
             'system', NULL, 5);
        """
    )
    connection.commit()
    connection.close()
    url = "sqlite:///" + db_file.resolve().as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    init_db(url)
    with sqlite3.connect(db_file) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute(
            "SELECT id, followup_id, event_type, created_at FROM request_events ORDER BY id"
        ).fetchall() == [
            (11, None, "created", "2026-05-01 08:30:00.000000"),
            (12, 5, "created", "2026-05-01 09:00:00.000000"),
        ]
        event_sql = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'request_events'"
        ).fetchone()[0]
        assert "followup_created" in event_sql
        assert connection.execute(
            "SELECT description FROM requests WHERE id = 2"
        ).fetchone()[0] == "Historical description that must stay."
    init_db(url)
    with sqlite3.connect(db_file) as connection:
        assert connection.execute(
            "SELECT id, followup_id FROM request_events ORDER BY id"
        ).fetchall() == [(11, None), (12, 5)]
