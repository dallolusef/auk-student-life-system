"""Password hashing with argon2id.

``argon2-cffi`` is the maintained hasher. passlib is not used. Parameters are
the library defaults (argon2id, time_cost 3, memory_cost 65536 KiB,
parallelism 4, hash length 32, salt length 16). A dummy hash is verified when
the username is unknown so the failure path still does the slow check.
"""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_HASHER = PasswordHasher()
_DUMMY_HASH: str | None = None


def hash_password(password: str) -> str:
    """Return an argon2id encoded hash. The password is not retained."""
    return _HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Return True when ``password`` matches ``password_hash``."""
    try:
        return bool(_HASHER.verify(password_hash, password))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def dummy_password_hash() -> str:
    """A real argon2 hash used only to spend time on unknown usernames."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password("local-dummy-not-a-credential")
    return _DUMMY_HASH
