"""SQLAlchemy models for a student-life request and its activity history.

Status values, demo assignee names, and activity event types are defined
here so the database and the API share one set of names. Assignee names are
temporary demo labels. They are not accounts.
"""

from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, event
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

# Fixed label stored on every activity row. Not an authenticated identity.
DEMO_ACTOR = "demo-system"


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

    These names are not linked to user accounts. The same tuple is the
    Pydantic allow-list and the database CHECK.
    """

    HESSA = "Hessa"
    FAY = "Fay"
    ZAINAH_ZAKARNEH = "Zainah Zakarneh"
    ANAS = "Anas"
    MOHAMMED = "Mohammed"
    NOURIAH = "Nouriah"


class RequestEventType(str, enum.Enum):
    """Append-only activity types. Note text is never an event value."""

    CREATED = "created"
    ASSIGNMENT_CHANGED = "assignment_changed"
    STATUS_CHANGED = "status_changed"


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


class RequestEvent(Base):
    """One append-only activity row for a request.

    ``actor`` is always ``demo-system``. That string labels the demo process.
    It is not an authenticated user.
    """

    __tablename__ = "request_events"
    __table_args__ = (
        CheckConstraint(
            f"event_type IN ({_EVENT_TYPE_SQL})",
            name="ck_request_events_event_type",
        ),
        CheckConstraint(
            f"actor = '{DEMO_ACTOR}'",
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
    actor: Mapped[str] = mapped_column(
        String(EVENT_ACTOR_MAX_LENGTH),
        nullable=False,
        default=DEMO_ACTOR,
    )
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False, default=utc_now)
