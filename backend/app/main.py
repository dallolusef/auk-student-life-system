"""FastAPI application for Milestone 0.

``GET /api/health`` reports process and SQLite status and stays public.
Everything under ``/api/requests`` and ``/api/follow-ups`` requires a session.
``/api/auth`` logs in, logs out, and reports the current account.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth import router as auth_router
from app.config import APP_NAME, APP_VERSION, get_cors_origins
from app.database import check_database, init_db
from app.followups import router as followups_router
from app.requests import router as requests_router
from app.schemas import DatabaseHealth, HealthResponse


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Accept", "Content-Type", "X-CSRF-Token"],
)

app.include_router(auth_router)
app.include_router(requests_router)
app.include_router(followups_router)


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    database = DatabaseHealth.model_validate(check_database())
    status: Literal["ok", "degraded"] = "ok" if database.status == "ok" else "degraded"
    return HealthResponse(
        status=status,
        app_name=APP_NAME,
        version=APP_VERSION,
        database=database,
        timestamp=datetime.now(timezone.utc),
    )
