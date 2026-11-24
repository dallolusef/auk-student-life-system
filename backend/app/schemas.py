"""Pydantic models for the API."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import (
    CLARIFICATION_NOTE_MAX_LENGTH,
    DESCRIPTION_MAX_LENGTH,
    STUDENT_CONTACT_MAX_LENGTH,
    STUDENT_ID_MAX_LENGTH,
    STUDENT_NAME_MAX_LENGTH,
    SUBJECT_MAX_LENGTH,
    RequestAssignee,
    RequestCategory,
    RequestEventType,
    RequestStatus,
)


class DatabaseHealth(BaseModel):
    status: Literal["ok", "error"]
    dialect: str
    detail: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    app_name: str
    version: str
    database: DatabaseHealth
    timestamp: datetime = Field(
        description="UTC timestamp when this health payload was produced."
    )


class RequestCreateStudent(BaseModel):
    """Fields a signed-in student may send.

    Name, student id, and contact come from the account. Any of those keys,
    or any other extra key, is rejected. The server copies the registered
    identity onto the new row and sets the owner from the session.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    category: RequestCategory
    subject: str = Field(min_length=1, max_length=SUBJECT_MAX_LENGTH)
    description: str = Field(min_length=1, max_length=DESCRIPTION_MAX_LENGTH)

    @field_validator("category", mode="before")
    @classmethod
    def strip_category(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class RequestCreate(BaseModel):
    """Fields a client may send when creating a request.

    ``id``, ``status``, ``assigned_to``, ``clarification_note``,
    ``owner_user_id``, ``actor``, ``actor_user_id``, ``created_at``, and
    ``updated_at`` are server-owned. Any extra field, including those, is
    rejected. The accepted body is still the six Phase B1 fields. The owner
    is taken from the session when the caller is a student, and is left null
    when the caller is staff.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    student_name: str = Field(
        min_length=1,
        max_length=STUDENT_NAME_MAX_LENGTH,
        description="Fictional student name. Surrounding whitespace is removed.",
    )
    student_id: str = Field(
        min_length=1,
        max_length=STUDENT_ID_MAX_LENGTH,
        description="Student identifier stored as text so leading zeros are kept.",
    )
    student_contact: str = Field(
        min_length=1,
        max_length=STUDENT_CONTACT_MAX_LENGTH,
        description="Free-text contact string, such as an email address or phone number.",
    )
    category: RequestCategory
    subject: str = Field(min_length=1, max_length=SUBJECT_MAX_LENGTH)
    description: str = Field(min_length=1, max_length=DESCRIPTION_MAX_LENGTH)

    @field_validator("student_id", mode="before")
    @classmethod
    def student_id_must_be_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value
        raise ValueError("student_id must be a string so leading zeros are preserved")

    @field_validator("category", mode="before")
    @classmethod
    def strip_category(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class RequestRead(BaseModel):
    """One stored request, including the server-owned fields."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    student_name: str
    student_id: str
    student_contact: str
    category: RequestCategory
    subject: str
    description: str
    status: RequestStatus
    assigned_to: RequestAssignee | None = None
    clarification_note: str | None = None
    created_at: datetime
    updated_at: datetime


class RequestAssignmentUpdate(BaseModel):
    """Body for ``PATCH /api/requests/{id}/assignment``.

    ``assigned_to`` is required and may be null. Names are temporary demo
    labels, matched exactly, and are not accounts.
    """

    model_config = ConfigDict(extra="forbid")

    assigned_to: RequestAssignee | None = Field(
        description="One approved demo assignee, or null to unassign."
    )

    @field_validator("assigned_to", mode="before")
    @classmethod
    def assigned_to_must_be_exact_name_or_null(cls, value: object) -> object:
        if value is None or isinstance(value, RequestAssignee):
            return value
        if isinstance(value, str):
            return value
        raise ValueError("assigned_to must be one of the demo assignee names or null")


class RequestNoteUpdate(BaseModel):
    """Body for ``PATCH /api/requests/{id}/note``.

    One internal staff note. Empty and whitespace-only values are stored as
    null. The length limit applies after surrounding whitespace is removed.
    """

    model_config = ConfigDict(extra="forbid")

    clarification_note: str | None = Field(
        description="Internal staff note, or null to clear it. Maximum 2000 characters."
    )

    @field_validator("clarification_note", mode="before")
    @classmethod
    def normalize_clarification_note(cls, value: object) -> object:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("clarification_note must be a string or null")
        trimmed = value.strip()
        if not trimmed:
            return None
        if len(trimmed) > CLARIFICATION_NOTE_MAX_LENGTH:
            raise ValueError(
                "clarification_note must be at most "
                f"{CLARIFICATION_NOTE_MAX_LENGTH} characters"
            )
        return trimmed


class RequestStatusUpdate(BaseModel):
    """Body for ``PATCH /api/requests/{id}/status``.

    The value must be one of the five approved statuses, matched exactly.
    """

    model_config = ConfigDict(extra="forbid")

    status: RequestStatus

    @field_validator("status", mode="before")
    @classmethod
    def status_must_be_exact_string(cls, value: object) -> object:
        if isinstance(value, RequestStatus):
            return value
        if isinstance(value, str):
            return value
        raise ValueError("status must be one of the approved status values")


class RequestEventRead(BaseModel):
    """One activity row. Values never include clarification-note text."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    request_id: int
    event_type: RequestEventType
    previous_value: str | None = None
    new_value: str | None = None
    actor: str = Field(description="Demo label. Not an authenticated user id.")
    created_at: datetime


class RequestActivityResponse(BaseModel):
    """Full activity history for one request, oldest first."""

    items: list[RequestEventRead]
    total: int = Field(description="Number of events for this request.")


class RequestListResponse(BaseModel):
    """Page of requests, newest first."""

    items: list[RequestRead]
    total: int = Field(
        description=(
            "Number of requests matching the current filters, ignoring limit and offset. "
            "With no filters, this is the whole collection."
        )
    )
    limit: int
    offset: int


class LoginRequest(BaseModel):
    """Username and password. The password is not stripped or logged."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=256)

    @field_validator("username", mode="before")
    @classmethod
    def strip_username(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class _RequestReadBase(BaseModel):
    """Fields every role may see on a request they are allowed to read."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    student_name: str
    student_id: str
    student_contact: str
    category: RequestCategory
    subject: str
    description: str
    status: RequestStatus
    created_at: datetime
    updated_at: datetime


class RequestReadStudent(_RequestReadBase):
    """A student's own request.

    ``assigned_to``, ``assignee_display_name``, ``clarification_note``, and
    ``owner_user_id`` are omitted. Assignee labels are staff names, and the
    note is staff-only.
    """


class RequestReadStudentEmployee(_RequestReadBase):
    """Queue row for a student employee.

    Assignment and status are visible. ``clarification_note`` is not a field
    on this model, so it cannot be serialized as null.
    """

    assigned_to: RequestAssignee | None = None
    assignee_display_name: str | None = None
    owner_user_id: int | None = None


class RequestReadStaff(RequestReadStudentEmployee):
    """Full request, including the internal note, for staff."""

    clarification_note: str | None = None


class RequestEventReadStudent(BaseModel):
    """Created and status events for the owning student.

    Actor identity and assignment events are omitted. Assignment events would
    carry staff labels in ``previous_value`` and ``new_value``.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    request_id: int
    event_type: Literal["created", "status_changed"]
    previous_value: str | None = None
    new_value: str | None = None
    created_at: datetime


class RequestEventReadStudentEmployee(BaseModel):
    """Activity a student employee may see.

    Includes created, assignment, and status events. ``actor`` is
    ``demo-system`` or the username recorded at the time, so historical
    system rows stay distinguishable. ``actor_user_id`` is omitted. Event
    values are labels and statuses, never note text.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    request_id: int
    event_type: RequestEventType
    previous_value: str | None = None
    new_value: str | None = None
    actor: str
    actor_type: Literal["system", "user"]
    created_at: datetime


class RequestEventReadStaff(RequestEventReadStudentEmployee):
    """Full activity row, including the acting account id when there is one."""

    actor_user_id: int | None = None
