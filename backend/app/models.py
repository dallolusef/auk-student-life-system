"""SQLAlchemy models for requests, activity, accounts, and sessions.

Status values, assignee labels, and activity event types are defined here so
the database and the API share one set of names. ``assigned_to`` still stores
one of the six staff labels. A staff account is linked to that label through
``users.staff_label``. The label column is not renamed and is not itself a
login.
"""

from __future__ import annotations

import enum
import re
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import DateTime, TypeDecorator

from app.database import Base

STUDENT_NAME_MAX_LENGTH = 200
STUDENT_ID_MAX_LENGTH = 32
STUDENT_CONTACT_MAX_LENGTH = 254
SUBJECT_MAX_LENGTH = 200
DESCRIPTION_MAX_LENGTH = 4000
CATEGORY_MAX_LENGTH = 64
STATUS_MAX_LENGTH = 40
ASSIGNEE_MAX_LENGTH = 32
CLARIFICATION_NOTE_MAX_LENGTH = 2000
EVENT_TYPE_MAX_LENGTH = 40
EVENT_VALUE_MAX_LENGTH = 64
EVENT_ACTOR_MAX_LENGTH = 32
USERNAME_MAX_LENGTH = 32
DISPLAY_NAME_MAX_LENGTH = 200
PASSWORD_HASH_MAX_LENGTH = 512
ROLE_MAX_LENGTH = 32
ACTOR_TYPE_MAX_LENGTH = 16
TOKEN_HASH_MAX_LENGTH = 64
CSRF_TOKEN_MAX_LENGTH = 128
FOLLOWUP_DESCRIPTION_MAX_LENGTH = 4000
FOLLOWUP_COMPLETION_NOTE_MAX_LENGTH = 2000
FOLLOWUP_STATUS_MAX_LENGTH = 16

# Historical and migration-backfill label. New authenticated events do not use it.
DEMO_ACTOR = "demo-system"
ACTOR_TYPE_SYSTEM = "system"
ACTOR_TYPE_USER = "user"


class RequestCategory(str, enum.Enum):
    """Approved request categories. Values are the stored and API strings."""

    CLUBS_AND_ORGANIZATIONS = "Clubs & Organizations"
    STUDENT_EMPLOYMENT = "Student Employment"
    ALLOWANCES_AND_PAYMENTS = "Allowances & Payments"
    STUDENT_ACTIVITIES_AND_EVENTS = "Student Activities & Events"
    GENERAL_STUDENT_LIFE_INQUIRIES = "General Student Life Inquiries"
    OTHER_REQUESTS = "Other Requests"


class RequestStatus(str, enum.Enum):
    """Approved statuses. The API may set any of these values."""

    NEW = "New"
    PENDING = "Pending"
    IN_PROGRESS = "In Progress"
    AWAITING_STUDENT_RESPONSE = "Awaiting Student Response"
    RESOLVED = "Resolved"


class RequestAssignee(str, enum.Enum):
    """Temporary demo assignees. Values are the stored and API strings.

    The same tuple is the Pydantic allow-list, the ``requests.assigned_to``
    CHECK, and the only values allowed in ``users.staff_label``. The column
    on ``requests`` stays a label so existing rows are unchanged.
    """

    HESSA = "Hessa"
    FAY = "Fay"
    ZAINAH_ZAKARNEH = "Zainah Zakarneh"
    ANAS = "Anas"
    MOHAMMED = "Mohammed"
    NOURIAH = "Nouriah"


class UserRole(str, enum.Enum):
    """Account roles enforced by the API."""

    STAFF = "staff"
    STUDENT_EMPLOYEE = "student_employee"
    STUDENT = "student"


class RequestEventType(str, enum.Enum):
    """Append-only activity types. Note text is never an event value.

    Follow-up events name the action. They do not store a description or a
    completion note. ``followup_id`` on the row ties the event to one follow-up.
    """

    CREATED = "created"
    ASSIGNMENT_CHANGED = "assignment_changed"
    STATUS_CHANGED = "status_changed"
    FOLLOWUP_CREATED = "followup_created"
    FOLLOWUP_EDITED = "followup_edited"
    FOLLOWUP_COMPLETED = "followup_completed"
    FOLLOWUP_CANCELLED = "followup_cancelled"


class FollowUpStatus(str, enum.Enum):
    """Stored follow-up statuses. Overdue is not stored."""

    PENDING = "Pending"
    COMPLETED = "Completed"
    CANCELLED = "Cancelled"


