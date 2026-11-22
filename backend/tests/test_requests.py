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
    RequestStatus,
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
    # Phase C1 adds assigned_to and clarification_note to RequestRead.
    # Both are server-owned and null until a mutation route sets them.
    assert set(body) == {
        "id",
        "student_name",
        "student_id",
        "student_contact",
        "category",
        "subject",
        "description",
        "status",
        "assigned_to",
        "clarification_note",
        "created_at",
        "updated_at",
    }
    assert body["assigned_to"] is None
    assert body["clarification_note"] is None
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


def test_list_without_filters_keeps_the_unfiltered_page() -> None:
    async def _scenario() -> None:
        created_ids: list[int] = []
        for subject in ("First fictional", "Second fictional", "Third fictional"):
            response = await _request("POST", "/api/requests", json=_payload(subject=subject))
            assert response.status_code == 201
            created_ids.append(int(response.json()["id"]))

        plain = await _request("GET", "/api/requests")
        explicit = await _request(
            "GET",
            "/api/requests",
            params={"limit": 20, "offset": 0},
        )
        assert plain.status_code == 200
        assert plain.json() == explicit.json()
        body = plain.json()
        assert set(body) == {"items", "total", "limit", "offset"}
        assert body["total"] == 3
        assert body["limit"] == 20
        assert body["offset"] == 0
        assert [item["id"] for item in body["items"]] == list(reversed(created_ids))
        first = body["items"][0]
        assert "student_contact" in first
        assert "description" in first

    _run(_scenario)


def test_list_search_matches_subject_name_and_student_id() -> None:
    async def _scenario() -> None:
        created: dict[str, int] = {}
        rows = (
            ("club", "Fictional club fair", "Fictional Student 01", "00011111"),
            ("name", "Payment question", "Fictional Student 02", "00022222"),
            ("id", "Other topic", "Fictional Student 03", "00012345"),
        )
        for key, subject, name, student_id in rows:
            response = await _request(
                "POST",
                "/api/requests",
                json=_payload(subject=subject, student_name=name, student_id=student_id),
            )
            assert response.status_code == 201
            created[key] = int(response.json()["id"])

        by_subject = await _request("GET", "/api/requests", params={"q": "club fair"})
        assert by_subject.status_code == 200
        assert [item["id"] for item in by_subject.json()["items"]] == [created["club"]]

        by_name = await _request("GET", "/api/requests", params={"q": "Student 02"})
        assert [item["id"] for item in by_name.json()["items"]] == [created["name"]]

        by_id = await _request("GET", "/api/requests", params={"q": "000123"})
        assert by_id.json()["total"] == 1
        assert [item["id"] for item in by_id.json()["items"]] == [created["id"]]
        assert by_id.json()["items"][0]["student_id"] == "00012345"

    _run(_scenario)


def test_list_search_is_case_insensitive_and_partial() -> None:
    async def _scenario() -> None:
        response = await _request(
            "POST",
            "/api/requests",
            json=_payload(subject="Campus Club Fair", student_name="Fictional Student"),
        )
        assert response.status_code == 201
        created_id = int(response.json()["id"])
        await _request(
            "POST",
            "/api/requests",
            json=_payload(subject="Unrelated allowance", student_name="Another Person"),
        )

        for term in ("CLUB", "campus", "fair", "fictional student"):
            listed = await _request("GET", "/api/requests", params={"q": term})
            assert listed.status_code == 200, term
            assert [item["id"] for item in listed.json()["items"]] == [created_id], term

    _run(_scenario)


def test_list_search_trims_whitespace_and_ignores_blank_terms() -> None:
    async def _scenario() -> None:
        response = await _request(
            "POST",
            "/api/requests",
            json=_payload(subject="Campus club fair"),
        )
        assert response.status_code == 201
        created_id = int(response.json()["id"])

        trimmed = await _request("GET", "/api/requests", params={"q": "  club  "})
        assert trimmed.status_code == 200
        assert [item["id"] for item in trimmed.json()["items"]] == [created_id]

        for blank in ("   ", "\n\t ", " " * 201):
            listed = await _request("GET", "/api/requests", params={"q": blank})
            assert listed.status_code == 200, repr(blank)
            assert listed.json()["total"] == 1
            assert [item["id"] for item in listed.json()["items"]] == [created_id]

    _run(_scenario)


def test_list_search_treats_like_wildcards_as_literals() -> None:
    async def _scenario() -> None:
        created: dict[str, int] = {}
        for key, subject in (
            ("percent", "100% done"),
            ("underscore", "file_name"),
            ("slash", "a\\b path"),
            ("plain", "1000 complete"),
        ):
            response = await _request(
                "POST",
                "/api/requests",
                json=_payload(subject=subject, student_id=f"000{key[:4]}"),
            )
            assert response.status_code == 201
            created[key] = int(response.json()["id"])

        percent = await _request("GET", "/api/requests", params={"q": "%"})
        assert percent.status_code == 200
        assert [item["id"] for item in percent.json()["items"]] == [created["percent"]]

        exact_percent = await _request("GET", "/api/requests", params={"q": "100%"})
        assert [item["id"] for item in exact_percent.json()["items"]] == [created["percent"]]

        underscore = await _request("GET", "/api/requests", params={"q": "_"})
        assert [item["id"] for item in underscore.json()["items"]] == [created["underscore"]]

        slash = await _request("GET", "/api/requests", params={"q": "\\"})
        assert [item["id"] for item in slash.json()["items"]] == [created["slash"]]

        plain = await _request("GET", "/api/requests", params={"q": "complete"})
        assert [item["id"] for item in plain.json()["items"]] == [created["plain"]]

    _run(_scenario)


