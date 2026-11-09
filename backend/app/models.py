"""SQLAlchemy model for a student-life request.

Phase B1 stores the record only. Status values are defined here so the
database and the API share one set of names. This phase does not change
status after insert.
"""

from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, Integer, String, event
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


class RequestCategory(str, enum.Enum):
    """Approved request categories. Values are the stored and API strings."""

    CLUBS_AND_ORGANIZATIONS = "Clubs & Organizations"
    STUDENT_EMPLOYMENT = "Student Employment"
    ALLOWANCES_AND_PAYMENTS = "Allowances & Payments"
    STUDENT_ACTIVITIES_AND_EVENTS = "Student Activities & Events"
    GENERAL_STUDENT_LIFE_INQUIRIES = "General Student Life Inquiries"
    OTHER_REQUESTS = "Other Requests"


class RequestStatus(str, enum.Enum):
    """Approved statuses. Phase B1 only writes the default, ``New``."""

    NEW = "New"
    PENDING = "Pending"
    IN_PROGRESS = "In Progress"
    AWAITING_STUDENT_RESPONSE = "Awaiting Student Response"
    RESOLVED = "Resolved"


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
