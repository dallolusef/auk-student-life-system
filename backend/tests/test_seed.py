"""Demo-account command tests. Passwords are generated in the test process."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import database
from app.database import init_db
from app.models import User, utc_now
from app.passwords import hash_password, verify_password
from app.seed_demo_accounts import DEMO_ACCOUNTS, main


@pytest.fixture(autouse=True)
def _isolated_database(database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.delenv("AUK_DEMO_PASSWORD", raising=False)
    monkeypatch.delenv("AUK_PRODUCTION", raising=False)
    monkeypatch.delenv("AUK_ENV", raising=False)
    yield database_url


def test_seed_is_idempotent_and_prints_a_generated_password_once(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    first = capsys.readouterr()
    assert "LOCAL-DEVELOPMENT-ONLY" in first.out
    assert "shown once" in first.out
    password = first.out.strip().splitlines()[-1]
    assert password
    assert "AUK_DEMO_PASSWORD" not in password

    assert database.engine is not None
    with Session(database.engine) as session:
        users = session.scalars(select(User).order_by(User.username)).all()
        hashes = {user.username: user.password_hash for user in users}
    assert {user.username for user in users} == {account["username"] for account in DEMO_ACCOUNTS}
    assert sum(user.role == "staff" for user in users) == 6
    assert sum(user.role == "student_employee" for user in users) == 1
    assert sum(user.role == "student" for user in users) == 2
    labels = {user.staff_label for user in users if user.role == "staff"}
    assert labels == {"Hessa", "Fay", "Zainah Zakarneh", "Anas", "Mohammed", "Nouriah"}
    assert all(user.staff_label is None for user in users if user.role != "staff")
    assert all(verify_password(hashes[user.username], password) for user in users)
    assert all("Demo" in user.display_name for user in users)
    layla = next(user for user in users if user.username == "layla.student.demo")
    omar = next(user for user in users if user.username == "omar.student.demo")
    assert layla.student_id == "DEMO-2026-001"
    assert layla.student_email == "layla.demo@example.com"
    assert omar.student_id == "DEMO-2026-002"
    assert omar.student_email == "omar.demo@example.com"
    assert all(user.student_id is None and user.student_email is None for user in users if user.role != "student")

    assert main([]) == 0
    second = capsys.readouterr()
    assert "left unchanged" in second.out
    assert "shown once" not in second.out
    assert password not in second.out
    with Session(database.engine) as session:
        again = {user.username: user.password_hash for user in session.scalars(select(User))}
    assert again == hashes


def test_seed_reset_passwords_changes_only_demo_accounts(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("AUK_DEMO_PASSWORD", "first-demo-password")
    assert main([]) == 0
    capsys.readouterr()
    init_db()
    assert database.engine is not None
    with Session(database.engine) as session:
        outsider = User(
            username="outside.demo",
            display_name="Outside Demo",
            role="student",
            staff_label=None,
            password_hash=hash_password("outsider-password"),
            is_active=True,
            created_at=utc_now(),
        )
        session.add(outsider)
        session.commit()
        outsider_hash = outsider.password_hash

    monkeypatch.setenv("AUK_DEMO_PASSWORD", "second-demo-password")
    assert main(["--reset-passwords"]) == 0
    output = capsys.readouterr()
    assert "was not printed" in output.out
    assert "second-demo-password" not in output.out
    assert "first-demo-password" not in output.out

    with Session(database.engine) as session:
        demo = session.scalar(select(User).where(User.username == "hessa.demo"))
        kept = session.scalar(select(User).where(User.username == "outside.demo"))
        assert demo is not None and kept is not None
        assert verify_password(demo.password_hash, "second-demo-password")
        assert kept.password_hash == outsider_hash
        assert not verify_password(kept.password_hash, "second-demo-password")


def test_seed_fills_existing_student_identity_without_changing_the_password(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main([]) == 0
    capsys.readouterr()
    assert database.engine is not None
    with Session(database.engine) as session:
        layla = session.scalar(select(User).where(User.username == "layla.student.demo"))
        assert layla is not None
        original_hash = layla.password_hash
        layla.display_name = "Wrong Demo Name"
        layla.student_id = None
        layla.student_email = None
        session.commit()

    assert main([]) == 0
    output = capsys.readouterr()
    assert "Passwords were not changed." in output.out
    assert "shown once" not in output.out
    with Session(database.engine) as session:
        layla = session.scalar(select(User).where(User.username == "layla.student.demo"))
        assert layla is not None
        assert layla.password_hash == original_hash
        assert layla.display_name == "Layla Demo Student"
        assert layla.student_id == "DEMO-2026-001"
        assert layla.student_email == "layla.demo@example.com"


def test_seed_refuses_a_student_id_owned_by_another_account(
    capsys: pytest.CaptureFixture[str],
) -> None:
    init_db()
    assert database.engine is not None
    with Session(database.engine) as session:
        session.add(
            User(
                username="other.student.demo",
                display_name="Other Demo Student",
                role="student",
                staff_label=None,
                student_id="DEMO-2026-001",
                student_email="other.demo@example.com",
                password_hash=hash_password("other-password"),
                is_active=True,
                created_at=utc_now(),
            )
        )
        session.commit()

    assert main([]) == 1
    error = capsys.readouterr()
    assert "DEMO-2026-001" not in error.out
    assert "already used by other.student.demo" in error.err
    with Session(database.engine) as session:
        other = session.scalar(select(User).where(User.username == "other.student.demo"))
        layla = session.scalar(select(User).where(User.username == "layla.student.demo"))
        assert other is not None
        assert other.student_id == "DEMO-2026-001"
        assert other.student_email == "other.demo@example.com"
        assert layla is None


def test_seed_refuses_production(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path) -> None:
    db_file = tmp_path / "production.db"
    monkeypatch.setenv("DATABASE_URL", "sqlite:///" + db_file.resolve().as_posix())
    monkeypatch.setenv("AUK_ENV", "production")
    assert main([]) == 2
    error = capsys.readouterr()
    assert "Refusing" in error.err
    assert db_file.exists() is False

    monkeypatch.delenv("AUK_ENV")
    monkeypatch.setenv("AUK_PRODUCTION", "true")
    assert main([]) == 2
    assert db_file.exists() is False
