"""FastAPI application for Milestone 0, Phase A.

The only route is ``GET /api/health``. There is no authentication and there
are no request or ticket resources.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import APP_NAME, APP_VERSION, get_cors_origins
from app.database import check_database, init_db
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
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)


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
