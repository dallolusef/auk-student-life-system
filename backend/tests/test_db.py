"""Database initialization uses a temporary SQLite file, not the dev database."""

from pathlib import Path

from sqlalchemy import inspect, text

from app.config import BACKEND_ROOT, get_database_url
from app.database import check_database, get_db, init_db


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


def test_init_db_creates_sqlite_file_without_tables(tmp_path, monkeypatch) -> None:
    db_file = tmp_path / "nested" / "auk.db"
    url = "sqlite:///" + db_file.resolve().as_posix()
    monkeypatch.setenv("DATABASE_URL", url)

    bound = init_db()

    assert db_file.is_file()
    assert db_file.read_bytes().startswith(b"SQLite format 3")
    assert inspect(bound).get_table_names() == []
    with bound.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar_one() == 1


def test_init_db_is_idempotent(database_url: str) -> None:
    first = init_db(database_url)
    second = init_db(database_url)
    assert inspect(first).get_table_names() == []
    assert inspect(second).get_table_names() == []


def test_get_db_yields_a_working_session(database_url: str) -> None:
    init_db(database_url)
    generator = get_db()
    session = next(generator)
    try:
        assert session.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        generator.close()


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
