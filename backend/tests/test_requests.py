"""HTTPX tests for the student-request API against a temporary SQLite file.

httpx 0.28's ASGI transport is asynchronous, so each test drives an
``AsyncClient`` with ``asyncio.run``. Every test uses the ``database_url``
fixture, which points ``DATABASE_URL`` at a temporary file.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import database
from app.main import app, lifespan
from app.models import (
    DESCRIPTION_MAX_LENGTH,
    STUDENT_CONTACT_MAX_LENGTH,
    STUDENT_ID_MAX_LENGTH,
    STUDENT_NAME_MAX_LENGTH,
    SUBJECT_MAX_LENGTH,
    RequestCategory,
    StudentRequest,
)

REQUIRED_FIELDS = (
    "student_name",
    "student_id",
    "student_contact",
    "category",
    "subject",
    "description",
)


@pytest.fixture(autouse=True)
def _isolated_database(database_url: str) -> Iterator[str]:
    yield database_url


def _payload(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "student_name": "Fictional Student",
        "student_id": "00012345",
        "student_contact": "fictional.student@example.test",
        "category": "General Student Life Inquiries",
        "subject": "Question about a campus club fair",
        "description": "Fictional inquiry used only by the automated test suite.",
    }
    body.update(overrides)
    return body


async def _request(
    method: str,
    path: str,
    *,
    json: dict[str, object] | None = None,
    params: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        response = await client.request(
            method,
            path,
            json=json,
            params=params,
            headers=headers,
        )
        await response.aread()
        return response


def _run(scenario):
    async def _wrapped():
        async with lifespan(app):
            return await scenario()

    return asyncio.run(_wrapped())


def _parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    assert parsed.utcoffset() == timedelta(0)
    return parsed


def test_create_request_returns_201() -> None:
    async def _scenario() -> httpx.Response:
        return await _request(
            "POST",
            "/api/requests",
            json=_payload(
                student_name="  Fictional Student  ",
                student_contact="  fictional.student@example.test  ",
                subject="  Question about a campus club fair  ",
            ),
            headers={"Origin": "http://127.0.0.1:5173"},
        )

    response = _run(_scenario)
    body = response.json()

    assert response.status_code == 201
    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
    assert set(body) == {
        "id",
        "student_name",
        "student_id",
        "student_contact",
        "category",
        "subject",
        "description",
        "status",
        "created_at",
        "updated_at",
    }
    assert isinstance(body["id"], int)
    assert body["id"] >= 1
    assert body["student_name"] == "Fictional Student"
    assert body["student_contact"] == "fictional.student@example.test"
    assert body["subject"] == "Question about a campus club fair"
    assert body["category"] == "General Student Life Inquiries"
    assert body["description"] == "Fictional inquiry used only by the automated test suite."
    _parse_utc(body["created_at"])
    _parse_utc(body["updated_at"])
    assert body["created_at"] == body["updated_at"]


def test_create_request_defaults_status_to_new() -> None:
    async def _scenario() -> httpx.Response:
        return await _request("POST", "/api/requests", json=_payload())

    response = _run(_scenario)

    assert response.status_code == 201
    assert response.json()["status"] == "New"


def test_create_request_persists_in_a_fresh_session(database_url: str) -> None:
    async def _scenario() -> dict[str, object]:
        response = await _request("POST", "/api/requests", json=_payload())
        assert response.status_code == 201
        return response.json()

    created = _run(_scenario)
    engine = create_engine(database_url)
    try:
        with Session(engine) as session:
            row = session.get(StudentRequest, created["id"])
            assert row is not None
            assert row.id == created["id"]
            assert row.student_name == "Fictional Student"
            assert row.student_id == "00012345"
            assert row.student_contact == "fictional.student@example.test"
            assert row.category == "General Student Life Inquiries"
            assert row.subject == "Question about a campus club fair"
            assert row.description == "Fictional inquiry used only by the automated test suite."
            assert row.status == "New"
            assert row.created_at.tzinfo is not None
            assert row.created_at.utcoffset() == timedelta(0)
            assert row.updated_at == row.created_at
    finally:
        engine.dispose()


def test_get_request_by_id() -> None:
    async def _scenario() -> tuple[dict[str, object], httpx.Response]:
        created = await _request("POST", "/api/requests", json=_payload())
        assert created.status_code == 201
        body = created.json()
        fetched = await _request("GET", f"/api/requests/{body['id']}")
        return body, fetched

    created_body, fetched = _run(_scenario)

    assert fetched.status_code == 200
    assert fetched.json() == created_body


def test_get_missing_request_returns_404() -> None:
    async def _scenario() -> httpx.Response:
        return await _request("GET", "/api/requests/99999")

    response = _run(_scenario)

    assert response.status_code == 404
    assert response.json()["detail"] == "Request not found"


def test_list_requests_is_empty() -> None:
    async def _scenario() -> httpx.Response:
        return await _request("GET", "/api/requests")

    response = _run(_scenario)
    body = response.json()

    assert response.status_code == 200
    assert body == {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_list_requests_is_newest_first() -> None:
    async def _scenario() -> list[int]:
        created_ids: list[int] = []
        for subject in ("First fictional", "Second fictional", "Third fictional"):
            response = await _request(
                "POST",
                "/api/requests",
                json=_payload(subject=subject),
            )
            assert response.status_code == 201
            created_ids.append(int(response.json()["id"]))

        assert database.SessionLocal is not None
        tied = datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc)
        newer = datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc)
        with database.SessionLocal() as session:
            rows = {row.id: row for row in session.scalars(select(StudentRequest))}
            rows[created_ids[0]].created_at = tied
            rows[created_ids[1]].created_at = newer
            rows[created_ids[2]].created_at = tied
            session.commit()

        listed = await _request("GET", "/api/requests")
        assert listed.status_code == 200
        assert [item["id"] for item in listed.json()["items"]] == [
            created_ids[1],
            created_ids[2],
            created_ids[0],
        ]
        return created_ids

    _run(_scenario)


def test_list_requests_pagination_boundaries() -> None:
    async def _scenario() -> None:
        created_ids: list[int] = []
        for index in range(21):
            response = await _request(
                "POST",
                "/api/requests",
                json=_payload(
                    student_id=f"{index:08d}",
                    subject=f"Fictional subject {index:02d}",
                ),
            )
            assert response.status_code == 201
            created_ids.append(int(response.json()["id"]))

        newest_first = list(reversed(created_ids))

        default_page = await _request("GET", "/api/requests")
        assert default_page.status_code == 200
        default_body = default_page.json()
        assert default_body["total"] == 21
        assert default_body["limit"] == 20
        assert default_body["offset"] == 0
        assert [item["id"] for item in default_body["items"]] == newest_first[:20]

        explicit_edge = await _request(
            "GET",
            "/api/requests",
            params={"limit": 1, "offset": 0},
        )
        assert explicit_edge.status_code == 200
        assert [item["id"] for item in explicit_edge.json()["items"]] == newest_first[:1]
        assert explicit_edge.json()["limit"] == 1
        assert explicit_edge.json()["offset"] == 0
        assert explicit_edge.json()["total"] == 21

        last_row = await _request(
            "GET",
            "/api/requests",
            params={"limit": 1, "offset": 20},
        )
        assert last_row.status_code == 200
        assert [item["id"] for item in last_row.json()["items"]] == [created_ids[0]]
        assert last_row.json()["total"] == 21

        past_end = await _request(
            "GET",
            "/api/requests",
            params={"limit": 20, "offset": 21},
        )
        assert past_end.status_code == 200
        assert past_end.json()["items"] == []
        assert past_end.json()["total"] == 21
        assert past_end.json()["limit"] == 20
        assert past_end.json()["offset"] == 21

        max_limit = await _request("GET", "/api/requests", params={"limit": 100, "offset": 0})
        assert max_limit.status_code == 200
        assert max_limit.json()["limit"] == 100
        assert [item["id"] for item in max_limit.json()["items"]] == newest_first
        assert max_limit.json()["total"] == 21

        for params in (
            {"limit": 0},
            {"limit": 101},
            {"limit": -1},
            {"offset": -1},
            {"limit": "abc"},
            {"offset": "abc"},
        ):
            rejected = await _request("GET", "/api/requests", params=params)
            assert rejected.status_code == 422, params

    _run(_scenario)


def test_create_request_rejects_unknown_category() -> None:
    async def _scenario() -> list[int]:
        statuses = []
        for category in ("Housing", "general student life inquiries", ""):
            response = await _request(
                "POST",
                "/api/requests",
                json=_payload(category=category),
            )
            statuses.append(response.status_code)
        listed = await _request("GET", "/api/requests")
        statuses.append(listed.json()["total"])
        return statuses

    assert _run(_scenario) == [422, 422, 422, 0]


def test_create_request_accepts_every_approved_category() -> None:
    async def _scenario() -> list[str]:
        stored: list[str] = []
        for category in RequestCategory:
            response = await _request(
                "POST",
                "/api/requests",
                json=_payload(category=f"  {category.value}  ", subject=category.value),
            )
            assert response.status_code == 201
            stored.append(response.json()["category"])
        return stored

    assert _run(_scenario) == [category.value for category in RequestCategory]


def test_create_request_rejects_missing_required_fields() -> None:
    async def _scenario() -> list[int]:
        statuses = [(await _request("POST", "/api/requests", json={})).status_code]
        for field in REQUIRED_FIELDS:
            body = _payload()
            del body[field]
            response = await _request("POST", "/api/requests", json=body)
            statuses.append(response.status_code)
        listed = await _request("GET", "/api/requests")
        assert listed.json()["total"] == 0
        return statuses

    assert _run(_scenario) == [422] * (1 + len(REQUIRED_FIELDS))


@pytest.mark.parametrize("field", REQUIRED_FIELDS)
@pytest.mark.parametrize("blank", ["", "   ", "\n\t "])
def test_create_request_rejects_whitespace_only_fields(field: str, blank: str) -> None:
    async def _scenario() -> int:
        response = await _request(
            "POST",
            "/api/requests",
            json=_payload(**{field: blank}),
        )
        listed = await _request("GET", "/api/requests")
        assert listed.json()["total"] == 0
        return response.status_code

    assert _run(_scenario) == 422


def test_create_request_rejects_unexpected_fields() -> None:
    async def _scenario() -> list[int]:
        extras = (
            {"id": 5},
            {"status": "Resolved"},
            {"status": "New"},
            {"created_at": "2026-11-09T00:00:00Z"},
            {"updated_at": "2026-11-09T00:00:00Z"},
            {"priority": "high"},
        )
        statuses = []
        for extra in extras:
            response = await _request("POST", "/api/requests", json=_payload(**extra))
            statuses.append(response.status_code)
        listed = await _request("GET", "/api/requests")
        assert listed.json()["total"] == 0
        return statuses

    assert _run(_scenario) == [422, 422, 422, 422, 422, 422]


def test_student_id_preserves_leading_zeros(database_url: str) -> None:
    async def _scenario() -> httpx.Response:
        return await _request(
            "POST",
            "/api/requests",
            json=_payload(student_id="  00012345  "),
        )

    response = _run(_scenario)
    assert response.status_code == 201
    assert response.json()["student_id"] == "00012345"
    assert isinstance(response.json()["student_id"], str)

    engine = create_engine(database_url)
    try:
        with Session(engine) as session:
            stored = session.scalar(select(StudentRequest.student_id))
        assert stored == "00012345"
    finally:
        engine.dispose()


def test_student_id_rejects_non_string() -> None:
    async def _scenario() -> int:
        response = await _request(
            "POST",
            "/api/requests",
            json=_payload(student_id=12345),
        )
        listed = await _request("GET", "/api/requests")
        assert listed.json()["total"] == 0
        return response.status_code

    assert _run(_scenario) == 422


def test_create_request_enforces_documented_max_lengths() -> None:
    async def _scenario() -> list[int]:
        accepted = await _request(
            "POST",
            "/api/requests",
            json=_payload(
                student_name="A" * STUDENT_NAME_MAX_LENGTH,
                student_id=("0" * (STUDENT_ID_MAX_LENGTH - 1)) + "1",
                student_contact="c" * STUDENT_CONTACT_MAX_LENGTH,
                subject="B" * SUBJECT_MAX_LENGTH,
                description="D" * DESCRIPTION_MAX_LENGTH,
            ),
        )
        rejected = []
        for field, length in (
            ("student_name", STUDENT_NAME_MAX_LENGTH + 1),
            ("student_id", STUDENT_ID_MAX_LENGTH + 1),
            ("student_contact", STUDENT_CONTACT_MAX_LENGTH + 1),
            ("subject", SUBJECT_MAX_LENGTH + 1),
            ("description", DESCRIPTION_MAX_LENGTH + 1),
        ):
            response = await _request(
                "POST",
                "/api/requests",
                json=_payload(**{field: "x" * length}),
            )
            rejected.append(response.status_code)
        return [accepted.status_code, *rejected]

    assert _run(_scenario) == [201, 422, 422, 422, 422, 422]