def test_list_search_rejects_201_characters_and_accepts_200() -> None:
    async def _scenario() -> None:
        subject = "S" * 200
        response = await _request("POST", "/api/requests", json=_payload(subject=subject))
        assert response.status_code == 201
        created_id = int(response.json()["id"])

        accepted = await _request("GET", "/api/requests", params={"q": subject})
        assert accepted.status_code == 200
        assert [item["id"] for item in accepted.json()["items"]] == [created_id]

        padded = await _request("GET", "/api/requests", params={"q": f"  {subject}  "})
        assert padded.status_code == 200
        assert [item["id"] for item in padded.json()["items"]] == [created_id]

        rejected = await _request("GET", "/api/requests", params={"q": subject + "x"})
        assert rejected.status_code == 422

        still_there = await _request("GET", "/api/requests")
        assert still_there.json()["total"] == 1

    _run(_scenario)


def test_list_category_filter_accepts_known_values_and_rejects_others() -> None:
    async def _scenario() -> None:
        created: dict[str, int] = {}
        for category in (
            RequestCategory.CLUBS_AND_ORGANIZATIONS,
            RequestCategory.STUDENT_EMPLOYMENT,
        ):
            response = await _request(
                "POST",
                "/api/requests",
                json=_payload(category=category.value, subject=category.value),
            )
            assert response.status_code == 201
            created[category.value] = int(response.json()["id"])

        clubs = await _request(
            "GET",
            "/api/requests",
            params={"category": "Clubs & Organizations"},
        )
        assert clubs.status_code == 200
        assert clubs.json()["total"] == 1
        assert [item["id"] for item in clubs.json()["items"]] == [
            created["Clubs & Organizations"]
        ]

        for invalid in ("Housing", "clubs & organizations", ""):
            rejected = await _request(
                "GET",
                "/api/requests",
                params={"category": invalid},
            )
            assert rejected.status_code == 422, invalid

    _run(_scenario)


def test_list_status_filter_accepts_known_values_and_rejects_others() -> None:
    async def _scenario() -> None:
        created: list[int] = []
        for subject in ("Keep new", "Make pending"):
            response = await _request("POST", "/api/requests", json=_payload(subject=subject))
            assert response.status_code == 201
            created.append(int(response.json()["id"]))

        assert database.SessionLocal is not None
        with database.SessionLocal() as session:
            row = session.get(StudentRequest, created[1])
            assert row is not None
            row.status = RequestStatus.PENDING.value
            session.commit()

        pending = await _request("GET", "/api/requests", params={"status": "Pending"})
        assert pending.status_code == 200
        assert pending.json()["total"] == 1
        assert [item["id"] for item in pending.json()["items"]] == [created[1]]

        fresh = await _request("GET", "/api/requests", params={"status": "New"})
        assert fresh.status_code == 200
        assert [item["id"] for item in fresh.json()["items"]] == [created[0]]

        for invalid in ("Closed", "pending", ""):
            rejected = await _request("GET", "/api/requests", params={"status": invalid})
            assert rejected.status_code == 422, invalid

    _run(_scenario)


def test_list_filters_combine_with_and() -> None:
    async def _scenario() -> None:
        specs = (
            ("Clubs & Organizations", "club fair booth", "New"),
            ("Clubs & Organizations", "budget question", "New"),
            ("Student Employment", "club fair booth", "New"),
            ("Clubs & Organizations", "club fair booth", "Pending"),
        )
        created: list[int] = []
        for category, subject, row_status in specs:
            response = await _request(
                "POST",
                "/api/requests",
                json=_payload(category=category, subject=subject),
            )
            assert response.status_code == 201
            created.append(int(response.json()["id"]))

        assert database.SessionLocal is not None
        with database.SessionLocal() as session:
            row = session.get(StudentRequest, created[3])
            assert row is not None
            row.status = "Pending"
            session.commit()

        combined = await _request(
            "GET",
            "/api/requests",
            params={"q": "club", "category": "Clubs & Organizations", "status": "New"},
        )
        assert combined.status_code == 200
        assert combined.json()["total"] == 1
        assert [item["id"] for item in combined.json()["items"]] == [created[0]]

        without_status = await _request(
            "GET",
            "/api/requests",
            params={"q": "club", "category": "Clubs & Organizations"},
        )
        assert without_status.json()["total"] == 2
        assert [item["id"] for item in without_status.json()["items"]] == [
            created[3],
            created[0],
        ]

    _run(_scenario)


