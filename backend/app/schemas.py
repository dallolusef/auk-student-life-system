"""Pydantic models for the foundation API."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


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
