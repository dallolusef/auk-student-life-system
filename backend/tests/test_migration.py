"""Migrate a Phase B3 SQLite file without dropping its fictional rows."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlalchemy import create_engine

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

    init_db(url)
    assert len(list(tmp_path.glob("b3.c1-premigration-*.db"))) == 1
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
    assert _column_names(db_file, "requests")[-2:] == ["assigned_to", "clarification_note"]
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