def test_list_total_and_pagination_follow_the_filtered_set() -> None:
    async def _scenario() -> None:
        club_ids: list[int] = []
        for index in range(21):
            response = await _request(
                "POST",
                "/api/requests",
                json=_payload(
                    category="Clubs & Organizations",
                    subject=f"Club item {index:02d}",
                    student_id=f"{index:08d}",
                ),
            )
            assert response.status_code == 201
            club_ids.append(int(response.json()["id"]))
        for index in range(3):
            response = await _request(
                "POST",
                "/api/requests",
                json=_payload(
                    category="Student Employment",
                    subject=f"Job item {index:02d}",
                    student_id=f"9{index:07d}",
                ),
            )
            assert response.status_code == 201

        newest_clubs = list(reversed(club_ids))
        first = await _request(
            "GET",
            "/api/requests",
            params={"category": "Clubs & Organizations", "limit": 20, "offset": 0},
        )
        assert first.status_code == 200
        body = first.json()
        assert body["total"] == 21
        assert body["limit"] == 20
        assert body["offset"] == 0
        assert [item["id"] for item in body["items"]] == newest_clubs[:20]
        assert all(item["category"] == "Clubs & Organizations" for item in body["items"])

        second = await _request(
            "GET",
            "/api/requests",
            params={"category": "Clubs & Organizations", "limit": 20, "offset": 20},
        )
        assert second.json()["total"] == 21
        assert [item["id"] for item in second.json()["items"]] == [club_ids[0]]

        everything = await _request("GET", "/api/requests", params={"limit": 100})
        assert everything.json()["total"] == 24

    _run(_scenario)


def test_list_filtered_results_stay_newest_first() -> None:
    async def _scenario() -> None:
        created_ids: list[int] = []
        for subject in ("Match one", "Match two", "Match three", "Different category"):
            response = await _request(
                "POST",
                "/api/requests",
                json=_payload(
                    subject=subject,
                    category=(
                        "Student Employment"
                        if subject == "Different category"
                        else "Clubs & Organizations"
                    ),
                ),
            )
            assert response.status_code == 201
            created_ids.append(int(response.json()["id"]))

        assert database.SessionLocal is not None
        tied = datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc)
        newer = datetime(2026, 11, 3, 9, 0, tzinfo=timezone.utc)
        newest_other = datetime(2026, 11, 4, 9, 0, tzinfo=timezone.utc)
        with database.SessionLocal() as session:
            rows = {row.id: row for row in session.scalars(select(StudentRequest))}
            rows[created_ids[0]].created_at = tied
            rows[created_ids[1]].created_at = newer
            rows[created_ids[2]].created_at = tied
            rows[created_ids[3]].created_at = newest_other
            session.commit()

        listed = await _request(
            "GET",
            "/api/requests",
            params={"category": "Clubs & Organizations"},
        )
        assert listed.status_code == 200
        assert listed.json()["total"] == 3
        assert [item["id"] for item in listed.json()["items"]] == [
            created_ids[1],
            created_ids[2],
            created_ids[0],
        ]

    _run(_scenario)


def test_list_search_does_not_match_contact_or_description() -> None:
    async def _scenario() -> None:
        response = await _request(
            "POST",
            "/api/requests",
            json=_payload(
                subject="Ordinary subject",
                student_name="Fictional Student",
                student_id="00011111",
                student_contact="unique-contact-token@example.test",
                description="unique-description-token for this fictional row",
            ),
        )
        assert response.status_code == 201

        for term in ("unique-contact-token", "unique-description-token"):
            listed = await _request("GET", "/api/requests", params={"q": term})
            assert listed.status_code == 200, term
            assert listed.json()["total"] == 0, term

        matched = await _request("GET", "/api/requests", params={"q": "Ordinary"})
        assert matched.json()["total"] == 1
        assert matched.json()["items"][0]["student_contact"] == "unique-contact-token@example.test"
        assert "unique-description-token" in matched.json()["items"][0]["description"]

    _run(_scenario)


def test_list_search_treats_sql_like_input_as_literal_text() -> None:
    async def _scenario() -> None:
        normal = await _request(
            "POST",
            "/api/requests",
            json=_payload(subject="Ordinary fictional subject"),
        )
        assert normal.status_code == 201
        injected_subject = "' OR 1=1 --"
        injected = await _request(
            "POST",
            "/api/requests",
            json=_payload(subject=injected_subject, student_id="00055555"),
        )
        assert injected.status_code == 201
        injected_id = int(injected.json()["id"])

        for term in (
            "' OR 1=1 --",
            "' OR '1'='1",
            "'; DROP TABLE requests; --",
            "%' OR 1=1 --",
        ):
            listed = await _request("GET", "/api/requests", params={"q": term})
            assert listed.status_code == 200, term
            if term == injected_subject:
                assert [item["id"] for item in listed.json()["items"]] == [injected_id]
            else:
                assert listed.json()["total"] == 0, term

        remaining = await _request("GET", "/api/requests")
        assert remaining.status_code == 200
        assert remaining.json()["total"] == 2

    _run(_scenario)
