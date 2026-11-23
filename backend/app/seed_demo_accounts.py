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
from app.models import User, utc_now
from app.passwords import hash_password

_LOCAL_BANNER = "LOCAL-DEVELOPMENT-ONLY"

DEMO_ACCOUNTS: tuple[dict[str, str | None], ...] = (
    {
        "username": "hessa.demo",
        "display_name": "Hessa Demo",
        "role": "staff",
        "staff_label": "Hessa",
    },
    {
        "username": "fay.demo",
        "display_name": "Fay Demo",
        "role": "staff",
        "staff_label": "Fay",
    },
    {
        "username": "zainah.zakarneh.demo",
        "display_name": "Zainah Zakarneh Demo",
        "role": "staff",
        "staff_label": "Zainah Zakarneh",
    },
    {
        "username": "anas.demo",
        "display_name": "Anas Demo",
        "role": "staff",
        "staff_label": "Anas",
    },
    {
        "username": "mohammed.demo",
        "display_name": "Mohammed Demo",
        "role": "staff",
        "staff_label": "Mohammed",
    },
    {
        "username": "nouriah.demo",
        "display_name": "Nouriah Demo",
        "role": "staff",
        "staff_label": "Nouriah",
    },
    {
        "username": "samira.employee.demo",
        "display_name": "Samira Demo (Student Employee)",
        "role": "student_employee",
        "staff_label": None,
    },
    {
        "username": "layla.student.demo",
        "display_name": "Layla Demo Student",
        "role": "student",
        "staff_label": None,
    },
    {
        "username": "omar.student.demo",
        "display_name": "Omar Demo Student",
        "role": "student",
        "staff_label": None,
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


def seed_demo_accounts(*, reset_passwords: bool) -> tuple[int, int, str, bool]:
    """Insert missing demo accounts. Return counts, the password, and whether it was generated."""
    password, generated = _password_from_environment()
    created = 0
    reset = 0
    engine = init_db()
    with Session(engine) as session:
        for account in DEMO_ACCOUNTS:
            username = account["username"]
            assert username is not None
            existing = session.scalar(select(User).where(User.username == username))
            if existing is None:
                session.add(
                    User(
                        username=username,
                        display_name=account["display_name"],
                        role=account["role"],
                        staff_label=account["staff_label"],
                        password_hash=hash_password(password),
                        is_active=True,
                        created_at=utc_now(),
                    )
                )
                created += 1
                continue
            if reset_passwords:
                existing.password_hash = hash_password(password)
                reset += 1
        session.commit()
    return created, reset, password, generated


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
    created, reset, password, generated = seed_demo_accounts(reset_passwords=args.reset_passwords)
    print(f"{_LOCAL_BANNER} demo accounts.")
    print(f"Database: {get_database_url()}")
    print(f"Created: {created}. Passwords reset: {reset}.")
    if created or reset:
        if generated:
            print(f"{_LOCAL_BANNER} demo password (shown once):")
            print(password)
        else:
            print(
                f"{_LOCAL_BANNER}: applied AUK_DEMO_PASSWORD to the accounts "
                "that were created or reset. The value was not printed."
            )
    else:
        print("Existing demo accounts were left unchanged.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