FOLLOWUP_EVENT_TYPES = frozenset(
    {
        RequestEventType.FOLLOWUP_CREATED.value,
        RequestEventType.FOLLOWUP_EDITED.value,
        RequestEventType.FOLLOWUP_COMPLETED.value,
        RequestEventType.FOLLOWUP_CANCELLED.value,
    }
)


def utc_now() -> datetime:
    """Current time as a timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


class UtcDateTime(TypeDecorator[datetime]):
    """Store UTC instants.

    SQLite has no timezone-aware datetime. Values are converted to UTC
    before they are written, and UTC is attached again when they are read.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: object) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(self, value: datetime | str | None, dialect: object) -> datetime | None:
        if value is None:
            return None
        if isinstance(value, str):
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


def _sql_string_list(values: tuple[str, ...]) -> str:
    return ", ".join("'" + value.replace("'", "''") + "'" for value in values)


_CATEGORY_SQL = _sql_string_list(tuple(item.value for item in RequestCategory))
_STATUS_SQL = _sql_string_list(tuple(item.value for item in RequestStatus))
_ASSIGNEE_SQL = _sql_string_list(tuple(item.value for item in RequestAssignee))
_EVENT_TYPE_SQL = _sql_string_list(tuple(item.value for item in RequestEventType))
_ROLE_SQL = _sql_string_list(tuple(item.value for item in UserRole))
_FOLLOWUP_STATUS_SQL = _sql_string_list(tuple(item.value for item in FollowUpStatus))


