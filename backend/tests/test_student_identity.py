"""Student identity is taken from the account, not from the create body."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import database
from app.database import init_db
from app.migrate import SCHEMA_VERSION
from app.models import StudentRequest, User, apply_account_identity, utc_now
from app.passwords import hash_password
from tests.test_auth import PASSWORD, REQUEST_BODY, _add_user, _caller, _open_client, _run


@pytest.fixture(autouse=True)
def _isolated_database(database_url: str) -> Iterator[str]:
    yield database_url


STUDENT_BODY = {
    "category": "General Student Life Inquiries",
    "subject": "Fictional question from the signed-in student",
    "description": "Fictional inquiry used only by the automated test suite.",
}


def _request_count() -> int:
    assert database.engine is not None
    with Session(database.engine) as session:
        return int(session.scalar(select(func.count()).select_from(StudentRequest)) or 0)


def test_student_identity_comes_from_the_account_and_client_fields_are_rejected() -> None:
    async def _scenario() -> None:
        _add_user(
            username="layla.student.demo",
            role="student",
            display_name="Layla Demo Student",
            student_id="DEMO-2026-001",
            student_email=" Layla.Demo@Example.com ",
        )
        _add_user(
            username="hessa.demo",
            role="staff",
            display_name="Hessa Demo",
            staff_label="Hessa",
        )
        _add_user(
            username="samira.employee.demo",
            role="student_employee",
            display_name="Samira Demo (Student Employee)",
        )
        client = await _open_client()
        try:
            layla = await _caller(client, "layla.student.demo", "student")
            staff = await _caller(client, "hessa.demo", "staff")
            employee = await _caller(client, "samira.employee.demo", "student_employee")
            login = await client.post(
                "/api/auth/login",
                json={"username": "layla.student.demo", "password": PASSWORD},
            )
            assert login.status_code == 200
            assert login.json()["student_id"] == "DEMO-2026-001"
            assert login.json()["student_email"] == "layla.demo@example.com"
            assert "student_id" not in (await staff.request("GET", "/api/auth/me")).json()

            before = _request_count()
            for extra in (
                {"student_name": "dina Demo"},
                {"student_id": "DEMO-2026-009"},
                {"student_contact": "dina.demo@example.com"},
            ):
                rejected = await layla.request(
                    "POST",
                    "/api/requests",
                    json={**STUDENT_BODY, **extra},
                )
                assert rejected.status_code == 422
                assert _request_count() == before

            created = await layla.request("POST", "/api/requests", json=STUDENT_BODY)
            assert created.status_code == 201
            body = created.json()
            assert body["student_name"] == "Layla Demo Student"
            assert body["student_id"] == "DEMO-2026-001"
            assert body["student_contact"] == "layla.demo@example.com"
            assert "assigned_to" not in body
            assert "clarification_note" not in body
            request_id = int(body["id"])
            assert database.engine is not None
            with database.engine.connect() as connection:
                owner = connection.execute(
                    text("SELECT owner_user_id, student_name FROM requests WHERE id = :request_id"),
                    {"request_id": request_id},
                ).one()
            assert owner == (layla.user_id, "Layla Demo Student")

            historical = await staff.request(
                "POST",
                "/api/requests",
                json={**REQUEST_BODY, "student_name": "Fictional Intake Student"},
            )
            assert historical.status_code == 201
            assert historical.json()["student_name"] == "Fictional Intake Student"
            assert historical.json()["owner_user_id"] is None
            intake_id = int(historical.json()["id"])

            assert (await layla.request("GET", f"/api/requests/{request_id}")).status_code == 200
            assert (await layla.request("GET", f"/api/requests/{intake_id}")).status_code == 404
            assert (await staff.request("GET", f"/api/requests/{request_id}")).status_code == 200
            assert (await employee.request("POST", "/api/requests", json=STUDENT_BODY)).status_code == 403
        finally:
            await client.aclose()

    _run(_scenario)


def test_student_without_identity_cannot_create() -> None:
    async def _scenario() -> None:
        _add_user(username="layla.student.demo", role="student", display_name="Layla Demo Student")
        client = await _open_client()
        try:
            layla = await _caller(client, "layla.student.demo", "student")
            before = _request_count()
            rejected = await layla.request("POST", "/api/requests", json=STUDENT_BODY)
            assert rejected.status_code == 409
            assert rejected.json()["detail"] == (
                "Your account has no registered student identity. Contact Student Life."
            )
            assert _request_count() == before
            me = await layla.request("GET", "/api/auth/me")
            assert me.json()["student_id"] is None
            assert me.json()["student_email"] is None
        finally:
            await client.aclose()

    _run(_scenario)


def test_non_student_cannot_store_student_identity() -> None:
    init_db()
    assert database.engine is not None
    with Session(database.engine) as session:
        session.add(
            User(
                username="hessa.demo",
                display_name="Hessa Demo",
                role="staff",
                staff_label="Hessa",
                student_id="DEMO-2026-001",
                student_email="hessa.demo@example.com",
                password_hash=hash_password(PASSWORD),
                is_active=True,
                created_at=utc_now(),
            )
        )
        with pytest.raises(ValueError, match="Only a student account"):
            session.commit()


def test_student_identity_is_unique() -> None:
    init_db()
    assert database.engine is not None
    with Session(database.engine) as session:
        session.add(
            User(
                username="layla.student.demo",
                display_name="Layla Demo Student",
                role="student",
                student_id="DEMO-2026-001",
                student_email="layla.demo@example.com",
                password_hash=hash_password(PASSWORD),
                is_active=True,
                created_at=utc_now(),
            )
        )
        session.commit()
        session.add(
            User(
                username="omar.student.demo",
                display_name="Omar Demo Student",
                role="student",
                student_id="DEMO-2026-001",
                student_email="omar.demo@example.com",
                password_hash=hash_password(PASSWORD),
                is_active=True,
                created_at=utc_now(),
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()


def test_partial_student_identity_is_rejected() -> None:
    user = User(
        username="layla.student.demo",
        display_name="Layla Demo Student",
        role="student",
        student_id="DEMO-2026-001",
        student_email=None,
        password_hash="hash",
        is_active=True,
        created_at=utc_now(),
    )
    with pytest.raises(ValueError, match="both"):
        apply_account_identity(user)


def test_fresh_database_is_version_3_with_nullable_identity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "fresh.db"
    monkeypatch.setenv("DATABASE_URL", "sqlite:///" + path.resolve().as_posix())
    database.engine = None
    init_db()
    assert database.engine is not None
    with database.engine.connect() as connection:
        assert connection.execute(text("PRAGMA user_version")).scalar_one() == SCHEMA_VERSION
        columns = {row[1] for row in connection.execute(text("PRAGMA table_info(users)"))}
    assert "student_id" in columns
    assert "student_email" in columns
    assert list(path.parent.glob("*.d1b-premigration-*.db")) == []


def test_version_2_database_gains_identity_columns_without_rewriting_rows(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "version2.db"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        PRAGMA user_version = 2;
        CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            username VARCHAR(32) NOT NULL,
            display_name VARCHAR(200) NOT NULL,
            role VARCHAR(32) NOT NULL,
            password_hash VARCHAR(512) NOT NULL,
            is_active BOOLEAN NOT NULL,
            created_at DATETIME NOT NULL,
            staff_label VARCHAR(32)
        );
        INSERT INTO users (
            id, username, display_name, role, password_hash, is_active, created_at, staff_label
        ) VALUES (
            1, 'layla.student.demo', 'Layla Demo Student', 'student', 'hash', 1,
            '2026-01-15 08:30:00', NULL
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
            2, 'dina Demo', '00099999', 'dina.demo@example.com', 'Other Requests',
            'Impersonated subject', 'Historical row that must stay as stored.',
            'New', NULL, NULL, '2026-01-15 08:30:00', '2026-01-15 08:30:00', NULL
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
            FOREIGN KEY(request_id) REFERENCES requests (id)
        );
        INSERT INTO request_events (
            id, request_id, event_type, previous_value, new_value, actor, created_at,
            actor_type, actor_user_id
        ) VALUES (
            1, 2, 'created', NULL, 'New', 'demo-system', '2026-01-15 08:30:00', 'system', NULL
        );
        """
    )
    connection.commit()
    connection.close()

    url = "sqlite:///" + path.resolve().as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    database.engine = None
    init_db()
    assert database.engine is not None
    with database.engine.connect() as connection:
        assert connection.execute(text("PRAGMA user_version")).scalar_one() == SCHEMA_VERSION
        row = connection.execute(
            text(
                "SELECT student_name, student_id, student_contact, owner_user_id "
                "FROM requests WHERE id = 2"
            )
        ).one()
        account = connection.execute(
            text("SELECT student_id, student_email, display_name FROM users WHERE id = 1")
        ).one()
        event_count = connection.execute(text("SELECT COUNT(*) FROM request_events")).scalar_one()
    assert row == ("dina Demo", "00099999", "dina.demo@example.com", None)
    assert account == (None, None, "Layla Demo Student")
    assert event_count == 1
    init_db()
    assert len(list(path.parent.glob("*.d1b-premigration-*.db"))) == 1


