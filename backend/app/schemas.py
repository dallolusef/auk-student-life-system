"""Pydantic models for the API."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import (
    DESCRIPTION_MAX_LENGTH,
    STUDENT_CONTACT_MAX_LENGTH,
    STUDENT_ID_MAX_LENGTH,
    STUDENT_NAME_MAX_LENGTH,
    SUBJECT_MAX_LENGTH,
    RequestCategory,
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


class RequestCreate(BaseModel):
    """Fields a client may send when creating a request.

    ``id``, ``status``, ``created_at``, and ``updated_at`` are server-owned.
    Any extra field, including those four, is rejected.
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
    created_at: datetime
    updated_at: datetime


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