class StudentRequest(Base):
    """One fictional student-life request."""

    __tablename__ = "requests"
    __table_args__ = (
        CheckConstraint(
            f"category IN ({_CATEGORY_SQL})",
            name="ck_requests_category",
        ),
        CheckConstraint(
            f"status IN ({_STATUS_SQL})",
            name="ck_requests_status",
        ),
        CheckConstraint(
            "length(trim(student_name)) > 0",
            name="ck_requests_student_name_nonempty",
        ),
        CheckConstraint(
            "length(trim(student_id)) > 0",
            name="ck_requests_student_id_nonempty",
        ),
        CheckConstraint(
            "length(trim(student_contact)) > 0",
            name="ck_requests_student_contact_nonempty",
        ),
        CheckConstraint(
            "length(trim(subject)) > 0",
            name="ck_requests_subject_nonempty",
        ),
        CheckConstraint(
            "length(trim(description)) > 0",
            name="ck_requests_description_nonempty",
        ),
        CheckConstraint(
            f"assigned_to IS NULL OR assigned_to IN ({_ASSIGNEE_SQL})",
            name="ck_requests_assigned_to",
        ),
        CheckConstraint(
            "clarification_note IS NULL OR length(clarification_note) <= "
            f"{CLARIFICATION_NOTE_MAX_LENGTH}",
            name="ck_requests_clarification_note_length",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_name: Mapped[str] = mapped_column(String(STUDENT_NAME_MAX_LENGTH), nullable=False)
    student_id: Mapped[str] = mapped_column(String(STUDENT_ID_MAX_LENGTH), nullable=False)
    student_contact: Mapped[str] = mapped_column(
        String(STUDENT_CONTACT_MAX_LENGTH),
        nullable=False,
    )
    category: Mapped[str] = mapped_column(String(CATEGORY_MAX_LENGTH), nullable=False)
    subject: Mapped[str] = mapped_column(String(SUBJECT_MAX_LENGTH), nullable=False)
    description: Mapped[str] = mapped_column(String(DESCRIPTION_MAX_LENGTH), nullable=False)
    status: Mapped[str] = mapped_column(
        String(STATUS_MAX_LENGTH),
        nullable=False,
        default=RequestStatus.NEW.value,
    )
    assigned_to: Mapped[str | None] = mapped_column(
        String(ASSIGNEE_MAX_LENGTH),
        nullable=True,
        default=None,
    )
    clarification_note: Mapped[str | None] = mapped_column(
        String(CLARIFICATION_NOTE_MAX_LENGTH),
        nullable=True,
        default=None,
    )
    # Null for historical rows and for staff intake. Never inferred from names.
    owner_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
        default=None,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime(),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )


@event.listens_for(StudentRequest, "before_insert")
def _stamp_request_on_insert(_mapper: object, _connection: object, target: StudentRequest) -> None:
    """Give a new row one UTC instant for both timestamp columns."""
    now = utc_now()
    target.created_at = now
    target.updated_at = now


class User(Base):
    """One local account. Passwords are stored only as argon2 hashes."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("username", name="uq_users_username"),
        UniqueConstraint("staff_label", name="uq_users_staff_label"),
        CheckConstraint(
            f"role IN ({_ROLE_SQL})",
            name="ck_users_role",
        ),
        CheckConstraint(
            "(role = 'staff' AND staff_label IS NOT NULL AND "
            f"staff_label IN ({_ASSIGNEE_SQL})) OR "
            "(role <> 'staff' AND staff_label IS NULL)",
            name="ck_users_staff_label",
        ),
        CheckConstraint(
            "length(trim(username)) > 0",
            name="ck_users_username_nonempty",
        ),
        CheckConstraint(
            "length(trim(display_name)) > 0",
            name="ck_users_display_name_nonempty",
        ),
        CheckConstraint(
            "length(password_hash) > 0",
            name="ck_users_password_hash_nonempty",
        ),
        UniqueConstraint("student_id", name="uq_users_student_id"),
        UniqueConstraint("student_email", name="uq_users_student_email"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(USERNAME_MAX_LENGTH), nullable=False)
    display_name: Mapped[str] = mapped_column(String(DISPLAY_NAME_MAX_LENGTH), nullable=False)
    role: Mapped[str] = mapped_column(String(ROLE_MAX_LENGTH), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(PASSWORD_HASH_MAX_LENGTH), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False, default=utc_now)
    staff_label: Mapped[str | None] = mapped_column(
        String(ASSIGNEE_MAX_LENGTH),
        nullable=True,
        default=None,
    )
    # Registered identity for role=student only. Null until an account is given one.
    # Staff and student employees stay null. Requests are not used to fill these in.
    student_id: Mapped[str | None] = mapped_column(
        String(STUDENT_ID_MAX_LENGTH),
        nullable=True,
        default=None,
    )
    student_email: Mapped[str | None] = mapped_column(
        String(STUDENT_CONTACT_MAX_LENGTH),
        nullable=True,
        default=None,
    )


_STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9-]{1,32}$")
_STUDENT_EMAIL_RE = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$")


def normalize_student_id(value: str) -> str:
    """Trim a student id. Letters, digits, and hyphens only, 1–32 characters."""
    trimmed = value.strip()
    if _STUDENT_ID_RE.fullmatch(trimmed) is None:
        raise ValueError("student_id must be 1–32 letters, digits, or hyphens.")
    return trimmed


def normalize_student_email(value: str) -> str:
    """Trim and lowercase an email address."""
    normalized = value.strip().lower()
    if _STUDENT_EMAIL_RE.fullmatch(normalized) is None:
        raise ValueError("student_email must be an email address.")
    return normalized


def apply_account_identity(user: User) -> None:
    """Normalize identity fields and enforce the role rule.

    A student may have both fields null (no registered identity yet) or both
    set. One without the other is rejected. Every other role must keep both
    null. This does not invent a value.
    """
    if user.student_id is not None:
        user.student_id = normalize_student_id(user.student_id)
    if user.student_email is not None:
        user.student_email = normalize_student_email(user.student_email)
    if user.role != UserRole.STUDENT.value:
        if user.student_id is not None or user.student_email is not None:
            raise ValueError("Only a student account may have a student id or email.")
        return
    if (user.student_id is None) != (user.student_email is None):
        raise ValueError("A student identity needs both a student id and an email.")


@event.listens_for(User, "before_insert")
@event.listens_for(User, "before_update")
def _enforce_account_identity(_mapper: object, _connection: object, target: User) -> None:
    apply_account_identity(target)


class UserSession(Base):
    """One server-side session.

    ``token_hash`` is the SHA-256 hex digest of the cookie value. The raw
    session token is never stored. ``csrf_token`` is the secret returned to
    the signed-in caller so later state-changing requests can echo it.
    """

    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(TOKEN_HASH_MAX_LENGTH), nullable=False, unique=True)
    csrf_token: Mapped[str] = mapped_column(String(CSRF_TOKEN_MAX_LENGTH), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(UtcDateTime(), nullable=True, default=None)


class FollowUp(Base):
    """One staff follow-up on a request.

    Status is only Pending, Completed, or Cancelled. A pending row whose
    due date is before today's Asia/Kuwait calendar date is overdue, and that
    word is not stored. Completing records the account, the time, and a note.
    Cancelling leaves those three empty. The parent request status is not a
    column here and is not updated when this row changes.
    """

    __tablename__ = "follow_ups"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({_FOLLOWUP_STATUS_SQL})",
            name="ck_follow_ups_status",
        ),
        CheckConstraint(
            "length(trim(description)) > 0",
            name="ck_follow_ups_description_nonempty",
        ),
        CheckConstraint(
            f"length(description) <= {FOLLOWUP_DESCRIPTION_MAX_LENGTH}",
            name="ck_follow_ups_description_length",
        ),
        CheckConstraint(
            "completion_note IS NULL OR ("
            "length(trim(completion_note)) > 0 AND "
            f"length(completion_note) <= {FOLLOWUP_COMPLETION_NOTE_MAX_LENGTH})",
            name="ck_follow_ups_completion_note_length",
        ),
        CheckConstraint(
            "("
            f"status = '{FollowUpStatus.PENDING.value}' "
            "AND completed_at IS NULL AND completed_by_user_id IS NULL "
            "AND completion_note IS NULL"
            ") OR ("
            f"status = '{FollowUpStatus.COMPLETED.value}' "
            "AND completed_at IS NOT NULL AND completed_by_user_id IS NOT NULL "
            "AND completion_note IS NOT NULL"
            ") OR ("
            f"status = '{FollowUpStatus.CANCELLED.value}' "
            "AND completed_at IS NULL AND completed_by_user_id IS NULL "
            "AND completion_note IS NULL"
            ")",
            name="ck_follow_ups_completion_state",
        ),
        Index("ix_follow_ups_request_id", "request_id"),
        Index("ix_follow_ups_assigned_user_id", "assigned_user_id"),
        Index("ix_follow_ups_status", "status"),
        Index("ix_follow_ups_due_date", "due_date"),
        Index(
            "ix_follow_ups_assigned_status_due",
            "assigned_user_id",
            "status",
            "due_date",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("requests.id"), nullable=False)
    assigned_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    description: Mapped[str] = mapped_column(
        String(FOLLOWUP_DESCRIPTION_MAX_LENGTH),
        nullable=False,
    )
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(FOLLOWUP_STATUS_MAX_LENGTH),
        nullable=False,
        default=FollowUpStatus.PENDING.value,
    )
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime(),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )
    completed_at: Mapped[datetime | None] = mapped_column(UtcDateTime(), nullable=True, default=None)
    completed_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
        default=None,
    )
    completion_note: Mapped[str | None] = mapped_column(
        String(FOLLOWUP_COMPLETION_NOTE_MAX_LENGTH),
        nullable=True,
        default=None,
    )


@event.listens_for(FollowUp, "before_insert")
def _stamp_followup_on_insert(_mapper: object, _connection: object, target: FollowUp) -> None:
    """Give a new row one UTC instant for both timestamp columns."""
    now = utc_now()
    target.created_at = now
    target.updated_at = now


class RequestEvent(Base):
    """One append-only activity row for a request.

    Historical rows keep ``actor`` ``demo-system``, ``actor_type`` ``system``,
    and a null ``actor_user_id``. Rows written by the API use ``actor_type``
    ``user``, the authenticated user's id, and that user's username in
    ``actor``. The username is copied onto the row so the history does not
    change if a display name is edited later. There is no update or delete
    route for this table.
    """

    __tablename__ = "request_events"
    __table_args__ = (
        CheckConstraint(
            f"event_type IN ({_EVENT_TYPE_SQL})",
            name="ck_request_events_event_type",
        ),
        CheckConstraint(
            f"actor_type IN ('{ACTOR_TYPE_SYSTEM}', '{ACTOR_TYPE_USER}')",
            name="ck_request_events_actor_type",
        ),
        CheckConstraint(
            f"(actor_type = '{ACTOR_TYPE_SYSTEM}' AND actor = '{DEMO_ACTOR}' "
            "AND actor_user_id IS NULL) OR "
            f"(actor_type = '{ACTOR_TYPE_USER}' AND actor_user_id IS NOT NULL "
            f"AND actor <> '{DEMO_ACTOR}')",
            name="ck_request_events_actor",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("requests.id"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(EVENT_TYPE_MAX_LENGTH), nullable=False)
    previous_value: Mapped[str | None] = mapped_column(
        String(EVENT_VALUE_MAX_LENGTH),
        nullable=True,
    )
    new_value: Mapped[str | None] = mapped_column(String(EVENT_VALUE_MAX_LENGTH), nullable=True)
    actor: Mapped[str] = mapped_column(String(EVENT_ACTOR_MAX_LENGTH), nullable=False)
    actor_type: Mapped[str] = mapped_column(
        String(ACTOR_TYPE_MAX_LENGTH),
        nullable=False,
        default=ACTOR_TYPE_SYSTEM,
        server_default=ACTOR_TYPE_SYSTEM,
    )
    actor_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
        default=None,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False, default=utc_now)
    # Null on request events. Set on follow-up events so the row points at one follow-up.
    followup_id: Mapped[int | None] = mapped_column(
        ForeignKey("follow_ups.id"),
        nullable=True,
        default=None,
        index=True,
    )
