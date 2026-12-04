"""Database initialization uses a temporary SQLite file, not the dev database."""

from pathlib import Path

from sqlalchemy import inspect, text

from app.config import BACKEND_ROOT, get_database_url
from app.database import check_database, get_db, init_db
from app.migrate import SCHEMA_VERSION


def test_default_database_url_is_under_backend(monkeypatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    url = get_database_url()
    expected = (BACKEND_ROOT / "data" / "auk_student_life.db").resolve().as_posix()
    assert url == "sqlite:///" + expected


def test_relative_sqlite_url_resolves_from_backend_root(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./data/custom.db")
    url = get_database_url()
    expected = (BACKEND_ROOT / "data" / "custom.db").resolve().as_posix()
    assert url == "sqlite:///" + expected


def test_init_db_creates_sqlite_file_and_requests_table(tmp_path, monkeypatch) -> None:
    db_file = tmp_path / "nested" / "auk.db"
    url = "sqlite:///" + db_file.resolve().as_posix()
    monkeypatch.setenv("DATABASE_URL", url)

    bound = init_db()

    assert db_file.is_file()
    assert db_file.read_bytes().startswith(b"SQLite format 3")
    assert set(inspect(bound).get_table_names()) == {
        "requests",
        "request_events",
        "users",
        "sessions",
        "follow_ups",
    }
    columns = {column["name"] for column in inspect(bound).get_columns("requests")}
    assert columns == {
        "id",
        "student_name",
        "student_id",
        "student_contact",
        "category",
        "subject",
        "description",
        "status",
        "assigned_to",
        "clarification_note",
        "owner_user_id",
        "created_at",
        "updated_at",
    }
    event_columns = {column["name"] for column in inspect(bound).get_columns("request_events")}
    assert {"actor", "actor_type", "actor_user_id", "followup_id"}.issubset(event_columns)
    with bound.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar_one() == 1
        assert connection.execute(text("PRAGMA user_version")).scalar_one() == SCHEMA_VERSION
        assert connection.execute(text("SELECT COUNT(*) FROM users")).scalar_one() == 0
    assert list(db_file.parent.glob("*.c1-premigration-*.db")) == []
    assert list(db_file.parent.glob("*.d1a-premigration-*.db")) == []
    assert list(db_file.parent.glob("*.d1b-premigration-*.db")) == []
    assert list(db_file.parent.glob("*.d1c-premigration-*.db")) == []


def test_init_db_is_idempotent(database_url: str) -> None:
    first = init_db(database_url)
    second = init_db(database_url)
    assert set(inspect(first).get_table_names()) == {
        "requests",
        "request_events",
        "users",
        "sessions",
        "follow_ups",
    }
    assert set(inspect(second).get_table_names()) == {
        "requests",
        "request_events",
        "users",
        "sessions",
        "follow_ups",
    }
    with second.connect() as connection:
        assert connection.execute(text("PRAGMA user_version")).scalar_one() == SCHEMA_VERSION


def test_get_db_yields_a_working_session(database_url: str) -> None:
    init_db(database_url)
    generator = get_db()
    session = next(generator)
    try:
        assert session.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        generator.close()


def test_init_db_keeps_existing_request_rows(database_url: str) -> None:
    from sqlalchemy.orm import Session

    from app import database
    from app.models import StudentRequest

    init_db(database_url)
    assert database.engine is not None
    with Session(database.engine) as session:
        session.add(
            StudentRequest(
                student_name="Fictional Student",
                student_id="00012345",
                student_contact="fictional.student@example.test",
                category="Other Requests",
                subject="Keep this row",
                description="A second init_db call must not delete this fictional row.",
            )
        )
        session.commit()

    init_db(database_url)
    assert database.engine is not None
    with Session(database.engine) as session:
        count = session.execute(text("SELECT COUNT(*) FROM requests")).scalar_one()
        stored_id = session.execute(text("SELECT student_id FROM requests")).scalar_one()

    assert count == 1
    assert stored_id == "00012345"


def test_check_database_reports_error_when_file_cannot_open(tmp_path) -> None:
    from sqlalchemy import create_engine

    from app import database

    blocked = tmp_path / "not-a-directory"
    blocked.write_text("not a directory", encoding="utf-8")
    bad_url = "sqlite:///" + (blocked / "auk.db").as_posix()
    database.engine = create_engine(bad_url)

    result = check_database()

    assert result["status"] == "error"
    assert result["dialect"] == "sqlite"
    assert result["detail"]
    assert Path(bad_url.removeprefix("sqlite:///")).exists() is False