def test_version_1_database_reaches_version_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "version1.db"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        PRAGMA user_version = 1;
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
            updated_at DATETIME NOT NULL,
            assigned_to VARCHAR(32),
            clarification_note VARCHAR(2000)
        );
        INSERT INTO requests (
            id, student_name, student_id, student_contact, category, subject, description,
            status, created_at, updated_at, assigned_to, clarification_note
        ) VALUES (
            1, 'Fictional Student', '00012345', 'fictional.student@example.test',
            'Other Requests', 'Old subject', 'Old description', 'New',
            '2026-01-15 08:30:00', '2026-01-15 08:30:00', 'Fay', NULL
        );
        CREATE TABLE request_events (
            id INTEGER PRIMARY KEY,
            request_id INTEGER NOT NULL,
            event_type VARCHAR(40) NOT NULL,
            previous_value VARCHAR(64),
            new_value VARCHAR(64),
            actor VARCHAR(32) NOT NULL,
            created_at DATETIME NOT NULL,
            CHECK (actor = 'demo-system'),
            FOREIGN KEY(request_id) REFERENCES requests (id)
        );
        INSERT INTO request_events (
            id, request_id, event_type, previous_value, new_value, actor, created_at
        ) VALUES (
            1, 1, 'created', NULL, 'New', 'demo-system', '2026-01-15 08:30:00'
        );
        """
    )
    connection.commit()
    connection.close()
    monkeypatch.setenv("DATABASE_URL", "sqlite:///" + path.resolve().as_posix())
    database.engine = None
    init_db()
    assert database.engine is not None
    with database.engine.connect() as connection:
        assert connection.execute(text("PRAGMA user_version")).scalar_one() == SCHEMA_VERSION
        columns = {row[1] for row in connection.execute(text("PRAGMA table_info(users)"))}
        request = connection.execute(
            text("SELECT student_name, assigned_to FROM requests WHERE id = 1")
        ).one()
        actor = connection.execute(text("SELECT actor FROM request_events WHERE id = 1")).scalar_one()
    assert {"student_id", "student_email"} <= columns
    assert request == ("Fictional Student", "Fay")
    assert actor == "demo-system"
