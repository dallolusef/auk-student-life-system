"""Phase C1 assignment, note, status, and activity tests.

Each test uses a temporary SQLite file. Sample people and notes are fictional.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator

import httpx
import pytest
from sqlalchemy import text

from app import database
from app.main import app, lifespan
from app.models import CLARIFICATION_NOTE_MAX_LENGTH, DEMO_ACTOR, RequestAssignee, RequestStatus

NOTE_TOKEN = "NOTE-SECRET-fictional-token-8841"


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
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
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


def _rewind_updated_at(request_id: int) -> None:
    assert database.engine is not None
    with database.engine.begin() as connection:
        connection.execute(
            text("UPDATE requests SET updated_at = :stamp WHERE id = :request_id"),
            {"stamp": "2020-01-01 00:00:00.000000", "request_id": request_id},
        )


def _event_count() -> int:
    assert database.engine is not None
    with database.engine.connect() as connection:
        return int(connection.execute(text("SELECT COUNT(*) FROM request_events")).scalar_one())


async def _create(**overrides: object) -> dict[str, object]:
    response = await _request("POST", "/api/requests", json=_payload(**overrides))
    assert response.status_code == 201
    body = response.json()
    assert body["assigned_to"] is None
    assert body["clarification_note"] is None
    assert body["status"] == "New"
    return body


def test_post_rejects_assignment_note_and_status() -> None:
    async def _scenario() -> list[int]:
        statuses = []
        for extra in (
            {"assigned_to": "Hessa"},
            {"assigned_to": None},
            {"clarification_note": NOTE_TOKEN},
            {"clarification_note": None},
            {"status": "In Progress"},
            {"status": "New"},
        ):
            response = await _request("POST", "/api/requests", json=_payload(**extra))
            statuses.append(response.status_code)
        listed = await _request("GET", "/api/requests")
        assert listed.json()["total"] == 0
        assert _event_count() == 0
        return statuses

    assert _run(_scenario) == [422, 422, 422, 422, 422, 422]


def test_assign_accepts_each_demo_name() -> None:
    async def _scenario() -> list[str]:
        stored: list[str] = []
        for assignee in RequestAssignee:
            created = await _create(subject=assignee.value, student_id=f"{len(assignee.value):08d}")
            response = await _request(
                "PATCH",
                f"/api/requests/{created['id']}/assignment",
                json={"assigned_to": assignee.value},
            )
            assert response.status_code == 200
            body = response.json()
            assert body["assigned_to"] == assignee.value
            assert body["status"] == "In Progress"
            stored.append(body["assigned_to"])
        return stored

    assert _run(_scenario) == [item.value for item in RequestAssignee]


@pytest.mark.parametrize(
    "name",
    [
        "hessa",
        "HESSA",
        "Hessa ",
        " Hessa",
        "Zainah zakarneh",
        "Zainah  Zakarneh",
        "Someone Else",
        "",
        " Fay",
    ],
)
def test_assign_rejects_names_outside_the_demo_list(name: str) -> None:
    async def _scenario() -> tuple[int, str | None, str]:
        created = await _create()
        response = await _request(
            "PATCH",
            f"/api/requests/{created['id']}/assignment",
            json={"assigned_to": name},
        )
        fetched = await _request("GET", f"/api/requests/{created['id']}")
        return response.status_code, fetched.json()["assigned_to"], fetched.json()["status"]

    assert _run(_scenario) == (422, None, "New")


@pytest.mark.parametrize("value", [1, 1.5, True, False, ["Hessa"], {"name": "Hessa"}])
def test_assign_rejects_non_strings(value: object) -> None:
    async def _scenario() -> int:
        created = await _create()
        response = await _request(
            "PATCH",
            f"/api/requests/{created['id']}/assignment",
            json={"assigned_to": value},
        )
        fetched = await _request("GET", f"/api/requests/{created['id']}")
        assert fetched.json()["assigned_to"] is None
        assert fetched.json()["status"] == "New"
        return response.status_code

    assert _run(_scenario) == 422


def test_assigning_unassigned_new_request_records_assignment_and_status() -> None:
    async def _scenario() -> dict[str, object]:
        created = await _create()
        response = await _request(
            "PATCH",
            f"/api/requests/{created['id']}/assignment",
            json={"assigned_to": "Hessa"},
        )
        assert response.status_code == 200
        body = response.json()
        activity = await _request("GET", f"/api/requests/{created['id']}/activity")
        return {"request": body, "created": created, "activity": activity.json()}

    result = _run(_scenario)
    body = result["request"]
    created = result["created"]
    activity = result["activity"]
    assert body["assigned_to"] == "Hessa"
    assert body["status"] == "In Progress"
    assert body["created_at"] == created["created_at"]
    assert body["updated_at"] != created["updated_at"]
    assert activity["total"] == 3
    assert [item["event_type"] for item in activity["items"]] == [
        "created",
        "assignment_changed",
        "status_changed",
    ]
    created_event, assignment_event, status_event = activity["items"]
    assert created_event["previous_value"] is None
    assert created_event["new_value"] == "New"
    assert created_event["actor"] == DEMO_ACTOR
    assert created_event["created_at"] == created["created_at"]
    assert assignment_event["previous_value"] is None
    assert assignment_event["new_value"] == "Hessa"
    assert status_event["previous_value"] == "New"
    assert status_event["new_value"] == "In Progress"
    assert assignment_event["created_at"] == status_event["created_at"] == body["updated_at"]
    assert assignment_event["id"] < status_event["id"]
    assert all(item["actor"] == DEMO_ACTOR for item in activity["items"])


def test_reassignment_preserves_status_and_note() -> None:
    async def _scenario() -> dict[str, object]:
        created = await _create()
        request_id = created["id"]
        assigned = await _request(
            "PATCH",
            f"/api/requests/{request_id}/assignment",
            json={"assigned_to": "Hessa"},
        )
        assert assigned.status_code == 200
        noted = await _request(
            "PATCH",
            f"/api/requests/{request_id}/note",
            json={"clarification_note": "  Fictional staff note  "},
        )
        assert noted.status_code == 200
        reassigned = await _request(
            "PATCH",
            f"/api/requests/{request_id}/assignment",
            json={"assigned_to": "Fay"},
        )
        assert reassigned.status_code == 200
        activity = await _request("GET", f"/api/requests/{request_id}/activity")
        return {"body": reassigned.json(), "activity": activity.json()}

    result = _run(_scenario)
    body = result["body"]
    assert body["assigned_to"] == "Fay"
    assert body["status"] == "In Progress"
    assert body["clarification_note"] == "Fictional staff note"
    events = result["activity"]["items"]
    assert [item["event_type"] for item in events] == [
        "created",
        "assignment_changed",
        "status_changed",
        "assignment_changed",
    ]
    assert events[-1]["previous_value"] == "Hessa"
    assert events[-1]["new_value"] == "Fay"
    assert NOTE_TOKEN not in str(result["activity"])
    assert "Fictional staff note" not in str(result["activity"])


def test_unassign_keeps_status_and_records_an_event() -> None:
    async def _scenario() -> dict[str, object]:
        created = await _create()
        request_id = created["id"]
        await _request(
            "PATCH",
            f"/api/requests/{request_id}/status",
            json={"status": "Pending"},
        )
        await _request(
            "PATCH",
            f"/api/requests/{request_id}/assignment",
            json={"assigned_to": "Anas"},
        )
        await _request(
            "PATCH",
            f"/api/requests/{request_id}/status",
            json={"status": "New"},
        )
        cleared = await _request(
            "PATCH",
            f"/api/requests/{request_id}/assignment",
            json={"assigned_to": None},
        )
        assert cleared.status_code == 200
        activity = await _request("GET", f"/api/requests/{request_id}/activity")
        return {"body": cleared.json(), "activity": activity.json()}

    result = _run(_scenario)
    assert result["body"]["assigned_to"] is None
    assert result["body"]["status"] == "New"
    last = result["activity"]["items"][-1]
    assert last["event_type"] == "assignment_changed"
    assert last["previous_value"] == "Anas"
    assert last["new_value"] is None


def test_assigning_a_non_new_request_keeps_its_status() -> None:
    async def _scenario() -> dict[str, object]:
        created = await _create()
        request_id = created["id"]
        pending = await _request(
            "PATCH",
            f"/api/requests/{request_id}/status",
            json={"status": "Pending"},
        )
        assert pending.json()["status"] == "Pending"
        assigned = await _request(
            "PATCH",
            f"/api/requests/{request_id}/assignment",
            json={"assigned_to": "Mohammed"},
        )
        activity = await _request("GET", f"/api/requests/{request_id}/activity")
        return {"body": assigned.json(), "activity": activity.json()}

    result = _run(_scenario)
    assert result["body"]["status"] == "Pending"
    assert result["body"]["assigned_to"] == "Mohammed"
    assert [item["event_type"] for item in result["activity"]["items"]] == [
        "created",
        "status_changed",
        "assignment_changed",
    ]
    assert result["activity"]["items"][-1]["new_value"] == "Mohammed"


def test_reassigning_a_new_request_does_not_auto_change_status() -> None:
    async def _scenario() -> str:
        created = await _create()
        request_id = created["id"]
        await _request(
            "PATCH",
            f"/api/requests/{request_id}/status",
            json={"status": "Resolved"},
        )
        await _request(
            "PATCH",
            f"/api/requests/{request_id}/assignment",
            json={"assigned_to": "Nouriah"},
        )
        await _request(
            "PATCH",
            f"/api/requests/{request_id}/status",
            json={"status": "New"},
        )
        reassigned = await _request(
            "PATCH",
            f"/api/requests/{request_id}/assignment",
            json={"assigned_to": "Zainah Zakarneh"},
        )
        assert reassigned.status_code == 200
        assert reassigned.json()["clarification_note"] is None
        return reassigned.json()["status"]

    assert _run(_scenario) == "New"


def test_same_assignment_is_a_noop() -> None:
    async def _scenario() -> tuple[str, str, int]:
        created = await _create()
        request_id = int(created["id"])
        _rewind_updated_at(request_id)
        before = await _request("GET", f"/api/requests/{request_id}")
        noop = await _request(
            "PATCH",
            f"/api/requests/{request_id}/assignment",
            json={"assigned_to": None},
        )
        after_events = await _request("GET", f"/api/requests/{request_id}/activity")
        assigned = await _request(
            "PATCH",
            f"/api/requests/{request_id}/assignment",
            json={"assigned_to": "Hessa"},
        )
        repeat = await _request(
            "PATCH",
            f"/api/requests/{request_id}/assignment",
            json={"assigned_to": "Hessa"},
        )
        return (
            before.json()["updated_at"],
            noop.json()["updated_at"],
            after_events.json()["total"],
            assigned.json()["updated_at"],
            repeat.json()["updated_at"],
            repeat.json()["status"],
        )

    before, after, event_total, assigned_at, repeated_at, status_value = _run(_scenario)
    assert before == after
    assert "2020-01-01" in before
    assert event_total == 1
    assert assigned_at == repeated_at
    assert status_value == "In Progress"


def test_note_create_edit_clear_and_whitespace() -> None:
    async def _scenario() -> list[object]:
        created = await _create()
        request_id = created["id"]
        created_note = await _request(
            "PATCH",
            f"/api/requests/{request_id}/note",
            json={"clarification_note": "  hello  world  "},
        )
        edited = await _request(
            "PATCH",
            f"/api/requests/{request_id}/note",
            json={"clarification_note": "second fictional note"},
        )
        same = await _request(
            "PATCH",
            f"/api/requests/{request_id}/note",
            json={"clarification_note": "  second fictional note  "},
        )
        cleared = await _request(
            "PATCH",
            f"/api/requests/{request_id}/note",
            json={"clarification_note": None},
        )
        blank = await _request(
            "PATCH",
            f"/api/requests/{request_id}/note",
            json={"clarification_note": "second fictional note"},
        )
        whitespace = await _request(
            "PATCH",
            f"/api/requests/{request_id}/note",
            json={"clarification_note": " \n\t "},
        )
        empty = await _request(
            "PATCH",
            f"/api/requests/{request_id}/note",
            json={"clarification_note": ""},
        )
        return [
            created_note.json()["clarification_note"],
            edited.json()["clarification_note"],
            same.json()["updated_at"] == edited.json()["updated_at"],
            cleared.json()["clarification_note"],
            blank.status_code,
            whitespace.json()["clarification_note"],
            empty.json()["clarification_note"],
            created_note.json()["status"],
        ]

    assert _run(_scenario) == [
        "hello  world",
        "second fictional note",
        True,
        None,
        200,
        None,
        None,
        "New",
    ]


def test_note_accepts_2000_characters_and_rejects_2001() -> None:
    async def _scenario() -> tuple[int, int, str | None]:
        created = await _create()
        request_id = created["id"]
        accepted = await _request(
            "PATCH",
            f"/api/requests/{request_id}/note",
            json={"clarification_note": " " + ("a" * CLARIFICATION_NOTE_MAX_LENGTH) + " "},
        )
        rejected = await _request(
            "PATCH",
            f"/api/requests/{request_id}/note",
            json={"clarification_note": "b" * (CLARIFICATION_NOTE_MAX_LENGTH + 1)},
        )
        padded = await _request(
            "PATCH",
            f"/api/requests/{request_id}/note",
            json={"clarification_note": " " + ("c" * (CLARIFICATION_NOTE_MAX_LENGTH + 1))},
        )
        fetched = await _request("GET", f"/api/requests/{request_id}")
        return (
            accepted.status_code,
            rejected.status_code,
            padded.status_code,
            fetched.json()["clarification_note"],
        )

    accepted, rejected, padded, stored = _run(_scenario)
    assert accepted == 200
    assert rejected == 422
    assert padded == 422
    assert stored == "a" * CLARIFICATION_NOTE_MAX_LENGTH


@pytest.mark.parametrize("value", [12, True, ["note"], {"text": "note"}])
def test_note_rejects_non_strings(value: object) -> None:
    async def _scenario() -> int:
        created = await _create()
        response = await _request(
            "PATCH",
            f"/api/requests/{created['id']}/note",
            json={"clarification_note": value},
        )
        fetched = await _request("GET", f"/api/requests/{created['id']}")
        assert fetched.json()["clarification_note"] is None
        return response.status_code

    assert _run(_scenario) == 422


@pytest.mark.parametrize("target", [item.value for item in RequestStatus])
def test_status_accepts_each_approved_value(target: str) -> None:
    async def _scenario() -> tuple[int, str, int]:
        created = await _create()
        response = await _request(
            "PATCH",
            f"/api/requests/{created['id']}/status",
            json={"status": target},
        )
        activity = await _request("GET", f"/api/requests/{created['id']}/activity")
        return response.status_code, response.json()["status"], activity.json()["total"]

    status_code, stored, event_total = _run(_scenario)
    assert status_code == 200
    assert stored == target
    if target == "New":
        assert event_total == 1
    else:
        assert event_total == 2


def test_same_status_is_a_noop_and_a_real_change_bumps_updated_at() -> None:
    async def _scenario() -> tuple[str, str, str, str, str]:
        created = await _create()
        request_id = int(created["id"])
        _rewind_updated_at(request_id)
        before = await _request("GET", f"/api/requests/{request_id}")
        noop = await _request(
            "PATCH",
            f"/api/requests/{request_id}/status",
            json={"status": "New"},
        )
        changed = await _request(
            "PATCH",
            f"/api/requests/{request_id}/status",
            json={"status": "Awaiting Student Response"},
        )
        activity = await _request("GET", f"/api/requests/{request_id}/activity")
        return (
            before.json()["updated_at"],
            noop.json()["updated_at"],
            before.json()["created_at"],
            changed.json()["created_at"],
            changed.json()["updated_at"],
            changed.json()["clarification_note"],
            activity.json(),
        )

    before, after, created_at, still_created, updated_at, note, activity = _run(_scenario)
    assert before == after
    assert created_at == still_created
    assert updated_at != before
    assert note is None
    assert activity["total"] == 2
    assert activity["items"][1]["previous_value"] == "New"
    assert activity["items"][1]["new_value"] == "Awaiting Student Response"
    assert activity["items"][1]["created_at"] == updated_at


@pytest.mark.parametrize(
    "value",
    ["Closed", "new", "pending", " In Progress ", "in progress", "", None, 1, True],
)
def test_status_rejects_invalid_values(value: object) -> None:
    async def _scenario() -> tuple[int, str]:
        created = await _create()
        response = await _request(
            "PATCH",
            f"/api/requests/{created['id']}/status",
            json={"status": value},
        )
        fetched = await _request("GET", f"/api/requests/{created['id']}")
        return response.status_code, fetched.json()["status"]

    assert _run(_scenario) == (422, "New")


def test_resolved_does_not_require_a_note() -> None:
    async def _scenario() -> tuple[int, str, str | None]:
        created = await _create()
        response = await _request(
            "PATCH",
            f"/api/requests/{created['id']}/status",
            json={"status": "Resolved"},
        )
        return (
            response.status_code,
            response.json()["status"],
            response.json()["clarification_note"],
        )

    assert _run(_scenario) == (200, "Resolved", None)


def test_unknown_request_returns_404_for_each_new_route() -> None:
    async def _scenario() -> list[tuple[int, str]]:
        results = []
        calls = (
            ("PATCH", "/api/requests/99999/assignment", {"assigned_to": "Hessa"}),
            ("PATCH", "/api/requests/99999/note", {"clarification_note": "Fictional note"}),
            ("PATCH", "/api/requests/99999/status", {"status": "Pending"}),
            ("GET", "/api/requests/99999/activity", None),
        )
        for method, path, body in calls:
            response = await _request(method, path, json=body)
            results.append((response.status_code, response.json()["detail"]))
        assert _event_count() == 0
        return results

    assert _run(_scenario) == [(404, "Request not found")] * 4


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/assignment", {}),
        ("/assignment", {"assigned_to": "Hessa", "status": "New"}),
        ("/note", {}),
        ("/note", {"clarification_note": "Fictional note", "assigned_to": "Hessa"}),
        ("/status", {}),
        ("/status", {"status": "Pending", "clarification_note": "Fictional note"}),
    ],
)
def test_mutation_bodies_reject_missing_and_extra_fields(path: str, body: dict[str, object]) -> None:
    async def _scenario() -> tuple[int, str, str | None]:
        created = await _create()
        response = await _request("PATCH", f"/api/requests/{created['id']}{path}", json=body)
        fetched = await _request("GET", f"/api/requests/{created['id']}")
        return response.status_code, fetched.json()["status"], fetched.json()["assigned_to"]

    assert _run(_scenario) == (422, "New", None)


def test_activity_order_contents_and_note_privacy() -> None:
    async def _scenario() -> dict[str, object]:
        created = await _create()
        request_id = int(created["id"])
        await _request(
            "PATCH",
            f"/api/requests/{request_id}/assignment",
            json={"assigned_to": "Hessa"},
        )
        await _request(
            "PATCH",
            f"/api/requests/{request_id}/note",
            json={"clarification_note": f"  {NOTE_TOKEN}  "},
        )
        await _request(
            "PATCH",
            f"/api/requests/{request_id}/status",
            json={"status": "Resolved"},
        )
        listed = await _request("GET", "/api/requests", params={"q": NOTE_TOKEN})
        detail = await _request("GET", f"/api/requests/{request_id}")
        activity = await _request("GET", f"/api/requests/{request_id}/activity")
        assert database.engine is not None
        with database.engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE request_events SET created_at = :stamp "
                    "WHERE request_id = :request_id AND event_type = 'status_changed' "
                    "AND new_value = 'Resolved'"
                ),
                {"stamp": "2019-05-01 00:00:00.000000", "request_id": request_id},
            )
        reordered = await _request("GET", f"/api/requests/{request_id}/activity")
        removed = await _request("DELETE", f"/api/requests/{request_id}/activity")
        replaced = await _request(
            "PUT",
            f"/api/requests/{request_id}/activity",
            json={"items": []},
        )
        return {
            "listed_total": listed.json()["total"],
            "detail_note": detail.json()["clarification_note"],
            "activity": activity.json(),
            "reordered": [item["new_value"] for item in reordered.json()["items"]],
            "removed": removed.status_code,
            "replaced": replaced.status_code,
        }

    result = _run(_scenario)
    activity = result["activity"]
    assert set(activity) == {"items", "total"}
    assert activity["total"] == 4
    assert [item["event_type"] for item in activity["items"]] == [
        "created",
        "assignment_changed",
        "status_changed",
        "status_changed",
    ]
    for item in activity["items"]:
        assert set(item) == {
            "id",
            "request_id",
            "event_type",
            "previous_value",
            "new_value",
            "actor",
            "created_at",
        }
        assert item["actor"] == "demo-system"
        assert NOTE_TOKEN not in str(item)
    assert NOTE_TOKEN not in str(activity)
    assert result["detail_note"] == NOTE_TOKEN
    assert result["listed_total"] == 0
    assert result["reordered"][0] == "Resolved"
    assert result["removed"] == 405
    assert result["replaced"] == 405


def test_list_filters_still_apply_with_the_new_fields() -> None:
    async def _scenario() -> None:
        first = await _create(subject="Club fair booth", category="Clubs & Organizations")
        second = await _create(
            subject="Payment question",
            category="Allowances & Payments",
            student_id="00022222",
        )
        assigned = await _request(
            "PATCH",
            f"/api/requests/{first['id']}/assignment",
            json={"assigned_to": "Hessa"},
        )
        assert assigned.status_code == 200
        fresh = await _request("GET", "/api/requests", params={"status": "New"})
        started = await _request("GET", "/api/requests", params={"status": "In Progress"})
        detail = await _request("GET", f"/api/requests/{second['id']}")
        assert fresh.status_code == 200
        assert [item["id"] for item in fresh.json()["items"]] == [second["id"]]
        assert fresh.json()["items"][0]["assigned_to"] is None
        assert [item["id"] for item in started.json()["items"]] == [first["id"]]
        assert started.json()["items"][0]["assigned_to"] == "Hessa"
        assert detail.status_code == 200
        assert detail.json()["assigned_to"] is None
        assert detail.json()["clarification_note"] is None

    _run(_scenario)


def test_cors_preflight_allows_patch() -> None:
    async def _scenario() -> httpx.Response:
        return await _request(
            "OPTIONS",
            "/api/requests/1/assignment",
            headers={
                "Origin": "http://127.0.0.1:5173",
                "Access-Control-Request-Method": "PATCH",
            },
        )

    response = _run(_scenario)
    assert response.status_code == 200
    assert "PATCH" in response.headers["access-control-allow-methods"]
