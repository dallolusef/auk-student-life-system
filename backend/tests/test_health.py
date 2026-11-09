"""HTTPX tests for GET /api/health against a temporary SQLite database.

httpx 0.28's ASGI transport is asynchronous, so each test drives an
``AsyncClient`` with ``asyncio.run``.
"""

import asyncio
from pathlib import Path

import httpx
import pytest
from sqlalchemy import create_engine

from app import database
from app.database import init_db
from app.main import app, lifespan
from app.schemas import HealthResponse


async def _get(path: str, headers: dict[str, str] | None = None) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        response = await client.get(path, headers=headers)
        await response.aread()
        return response


def test_lifespan_initializes_sqlite_and_health_returns_200(database_url: str) -> None:
    database.engine = None
    database.SessionLocal = None

    async def _run() -> httpx.Response:
        async with lifespan(app):
            return await _get("/api/health")

    response = asyncio.run(_run())
    payload = HealthResponse.model_validate(response.json())

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert payload.status == "ok"
    assert payload.app_name.startswith("AUK Student Life")
    assert payload.version
    assert payload.database.status == "ok"
    assert payload.database.dialect == "sqlite"
    assert payload.database.detail is None
    assert payload.timestamp.tzinfo is not None
    assert Path(database_url.removeprefix("sqlite:///")).is_file()


def test_health_allows_local_vite_origin(database_url: str) -> None:
    init_db(database_url)
    response = asyncio.run(
        _get("/api/health", headers={"Origin": "http://127.0.0.1:5173"})
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"


def test_health_is_degraded_when_database_cannot_open(
    database_url: str,
    tmp_path: Path,
) -> None:
    init_db(database_url)
    blocked = tmp_path / "not-a-directory"
    blocked.write_text("not a directory", encoding="utf-8")
    database.engine = create_engine("sqlite:///" + (blocked / "auk.db").as_posix())

    response = asyncio.run(_get("/api/health"))
    body = response.json()

    assert response.status_code == 200
    assert body["status"] == "degraded"
    assert body["database"]["status"] == "error"
    assert body["database"]["detail"]
