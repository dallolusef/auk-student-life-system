"""Cookie sessions, CSRF, and the auth HTTP routes.

The session cookie holds a random token. The database stores only the
SHA-256 hex digest of that token. Login always issues a new session. If the
request already presented a session cookie, that previous session is revoked
so the identifier is not reused (session rotation).

Login does not require a CSRF token. SameSite=Lax keeps the cookie off
cross-site POSTs, and a present Origin header must be on the trusted list.
Logout and every other authenticated state-changing route require
``X-CSRF-Token`` plus the same Origin rule. Comparison uses
``hmac.compare_digest``.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import (
    COOKIE_NAME,
    cookie_secure,
    get_cors_origins,
    session_idle_timeout_seconds,
    session_ttl_seconds,
)
from app.database import get_db
from app.models import User, UserSession, utc_now
from app.passwords import dummy_password_hash, verify_password
from app.schemas import LoginRequest

LOGIN_FAILURE_DETAIL = "Invalid username or password."
AUTH_REQUIRED_DETAIL = "Not authenticated."
FORBIDDEN_DETAIL = "Forbidden."
CSRF_DETAIL = "CSRF validation failed."
ORIGIN_DETAIL = "Origin is not allowed."
_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_MAX_CSRF_HEADER_LENGTH = 256

router = APIRouter(prefix="/api/auth", tags=["auth"])


@dataclass(frozen=True)
class AuthContext:
    """Scalar copy of the signed-in account and its session.

    The ORM objects are not kept after the session row is updated, so a
    later commit cannot expire these values.
    """

    user_id: int
    username: str
    display_name: str
    role: str
    staff_label: str | None
    student_id: str | None
    student_email: str | None
    is_active: bool
    session_id: int
    csrf_token: str


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


def _forbidden(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def origin_is_trusted(request: Request) -> bool:
    """True when Origin is absent or exactly one of the configured origins."""
    origin = request.headers.get("origin")
    if origin is None:
        return True
    return origin in get_cors_origins()


def enforce_trusted_origin(request: Request) -> None:
    if not origin_is_trusted(request):
        raise _forbidden(ORIGIN_DETAIL)


def _purge_expired(db: Session, now: datetime) -> None:
    db.execute(delete(UserSession).where(UserSession.expires_at <= now))


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=session_ttl_seconds(),
        httponly=True,
        secure=cookie_secure(),
        samesite="lax",
        path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        secure=cookie_secure(),
        samesite="lax",
    )


def _public_user(auth: AuthContext, *, csrf_token: str) -> dict[str, object]:
    body: dict[str, object] = {
        "id": auth.user_id,
        "username": auth.username,
        "display_name": auth.display_name,
        "role": auth.role,
        "csrf_token": csrf_token,
    }
    if auth.role == "staff":
        body["staff_label"] = auth.staff_label
    elif auth.role == "student":
        # Present even when null so the client can tell that identity is missing.
        # Other roles omit both keys.
        body["student_id"] = auth.student_id
        body["student_email"] = auth.student_email
    return body


def _load_user(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username))


def authenticate_user(db: Session, username: str, password: str) -> User | None:
    """Return the user or None. Failures are indistinguishable to the caller.

    An unknown username is checked against a dummy argon2 hash. An inactive
    account is still checked against its real hash, then rejected with the
    same result as a wrong password.
    """
    user = _load_user(db, username)
    if user is None:
        verify_password(dummy_password_hash(), password)
        return None
    password_matches = verify_password(user.password_hash, password)
    if not password_matches or not user.is_active:
        return None
    return user


def _revoke_presented_session(db: Session, request: Request, now: datetime) -> None:
    raw = request.cookies.get(COOKIE_NAME)
    if not raw:
        return
    existing = db.scalar(select(UserSession).where(UserSession.token_hash == _hash_token(raw)))
    if existing is not None and existing.revoked_at is None:
        existing.revoked_at = now


def issue_session(db: Session, user_id: int) -> tuple[str, str]:
    """Persist a new session and return ``(cookie_token, csrf_token)``."""
    token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    now = utc_now()
    db.add(
        UserSession(
            user_id=user_id,
            token_hash=_hash_token(token),
            csrf_token=csrf_token,
            created_at=now,
            expires_at=now + timedelta(seconds=session_ttl_seconds()),
            last_seen_at=now,
            revoked_at=None,
        )
    )
    db.commit()
    return token, csrf_token


def _context_from_row(user: User, session_row: UserSession) -> AuthContext:
    return AuthContext(
        user_id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=user.role,
        staff_label=user.staff_label,
        student_id=user.student_id,
        student_email=user.student_email,
        is_active=bool(user.is_active),
        session_id=session_row.id,
        csrf_token=session_row.csrf_token,
    )


def _reject_session(db: Session, session_row: UserSession, *, revoke: bool, now: datetime) -> None:
    if revoke and session_row.revoked_at is None:
        session_row.revoked_at = now
        db.commit()
        return
    db.execute(delete(UserSession).where(UserSession.id == session_row.id))
    db.commit()


def load_auth_context(request: Request, db: Session, *, touch: bool = True) -> AuthContext:
    """Resolve the session cookie. Raises 401 when it cannot be used.

    Expired rows are deleted. A session whose account is inactive is revoked
    so a later reactivation does not resume it. Idle timeout uses
    ``last_seen_at`` when ``AUK_SESSION_IDLE_TIMEOUT_SECONDS`` is positive.
    ``touch`` updates ``last_seen_at``. Mutation routes pass False until the
    CSRF check has succeeded, so a rejected mutation does not extend the
    idle window.
    """
    now = utc_now()
    _purge_expired(db, now)
    raw = request.cookies.get(COOKIE_NAME)
    if not raw:
        db.commit()
        raise _unauthorized(AUTH_REQUIRED_DETAIL)
    session_row = db.scalar(select(UserSession).where(UserSession.token_hash == _hash_token(raw)))
    if session_row is None or session_row.revoked_at is not None:
        db.commit()
        raise _unauthorized(AUTH_REQUIRED_DETAIL)
    if session_row.expires_at <= now:
        _reject_session(db, session_row, revoke=False, now=now)
        raise _unauthorized(AUTH_REQUIRED_DETAIL)
    idle_seconds = session_idle_timeout_seconds()
    if idle_seconds is not None and session_row.last_seen_at + timedelta(seconds=idle_seconds) <= now:
        _reject_session(db, session_row, revoke=False, now=now)
        raise _unauthorized(AUTH_REQUIRED_DETAIL)
    user = db.get(User, session_row.user_id)
    if user is None or not user.is_active:
        _reject_session(db, session_row, revoke=True, now=now)
        raise _unauthorized(AUTH_REQUIRED_DETAIL)
    context = _context_from_row(user, session_row)
    if touch:
        session_row.last_seen_at = now
        db.commit()
    return context


def enforce_csrf(request: Request, auth: AuthContext) -> None:
    """Require a matching ``X-CSRF-Token`` on state-changing methods."""
    if request.method not in _UNSAFE_METHODS:
        return
    provided = request.headers.get("x-csrf-token")
    if provided is None or provided == "" or len(provided) > _MAX_CSRF_HEADER_LENGTH:
        raise _forbidden(CSRF_DETAIL)
    if not hmac.compare_digest(provided, auth.csrf_token):
        raise _forbidden(CSRF_DETAIL)


def get_auth_context(request: Request, db: Session = Depends(get_db)) -> AuthContext:
    """FastAPI dependency for any signed-in route, including safe methods."""
    return load_auth_context(request, db)


def require_mutation(
    request: Request,
    db: Session = Depends(get_db),
) -> AuthContext:
    """Authenticate, then require a trusted Origin and a CSRF token.

    Origin is checked before the cookie so a cross-site mutation without a
    session is still rejected with 403. Login is not this dependency.
    """
    if request.method in _UNSAFE_METHODS:
        enforce_trusted_origin(request)
    auth = load_auth_context(request, db, touch=False)
    enforce_csrf(request, auth)
    session_row = db.get(UserSession, auth.session_id)
    if session_row is not None:
        session_row.last_seen_at = utc_now()
        db.commit()
    return auth


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Check the password and rotate the session cookie.

    The JSON body contains the account fields and the CSRF token. It does not
    contain the session token, the password, or the password hash. The session
    token is only in the HttpOnly cookie.
    """
    enforce_trusted_origin(request)
    user = authenticate_user(db, payload.username, payload.password)
    if user is None:
        raise _unauthorized(LOGIN_FAILURE_DETAIL)
    account = AuthContext(
        user_id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=user.role,
        staff_label=user.staff_label,
        student_id=user.student_id,
        student_email=user.student_email,
        is_active=True,
        session_id=0,
        csrf_token="",
    )
    now = utc_now()
    _revoke_presented_session(db, request, now)
    _purge_expired(db, now)
    token, csrf_token = issue_session(db, account.user_id)
    _set_session_cookie(response, token)
    response.headers["Cache-Control"] = "no-store"
    return _public_user(account, csrf_token=csrf_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    auth: AuthContext = Depends(require_mutation),
    db: Session = Depends(get_db),
) -> None:
    """Revoke the server-side session and clear the cookie."""
    now = utc_now()
    session_row = db.get(UserSession, auth.session_id)
    if session_row is not None and session_row.revoked_at is None:
        session_row.revoked_at = now
        db.commit()
    _clear_session_cookie(response)
    response.headers["Cache-Control"] = "no-store"


@router.get("/me")
def me(response: Response, auth: AuthContext = Depends(get_auth_context)) -> dict[str, object]:
    """Return the signed-in account and the CSRF token for this session."""
    response.headers["Cache-Control"] = "no-store"
    return _public_user(auth, csrf_token=auth.csrf_token)
