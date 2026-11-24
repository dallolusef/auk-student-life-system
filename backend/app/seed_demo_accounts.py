"""Create local-development demo accounts.

Run from ``backend/``:

    python -m app.seed_demo_accounts

This is not imported by the API and it is not run on startup. It refuses to
run when ``AUK_PRODUCTION`` is true or ``AUK_ENV`` is ``production``.

Passwords come from ``AUK_DEMO_PASSWORD`` when that variable is set.
Otherwise one random password is generated and printed once. Existing
usernames are left unchanged unless ``--reset-passwords`` is passed. No
password is written into the repository.
"""

from __future__ import annotations

import argparse
import secrets
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_database_url, production_mode
from app.database import init_db
from app.models import User, apply_account_identity, utc_now
from app.passwords import hash_password

_LOCAL_BANNER = "LOCAL-DEVELOPMENT-ONLY"

class IdentityConflict(Exception):
    """A demo student id or email is already stored on a different account."""

    def __init__(self, username: str, field: str, other_username: str) -> None:
        self.username = username
        self.field = field
        self.other_username = other_username
        super().__init__(
            f"{username} cannot use {field} because {other_username} already has it."
        )


DEMO_ACCOUNTS: tuple[dict[str, str | None], ...] = (
    {
        "username": "hessa.demo",
        "display_name": "Hessa Demo",
        "role": "staff",
        "staff_label": "Hessa",
        "student_id": None,
        "student_email": None,
    },
    {
        "username": "fay.demo",
        "display_name": "Fay Demo",
        "role": "staff",
        "staff_label": "Fay",
        "student_id": None,
        "student_email": None,
    },
    {
        "username": "zainah.zakarneh.demo",
        "display_name": "Zainah Zakarneh Demo",
        "role": "staff",
        "staff_label": "Zainah Zakarneh",
        "student_id": None,
        "student_email": None,
    },
    {
        "username": "anas.demo",
        "display_name": "Anas Demo",
        "role": "staff",
        "staff_label": "Anas",
        "student_id": None,
        "student_email": None,
    },
    {
        "username": "mohammed.demo",
        "display_name": "Mohammed Demo",
        "role": "staff",
        "staff_label": "Mohammed",
        "student_id": None,
        "student_email": None,
    },
    {
        "username": "nouriah.demo",
        "display_name": "Nouriah Demo",
        "role": "staff",
        "staff_label": "Nouriah",
        "student_id": None,
        "student_email": None,
    },
    {
        "username": "samira.employee.demo",
        "display_name": "Samira Demo (Student Employee)",
        "role": "student_employee",
        "staff_label": None,
        "student_id": None,
        "student_email": None,
    },
    {
        "username": "layla.student.demo",
        "display_name": "Layla Demo Student",
        "role": "student",
        "staff_label": None,
        "student_id": "DEMO-2026-001",
        "student_email": "layla.demo@example.com",
    },
    {
        "username": "omar.student.demo",
        "display_name": "Omar Demo Student",
        "role": "student",
        "staff_label": None,
        "student_id": "DEMO-2026-002",
        "student_email": "omar.demo@example.com",
    },
)


def _password_from_environment() -> tuple[str, bool]:
    """Return ``(password, generated)``.

    A generated password must be printed by the caller. An environment
    password must not be printed.
    """
    import os

    raw = os.getenv("AUK_DEMO_PASSWORD")
    if raw is not None and raw != "":
        return raw, False
    return secrets.token_urlsafe(18), True


def _identity_owner(
    session: Session,
    *,
    field: str,
    value: str | None,
    username: str,
) -> None:
    """Raise when another account already stores this student id or email."""
    if value is None:
        return
    column = User.student_id if field == "student_id" else User.student_email
    other = session.scalar(select(User).where(column == value, User.username != username))
    if other is not None:
        raise IdentityConflict(username, field, other.username)


def seed_demo_accounts(*, reset_passwords: bool) -> tuple[int, int, int, str, bool]:
    """Insert missing demo accounts and fill demo student identity.

    Returns created count, password-reset count, identity-update count, the
    password, and whether that password was generated. An existing demo
    student's display name, student id, and email are updated. The password
    hash changes only when ``reset_passwords`` is true.
    """
    password, generated = _password_from_environment()
    created = 0
    reset = 0
    identity_updates = 0
    engine = init_db()
    with Session(engine) as session:
        for account in DEMO_ACCOUNTS:
            username = account["username"]
            assert username is not None
            _identity_owner(
                session,
                field="student_id",
                value=account["student_id"],
                username=username,
            )
            _identity_owner(
                session,
                field="student_email",
                value=account["student_email"],
                username=username,
            )
            existing = session.scalar(select(User).where(User.username == username))
            if existing is None:
                session.add(
                    User(
                        username=username,
                        display_name=account["display_name"],
                        role=account["role"],
                        staff_label=account["staff_label"],
                        student_id=account["student_id"],
                        student_email=account["student_email"],
                        password_hash=hash_password(password),
                        is_active=True,
                        created_at=utc_now(),
                    )
                )
                created += 1
                continue
            identity_changed = False
            if account["role"] == "student":
                if existing.display_name != account["display_name"]:
                    existing.display_name = account["display_name"] or existing.display_name
                    identity_changed = True
                if existing.student_id != account["student_id"]:
                    existing.student_id = account["student_id"]
                    identity_changed = True
                if existing.student_email != account["student_email"]:
                    existing.student_email = account["student_email"]
                    identity_changed = True
                if identity_changed:
                    apply_account_identity(existing)
                    identity_updates += 1
            if reset_passwords:
                existing.password_hash = hash_password(password)
                reset += 1
        session.commit()
    return created, reset, identity_updates, password, generated


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            f"{_LOCAL_BANNER} demo accounts for the AUK student-life API. "
            "Not for production."
        )
    )
    parser.add_argument(
        "--reset-passwords",
        action="store_true",
        help="Replace the password on demo usernames that already exist.",
    )
    args = parser.parse_args(argv)
    if production_mode():
        print(
            "Refusing to seed demo accounts because AUK_PRODUCTION is set "
            "or AUK_ENV=production.",
            file=sys.stderr,
        )
        return 2
    try:
        created, reset, identity_updates, password, generated = seed_demo_accounts(
            reset_passwords=args.reset_passwords
        )
    except IdentityConflict as exc:
        print(
            f"Refusing to seed {exc.username}: {exc.field} is already used by "
            f"{exc.other_username}. No account was changed.",
            file=sys.stderr,
        )
        return 1
    print(f"{_LOCAL_BANNER} demo accounts.")
    print(f"Database: {get_database_url()}")
    print(
        f"Created: {created}. Passwords reset: {reset}. "
        f"Student identities updated: {identity_updates}."
    )
    if created or reset:
        if generated:
            print(f"{_LOCAL_BANNER} demo password (shown once):")
            print(password)
        else:
            print(
                f"{_LOCAL_BANNER}: applied AUK_DEMO_PASSWORD to the accounts "
                "that were created or reset. The value was not printed."
            )
    elif identity_updates:
        print(
            "Updated demo student names and registered identity. "
            "Passwords were not changed."
        )
    else:
        print("Existing demo accounts were left unchanged.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
