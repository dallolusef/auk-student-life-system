"""Phase D1C.1 follow-up API, permissions, and Kuwait due-date tests.

Accounts, requests, and notes in this file are fictional.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, object_session

from app import database
from app.config import COOKIE_NAME
from app.followups import CONFLICT_DETAIL, SUMMARY_OVERLAPS, kuwait_today
from app.main import app
from tests.test_auth import (
    PASSWORD,
    REQUEST_BODY,
    _add_user,
    _caller,
    _open_client,
    _run,
)

DESCRIPTION = "Fictional follow-up body ALPHA-9"
NOTE = "Fictional completion note BETA-9"
DUE = "2027-07-15"


@pytest.fixture(autouse=True)
def _isolated_database(database_url: str) -> Iterator[str]:
    yield database_url


def _count(sql: str, **params: object) -> int:
    assert database.engine is not None
    with database.engine.connect() as connection:
        return int(connection.execute(text(sql), params).scalar_one())


def _event_rows(request_id: int) -> list[tuple[object, ...]]:
    assert database.engine is not None
    with database.engine.connect() as connection:
        return list(
            connection.execute(
                text(
                    """
                    SELECT event_type, previous_value, new_value, followup_id, actor
                    FROM request_events
                    WHERE request_id = :request_id
                    ORDER BY id
                    """
                ),
                {"request_id": request_id},
            )
        )


async def _staff_request(staff) -> dict[str, object]:
    created = await staff.request(
        "POST",
        "/api/requests",
        json={**REQUEST_BODY, "subject": "Fictional follow-up parent"},
    )
    assert created.status_code == 201, created.text
    return created.json()


def test_kuwait_today_changes_on_the_utc_evening_boundary() -> None:
    before = datetime(2026, 6, 15, 20, 59, tzinfo=timezone.utc)
    after = datetime(2026, 6, 15, 21, 0, tzinfo=timezone.utc)
    assert kuwait_today(before) == date(2026, 6, 15)
    assert kuwait_today(after) == date(2026, 6, 16)
    assert kuwait_today(datetime(2026, 6, 15, 20, 59)) == date(2026, 6, 15)


def test_create_validation_multiple_followups_and_csrf() -> None:
    async def _scenario() -> None:
        _add_user(
            username="hessa.demo",
            role="staff",
            display_name="Hessa Demo",
            staff_label="Hessa",
        )
        _add_user(
            username="samira.employee.demo",
            role="student_employee",
            display_name="Samira Demo",
        )
        client = await _open_client()
        try:
            staff = await _caller(client, "hessa.demo", "staff")
            parent = await _staff_request(staff)
            request_id = int(parent["id"])
            missing_csrf = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": staff.user_id,
                    "description": DESCRIPTION,
                    "due_date": DUE,
                },
                include_csrf=False,
            )
            assert missing_csrf.status_code == 403
            assert _count("SELECT COUNT(*) FROM follow_ups") == 0

            extra = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": staff.user_id,
                    "description": DESCRIPTION,
                    "due_date": DUE,
                    "status": "Pending",
                    "created_by_user_id": staff.user_id,
                },
            )
            assert extra.status_code == 422
            blank = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": staff.user_id,
                    "description": "   ",
                    "due_date": DUE,
                },
            )
            assert blank.status_code == 422
            bad_date = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": staff.user_id,
                    "description": DESCRIPTION,
                    "due_date": "2026-07-15T00:00:00",
                },
            )
            assert bad_date.status_code == 422
            string_id = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": str(staff.user_id),
                    "description": DESCRIPTION,
                    "due_date": DUE,
                },
            )
            assert string_id.status_code == 422
            too_long = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": staff.user_id,
                    "description": "x" * 4001,
                    "due_date": DUE,
                },
            )
            assert too_long.status_code == 422
            assert _count("SELECT COUNT(*) FROM follow_ups") == 0

            first = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": staff.user_id,
                    "description": f"  {DESCRIPTION}  ",
                    "due_date": DUE,
                },
            )
            second = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": staff.user_id,
                    "description": "Second fictional follow-up",
                    "due_date": "2027-07-20",
                },
            )
            assert first.status_code == 201, first.text
            assert second.status_code == 201, second.text
            body = first.json()
            assert body["description"] == DESCRIPTION
            assert body["status"] == "Pending"
            assert body["due_date"] == DUE
            assert body["is_overdue"] is False
            assert body["created_by_user_id"] == staff.user_id
            assert body["completed_at"] is None
            assert body["completion_note"] is None
            assert body["assignee_username"] == "hessa.demo"
            listed = await staff.request("GET", f"/api/requests/{request_id}/follow-ups")
            assert listed.status_code == 200
            assert listed.json()["total"] == 2
            assert [item["id"] for item in listed.json()["items"]] == [body["id"], second.json()["id"]]
            missing = await staff.request("POST", "/api/requests/99999/follow-ups", json={
                "assigned_user_id": staff.user_id,
                "description": DESCRIPTION,
                "due_date": DUE,
            })
            assert missing.status_code == 404
            assert _count("SELECT COUNT(*) FROM follow_ups") == 2
        finally:
            await client.aclose()

    _run(_scenario)


def test_edit_complete_cancel_and_parent_request_are_isolated() -> None:
    async def _scenario() -> None:
        staff_id = _add_user(
            username="hessa.demo",
            role="staff",
            display_name="Hessa Demo",
            staff_label="Hessa",
        )
        employee_id = _add_user(
            username="samira.employee.demo",
            role="student_employee",
            display_name="Samira Demo",
        )
        client = await _open_client()
        try:
            staff = await _caller(client, "hessa.demo", "staff")
            parent = await _staff_request(staff)
            request_id = int(parent["id"])
            created = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": staff_id,
                    "description": DESCRIPTION,
                    "due_date": DUE,
                },
            )
            other = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": staff_id,
                    "description": "Fictional follow-up to cancel",
                    "due_date": "2027-08-01",
                },
            )
            assert created.status_code == 201
            followup_id = int(created.json()["id"])
            cancel_id = int(other.json()["id"])
            unchanged = await staff.request(
                "PATCH",
                f"/api/follow-ups/{followup_id}",
                json={"description": DESCRIPTION, "due_date": DUE, "assigned_user_id": staff_id},
            )
            assert unchanged.status_code == 200
            assert unchanged.json()["updated_at"] == created.json()["updated_at"]
            assert _count(
                "SELECT COUNT(*) FROM request_events WHERE event_type = 'followup_edited'"
            ) == 0

            edited = await staff.request(
                "PATCH",
                f"/api/follow-ups/{followup_id}",
                json={
                    "description": "Updated fictional follow-up",
                    "due_date": "2027-07-18",
                    "assigned_user_id": employee_id,
                },
            )
            assert edited.status_code == 200, edited.text
            assert edited.json()["assigned_user_id"] == employee_id
            assert edited.json()["description"] == "Updated fictional follow-up"
            assert edited.json()["due_date"] == "2027-07-18"
            assert edited.json()["status"] == "Pending"
            assert edited.json()["updated_at"] != created.json()["updated_at"]

            blank_note = await staff.request(
                "POST",
                f"/api/follow-ups/{followup_id}/complete",
                json={"completion_note": "   "},
            )
            assert blank_note.status_code == 422
            too_long_note = await staff.request(
                "POST",
                f"/api/follow-ups/{followup_id}/complete",
                json={"completion_note": "n" * 2001},
            )
            assert too_long_note.status_code == 422
            assert _count(
                "SELECT COUNT(*) FROM follow_ups WHERE id = :followup_id AND status = 'Pending'",
                followup_id=followup_id,
            ) == 1
            completed = await staff.request(
                "POST",
                f"/api/follow-ups/{followup_id}/complete",
                json={"completion_note": f"  {NOTE}  "},
            )
            assert completed.status_code == 200, completed.text
            assert completed.json()["status"] == "Completed"
            assert completed.json()["completion_note"] == NOTE
            assert completed.json()["completed_by_user_id"] == staff.user_id
            assert completed.json()["completed_at"]
            assert completed.json()["is_overdue"] is False

            cancelled = await staff.request("POST", f"/api/follow-ups/{cancel_id}/cancel")
            assert cancelled.status_code == 200, cancelled.text
            assert cancelled.json()["status"] == "Cancelled"
            assert cancelled.json()["completion_note"] is None
            assert cancelled.json()["completed_at"] is None

            again = await staff.request(
                "POST",
                f"/api/follow-ups/{followup_id}/complete",
                json={"completion_note": "Second fictional note"},
            )
            assert again.status_code == 409
            assert again.json()["detail"] == CONFLICT_DETAIL
            reopen = await staff.request(
                "PATCH",
                f"/api/follow-ups/{followup_id}",
                json={"description": "Should not stick"},
            )
            assert reopen.status_code == 409
            cancel_done = await staff.request("POST", f"/api/follow-ups/{followup_id}/cancel")
            assert cancel_done.status_code == 409
            complete_cancelled = await staff.request(
                "POST",
                f"/api/follow-ups/{cancel_id}/complete",
                json={"completion_note": NOTE},
            )
            assert complete_cancelled.status_code == 409
            missing_note = await staff.request(
                "POST",
                "/api/follow-ups/99999/complete",
                json={"completion_note": "   "},
            )
            assert missing_note.status_code == 404

            parent_after = await staff.request("GET", f"/api/requests/{request_id}")
            assert parent_after.json()["status"] == parent["status"]
            assert parent_after.json()["updated_at"] == parent["updated_at"]
            events = _event_rows(request_id)
            followup_events = [row for row in events if str(row[0]).startswith("followup_")]
            assert [row[0] for row in followup_events] == [
                "followup_created",
                "followup_created",
                "followup_edited",
                "followup_completed",
                "followup_cancelled",
            ]
            edited_event = followup_events[2]
            assert edited_event[2] == "assigned_user_id,description,due_date"
            assert DESCRIPTION not in str(events)
            assert NOTE not in str(events)
            assert "Updated fictional" not in str(events)
            stored = await staff.request("GET", f"/api/requests/{request_id}/follow-ups")
            completed_row = next(item for item in stored.json()["items"] if item["id"] == followup_id)
            assert completed_row["description"] == "Updated fictional follow-up"
            assert completed_row["completion_note"] == NOTE
        finally:
            await client.aclose()

    _run(_scenario)


def test_concurrent_complete_keeps_one_event() -> None:
    async def _scenario() -> tuple[list[int], int]:
        _add_user(
            username="hessa.demo",
            role="staff",
            display_name="Hessa Demo",
            staff_label="Hessa",
        )
        client = await _open_client()
        try:
            staff = await _caller(client, "hessa.demo", "staff")
            parent = await _staff_request(staff)
            created = await staff.request(
                "POST",
                f"/api/requests/{parent['id']}/follow-ups",
                json={
                    "assigned_user_id": staff.user_id,
                    "description": DESCRIPTION,
                    "due_date": DUE,
                },
            )
            assert created.status_code == 201
            followup_id = int(created.json()["id"])
            barrier = threading.Barrier(2)
            results: list[int] = []

            def _complete() -> None:
                async def _once() -> int:
                    transport_client = await _open_client()
                    try:
                        barrier.wait(timeout=5)
                        response = await transport_client.post(
                            f"/api/follow-ups/{followup_id}/complete",
                            json={"completion_note": NOTE},
                            headers={
                                "Cookie": f"{COOKIE_NAME}={staff.cookie}",
                                "X-CSRF-Token": staff.csrf,
                            },
                        )
                        await response.aread()
                        return response.status_code
                    finally:
                        await transport_client.aclose()

                results.append(asyncio.run(_once()))

            first = threading.Thread(target=_complete)
            second = threading.Thread(target=_complete)
            first.start()
            second.start()
            first.join(timeout=30)
            second.join(timeout=30)
            completed = _count(
                "SELECT COUNT(*) FROM request_events WHERE event_type = 'followup_completed'"
            )
            return results, completed
        finally:
            await client.aclose()

    statuses, completed_events = _run(_scenario)
    assert sorted(statuses) == [200, 409]
    assert completed_events == 1


def test_queue_summary_and_kuwait_due_boundaries(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = {"now": datetime(2026, 6, 15, 20, 59, tzinfo=timezone.utc)}
    monkeypatch.setattr("app.followups.utc_now", lambda: clock["now"])

    async def _scenario() -> dict[str, object]:
        staff_id = _add_user(
            username="hessa.demo",
            role="staff",
            display_name="Hessa Demo",
            staff_label="Hessa",
        )
        other_id = _add_user(
            username="fay.demo",
            role="staff",
            display_name="Fay Demo",
            staff_label="Fay",
        )
        client = await _open_client()
        try:
            staff = await _caller(client, "hessa.demo", "staff")
            empty = await staff.request("GET", "/api/follow-ups/summary")
            parent = await _staff_request(staff)
            other_parent = await staff.request(
                "POST",
                "/api/requests",
                json={**REQUEST_BODY, "subject": "Second fictional parent", "student_id": "00022222"},
            )
            assert other_parent.status_code == 201
            request_id = int(parent["id"])
            other_request_id = int(other_parent.json()["id"])

            async def add(due: str, *, assignee: int = staff_id, request_id: int = request_id) -> int:
                response = await staff.request(
                    "POST",
                    f"/api/requests/{request_id}/follow-ups",
                    json={
                        "assigned_user_id": assignee,
                        "description": f"Fictional queue row {due}",
                        "due_date": due,
                    },
                )
                assert response.status_code == 201, response.text
                return int(response.json()["id"])

            overdue_id = await add("2026-06-15")
            today_id = await add("2026-06-16")
            upcoming_id = await add("2026-06-23")
            later_id = await add("2026-06-24")
            other_request = await add("2026-06-16", request_id=other_request_id, assignee=other_id)
            completed = await staff.request(
                "POST",
                f"/api/follow-ups/{await add('2026-06-01')}/complete",
                json={"completion_note": NOTE},
            )
            cancelled = await staff.request(
                "POST",
                f"/api/follow-ups/{await add('2026-06-16', assignee=other_id)}/cancel",
            )
            assert completed.status_code == 200
            assert cancelled.status_code == 200

            before = await staff.request("GET", "/api/follow-ups", params={"status": "overdue"})
            due_today = await staff.request("GET", "/api/follow-ups", params={"status": "due_today"})
            assert [item["id"] for item in before.json()["items"]] == []
            assert overdue_id in [item["id"] for item in due_today.json()["items"]]
            overdue_row = next(item for item in due_today.json()["items"] if item["id"] == overdue_id)
            assert overdue_row["is_overdue"] is False
            assert overdue_row["is_due_today"] is True

            clock["now"] = datetime(2026, 6, 15, 21, 0, tzinfo=timezone.utc)
            overdue = await staff.request("GET", "/api/follow-ups", params={"status": "overdue"})
            due_today = await staff.request("GET", "/api/follow-ups", params={"status": "due_today"})
            upcoming = await staff.request("GET", "/api/follow-ups", params={"status": "upcoming"})
            pending = await staff.request("GET", "/api/follow-ups", params={"status": "Pending"})
            page = await staff.request(
                "GET",
                "/api/follow-ups",
                params={"status": "Pending", "limit": 2, "offset": 0},
            )
            next_page = await staff.request(
                "GET",
                "/api/follow-ups",
                params={"status": "Pending", "limit": 2, "offset": 2},
            )
            by_assignee = await staff.request(
                "GET",
                "/api/follow-ups",
                params={"assigned_user_id": other_id, "status": "Pending"},
            )
            by_request = await staff.request(
                "GET",
                "/api/follow-ups",
                params={"request_id": other_request_id},
            )
            by_range = await staff.request(
                "GET",
                "/api/follow-ups",
                params={"due_from": "2026-06-16", "due_to": "2026-06-23", "status": "upcoming"},
            )
            bad_range = await staff.request(
                "GET",
                "/api/follow-ups",
                params={"due_from": "2026-06-24", "due_to": "2026-06-16"},
            )
            bad_status = await staff.request("GET", "/api/follow-ups", params={"status": "Bogus"})
            summary = await staff.request("GET", "/api/follow-ups/summary")
            return {
                "empty": empty.json(),
                "overdue": [item["id"] for item in overdue.json()["items"]],
                "due_today": [item["id"] for item in due_today.json()["items"]],
                "upcoming": [item["id"] for item in upcoming.json()["items"]],
                "pending": [item["id"] for item in pending.json()["items"]],
                "page_total": page.json()["total"],
                "page_ids": [item["id"] for item in page.json()["items"]],
                "next_ids": [item["id"] for item in next_page.json()["items"]],
                "assignee_ids": [item["id"] for item in by_assignee.json()["items"]],
                "request_ids": [item["id"] for item in by_request.json()["items"]],
                "range_ids": [item["id"] for item in by_range.json()["items"]],
                "bad_range": bad_range.status_code,
                "bad_status": bad_status.status_code,
                "summary": summary.json(),
                "ids": {
                    "overdue": overdue_id,
                    "today": today_id,
                    "upcoming": upcoming_id,
                    "later": later_id,
                    "other": other_request,
                },
            }
        finally:
            await client.aclose()

    result = _run(_scenario)
    ids = result["ids"]
    assert result["empty"]["pending"] == 0
    assert result["overdue"] == [ids["overdue"]]
    assert result["due_today"] == [ids["today"], ids["other"]]
    assert result["upcoming"] == [ids["today"], ids["other"], ids["upcoming"]]
    assert ids["later"] in result["pending"]
    assert ids["overdue"] in result["pending"]
    assert ids["today"] in result["pending"]
    assert result["page_total"] == 5
    assert result["page_ids"] == [ids["overdue"], ids["today"]]
    assert result["next_ids"][0] == ids["other"]
    assert result["assignee_ids"] == [ids["other"]]
    assert result["request_ids"] == [ids["other"]]
    assert result["range_ids"] == [ids["today"], ids["other"], ids["upcoming"]]
    assert result["bad_range"] == 422
    assert result["bad_status"] == 422
    summary = result["summary"]
    assert summary["pending"] == 5
    assert summary["overdue"] == 1
    assert summary["due_today"] == 2
    assert summary["upcoming"] == 3
    assert summary["completed"] == 1
    assert summary["cancelled"] == 1
    assert summary["timezone"] == "Asia/Kuwait"
    assert summary["upcoming_days"] == 7
    assert summary["overlaps"] == SUMMARY_OVERLAPS
    assert summary["overdue"] <= summary["pending"]
    assert summary["due_today"] <= summary["upcoming"] <= summary["pending"]


def test_missing_and_inactive_assignees_are_rejected() -> None:
    async def _scenario() -> None:
        staff_id = _add_user(
            username="hessa.demo",
            role="staff",
            display_name="Hessa Demo",
            staff_label="Hessa",
        )
        inactive_id = _add_user(
            username="anas.demo",
            role="staff",
            display_name="Anas Demo",
            staff_label="Anas",
            is_active=False,
        )
        student_id = _add_user(
            username="layla.student.demo",
            role="student",
            display_name="Layla Demo Student",
            student_id="DEMO-2026-001",
            student_email="layla.demo@example.com",
        )
        employee_id = _add_user(
            username="samira.employee.demo",
            role="student_employee",
            display_name="Samira Demo",
        )
        client = await _open_client()
        try:
            staff = await _caller(client, "hessa.demo", "staff")
            parent = await _staff_request(staff)
            request_id = int(parent["id"])
            for assignee in (inactive_id, student_id, 99999):
                rejected = await staff.request(
                    "POST",
                    f"/api/requests/{request_id}/follow-ups",
                    json={
                        "assigned_user_id": assignee,
                        "description": DESCRIPTION,
                        "due_date": DUE,
                    },
                )
                assert rejected.status_code == 422, rejected.text
            assert _count("SELECT COUNT(*) FROM follow_ups") == 0
            created = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": staff_id,
                    "description": DESCRIPTION,
                    "due_date": DUE,
                },
            )
            assert created.status_code == 201
            followup_id = int(created.json()["id"])
            events_before = _count("SELECT COUNT(*) FROM request_events")
            reassigned = await staff.request(
                "PATCH",
                f"/api/follow-ups/{followup_id}",
                json={"assigned_user_id": inactive_id},
            )
            assert reassigned.status_code == 422
            assert _count("SELECT COUNT(*) FROM request_events") == events_before
            current = await staff.request("GET", f"/api/requests/{request_id}/follow-ups")
            assert current.json()["items"][0]["assigned_user_id"] == staff_id
            moved = await staff.request(
                "PATCH",
                f"/api/follow-ups/{followup_id}",
                json={"assigned_user_id": employee_id},
            )
            assert moved.status_code == 200
            assignees = await staff.request("GET", "/api/follow-ups/assignees")
            assert assignees.status_code == 200
            names = [item["username"] for item in assignees.json()["items"]]
            assert names == ["hessa.demo", "samira.employee.demo"]
            assert "password" not in assignees.text
            assert all(set(item) == {"id", "username", "display_name", "role"} for item in assignees.json()["items"])
        finally:
            await client.aclose()

    _run(_scenario)


def test_roles_csrf_and_cross_account_restrictions() -> None:
    async def _scenario() -> None:
        _add_user(
            username="hessa.demo",
            role="staff",
            display_name="Hessa Demo",
            staff_label="Hessa",
        )
        _add_user(
            username="samira.employee.demo",
            role="student_employee",
            display_name="Samira Demo",
        )
        _add_user(
            username="omar.employee.demo",
            role="student_employee",
            display_name="Omar Demo Employee",
        )
        _add_user(
            username="layla.student.demo",
            role="student",
            display_name="Layla Demo Student",
            student_id="DEMO-2026-001",
            student_email="layla.demo@example.com",
        )
        client = await _open_client()
        try:
            anonymous = await client.get("/api/follow-ups")
            await anonymous.aread()
            assert anonymous.status_code == 401
            staff = await _caller(client, "hessa.demo", "staff")
            samira = await _caller(client, "samira.employee.demo", "student_employee")
            omar = await _caller(client, "omar.employee.demo", "student_employee")
            layla = await _caller(client, "layla.student.demo", "student")
            owned = await layla.request(
                "POST",
                "/api/requests",
                json={
                    "category": REQUEST_BODY["category"],
                    "subject": "Layla fictional request",
                    "description": REQUEST_BODY["description"],
                },
            )
            assert owned.status_code == 201, owned.text
            request_id = int(owned.json()["id"])
            created = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": samira.user_id,
                    "description": DESCRIPTION,
                    "due_date": DUE,
                },
            )
            other = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": omar.user_id,
                    "description": "Omar fictional follow-up",
                    "due_date": "2027-07-16",
                },
            )
            assert created.status_code == 201
            samira_id = int(created.json()["id"])
            omar_id = int(other.json()["id"])

            for caller in (layla,):
                for method, path, payload in (
                    ("GET", "/api/follow-ups", None),
                    ("GET", "/api/follow-ups/summary", None),
                    ("GET", "/api/follow-ups/assignees", None),
                    ("GET", f"/api/requests/{request_id}/follow-ups", None),
                    ("GET", "/api/requests/99999/follow-ups", None),
                    ("POST", f"/api/requests/{request_id}/follow-ups", {
                        "assigned_user_id": samira.user_id,
                        "description": DESCRIPTION,
                        "due_date": DUE,
                    }),
                    ("PATCH", f"/api/follow-ups/{samira_id}", {"description": "nope"}),
                    ("POST", f"/api/follow-ups/{samira_id}/complete", {"completion_note": NOTE}),
                    ("POST", f"/api/follow-ups/{samira_id}/cancel", None),
                ):
                    response = await caller.request(method, path, json=payload)
                    assert response.status_code == 403, (method, path, response.text)

            assert (await samira.request("GET", "/api/follow-ups/assignees")).status_code == 403
            create_denied = await samira.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": samira.user_id,
                    "description": DESCRIPTION,
                    "due_date": DUE,
                },
            )
            assert create_denied.status_code == 403
            edit_own = await samira.request(
                "PATCH",
                f"/api/follow-ups/{samira_id}",
                json={"description": "Samira should not edit"},
            )
            assert edit_own.status_code == 403
            cancel_own = await samira.request("POST", f"/api/follow-ups/{samira_id}/cancel")
            assert cancel_own.status_code == 403
            hidden = await samira.request(
                "POST",
                f"/api/follow-ups/{omar_id}/complete",
                json={"completion_note": NOTE},
            )
            missing = await samira.request(
                "PATCH",
                "/api/follow-ups/99999",
                json={"description": "missing"},
            )
            assert hidden.status_code == 404
            assert missing.status_code == 404
            assert hidden.json() == missing.json()
            visible = await samira.request("GET", f"/api/requests/{request_id}/follow-ups")
            assert [item["id"] for item in visible.json()["items"]] == [samira_id]
            assert DESCRIPTION in visible.text
            queue = await samira.request("GET", "/api/follow-ups")
            assert [item["id"] for item in queue.json()["items"]] == [samira_id]
            summary = await samira.request("GET", "/api/follow-ups/summary")
            assert summary.json()["pending"] == 1
            staff_summary = await staff.request("GET", "/api/follow-ups/summary")
            assert staff_summary.json()["pending"] == 2
            completed = await samira.request(
                "POST",
                f"/api/follow-ups/{samira_id}/complete",
                json={"completion_note": NOTE},
            )
            assert completed.status_code == 200, completed.text
            assert completed.json()["completed_by_user_id"] == samira.user_id
            second = await samira.request(
                "POST",
                f"/api/follow-ups/{samira_id}/complete",
                json={"completion_note": "again"},
            )
            assert second.status_code == 409
            assert _count(
                "SELECT COUNT(*) FROM request_events WHERE event_type = 'followup_completed'"
            ) == 1
            parent = await staff.request("GET", f"/api/requests/{request_id}")
            assert parent.json()["status"] == "New"
        finally:
            await client.aclose()

    _run(_scenario)


def test_activity_hides_followup_text_by_role() -> None:
    async def _scenario() -> None:
        _add_user(
            username="hessa.demo",
            role="staff",
            display_name="Hessa Demo",
            staff_label="Hessa",
        )
        _add_user(
            username="samira.employee.demo",
            role="student_employee",
            display_name="Samira Demo",
        )
        _add_user(
            username="omar.employee.demo",
            role="student_employee",
            display_name="Omar Demo Employee",
        )
        _add_user(
            username="layla.student.demo",
            role="student",
            display_name="Layla Demo Student",
            student_id="DEMO-2026-001",
            student_email="layla.demo@example.com",
        )
        client = await _open_client()
        try:
            staff = await _caller(client, "hessa.demo", "staff")
            samira = await _caller(client, "samira.employee.demo", "student_employee")
            omar = await _caller(client, "omar.employee.demo", "student_employee")
            layla = await _caller(client, "layla.student.demo", "student")
            owned = await layla.request(
                "POST",
                "/api/requests",
                json={
                    "category": REQUEST_BODY["category"],
                    "subject": "Layla fictional request",
                    "description": REQUEST_BODY["description"],
                },
            )
            request_id = int(owned.json()["id"])
            samira_followup = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": samira.user_id,
                    "description": DESCRIPTION,
                    "due_date": DUE,
                },
            )
            omar_followup = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": omar.user_id,
                    "description": "Omar only fictional follow-up",
                    "due_date": "2027-07-21",
                },
            )
            assert samira_followup.status_code == 201
            followup_id = int(samira_followup.json()["id"])
            completed = await samira.request(
                "POST",
                f"/api/follow-ups/{followup_id}/complete",
                json={"completion_note": NOTE},
            )
            assert completed.status_code == 200

            staff_activity = await staff.request("GET", f"/api/requests/{request_id}/activity")
            staff_types = [item["event_type"] for item in staff_activity.json()["items"]]
            assert staff_types == ["created", "followup_created", "followup_created", "followup_completed"]
            created_event = staff_activity.json()["items"][0]
            assert "followup_id" not in created_event
            followup_events = [
                item for item in staff_activity.json()["items"] if item["event_type"].startswith("followup_")
            ]
            assert all(item["followup_id"] in {followup_id, int(omar_followup.json()["id"])} for item in followup_events)
            assert DESCRIPTION not in staff_activity.text
            assert NOTE not in staff_activity.text

            samira_activity = await samira.request("GET", f"/api/requests/{request_id}/activity")
            samira_types = [item["event_type"] for item in samira_activity.json()["items"]]
            assert samira_types == ["created", "followup_created", "followup_completed"]
            assert all(item["followup_id"] == followup_id for item in samira_activity.json()["items"] if "followup_id" in item)
            assert "Omar only" not in samira_activity.text
            assert DESCRIPTION not in samira_activity.text
            assert NOTE not in samira_activity.text
            assert all("actor_user_id" not in item for item in samira_activity.json()["items"])

            moved = await staff.request(
                "PATCH",
                f"/api/follow-ups/{int(omar_followup.json()['id'])}",
                json={"assigned_user_id": staff.user_id},
            )
            assert moved.status_code == 200
            omar_activity = await omar.request("GET", f"/api/requests/{request_id}/activity")
            assert [item["event_type"] for item in omar_activity.json()["items"]] == ["created"]
            assert "followup_" not in omar_activity.text

            layla_activity = await layla.request("GET", f"/api/requests/{request_id}/activity")
            assert [item["event_type"] for item in layla_activity.json()["items"]] == ["created"]
            assert DESCRIPTION not in layla_activity.text
            assert NOTE not in layla_activity.text
            assert "followup" not in layla_activity.text
        finally:
            await client.aclose()

    _run(_scenario)


def test_upcoming_window_is_seven_days_inclusive(monkeypatch: pytest.MonkeyPatch) -> None:
    today = date(2026, 6, 16)
    monkeypatch.setattr("app.followups.kuwait_today", lambda now=None: today)

    async def _scenario() -> dict[str, int]:
        staff_id = _add_user(
            username="hessa.demo",
            role="staff",
            display_name="Hessa Demo",
            staff_label="Hessa",
        )
        client = await _open_client()
        try:
            staff = await _caller(client, "hessa.demo", "staff")
            parent = await _staff_request(staff)
            request_id = int(parent["id"])
            for offset in (-1, 0, 7, 8):
                due = (today + timedelta(days=offset)).isoformat()
                response = await staff.request(
                    "POST",
                    f"/api/requests/{request_id}/follow-ups",
                    json={
                        "assigned_user_id": staff_id,
                        "description": f"Fictional offset {offset}",
                        "due_date": due,
                    },
                )
                assert response.status_code == 201, response.text
            summary = await staff.request("GET", "/api/follow-ups/summary")
            return summary.json()
        finally:
            await client.aclose()

    summary = _run(_scenario)
    assert summary["pending"] == 4
    assert summary["overdue"] == 1
    assert summary["due_today"] == 1
    assert summary["upcoming"] == 2


SQLITE_MAX = 2**63 - 1
SQLITE_TOO_BIG = 2**63


async def _raw(
    client,
    caller,
    method: str,
    path: str,
    *,
    content: bytes | None = None,
    include_csrf: bool = True,
):
    headers = {"Cookie": f"{COOKIE_NAME}={caller.cookie}"}
    if include_csrf:
        headers["X-CSRF-Token"] = caller.csrf
    if content is not None:
        headers["Content-Type"] = "application/json"
    response = await client.request(method, path, content=content, headers=headers)
    await response.aread()
    return response


def test_employee_complete_loses_to_concurrent_reassignment(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _scenario() -> None:
        _add_user(
            username="hessa.demo",
            role="staff",
            display_name="Hessa Demo",
            staff_label="Hessa",
        )
        _add_user(
            username="samira.employee.demo",
            role="student_employee",
            display_name="Samira Demo",
        )
        other_id = _add_user(
            username="omar.employee.demo",
            role="student_employee",
            display_name="Omar Demo Employee",
        )
        client = await _open_client()
        try:
            staff = await _caller(client, "hessa.demo", "staff")
            samira = await _caller(client, "samira.employee.demo", "student_employee")
            parent = await _staff_request(staff)
            created = await staff.request(
                "POST",
                f"/api/requests/{parent['id']}/follow-ups",
                json={
                    "assigned_user_id": samira.user_id,
                    "description": DESCRIPTION,
                    "due_date": DUE,
                },
            )
            assert created.status_code == 201, created.text
            followup_id = int(created.json()["id"])

            def reassign(followup, _auth) -> None:
                held = object_session(followup)
                if held is not None:
                    held.commit()
                assert database.engine is not None
                with Session(database.engine) as session:
                    session.execute(
                        text(
                            "UPDATE follow_ups SET assigned_user_id = :assignee "
                            "WHERE id = :followup_id"
                        ),
                        {"assignee": other_id, "followup_id": followup.id},
                    )
                    session.commit()

            monkeypatch.setattr("app.followups._before_pending_transition", reassign)
            denied = await samira.request(
                "POST",
                f"/api/follow-ups/{followup_id}/complete",
                json={"completion_note": NOTE},
            )
            assert denied.status_code == 404
            assert denied.json()["detail"] == "Follow-up not found"
            stored = await staff.request("GET", f"/api/requests/{parent['id']}/follow-ups")
            row = stored.json()["items"][0]
            assert row["status"] == "Pending"
            assert row["assigned_user_id"] == other_id
            assert row["completion_note"] is None
            assert _count(
                "SELECT COUNT(*) FROM request_events WHERE event_type = 'followup_completed'"
            ) == 0
        finally:
            await client.aclose()

    _run(_scenario)


def test_student_malformed_followup_mutations_are_forbidden() -> None:
    async def _scenario() -> None:
        _add_user(
            username="hessa.demo",
            role="staff",
            display_name="Hessa Demo",
            staff_label="Hessa",
        )
        _add_user(
            username="layla.student.demo",
            role="student",
            display_name="Layla Demo Student",
            student_id="DEMO-2026-001",
            student_email="layla.demo@example.com",
        )
        client = await _open_client()
        try:
            staff = await _caller(client, "hessa.demo", "staff")
            layla = await _caller(client, "layla.student.demo", "student")
            parent = await _staff_request(staff)
            request_id = int(parent["id"])
            created = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": staff.user_id,
                    "description": DESCRIPTION,
                    "due_date": DUE,
                },
            )
            followup_id = int(created.json()["id"])
            anonymous = await client.post(
                f"/api/follow-ups/{SQLITE_TOO_BIG}/complete",
                content=b"{",
                headers={"Content-Type": "application/json"},
            )
            await anonymous.aread()
            assert anonymous.status_code == 401
            missing_csrf = await _raw(
                client,
                layla,
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                content=b"{",
                include_csrf=False,
            )
            assert missing_csrf.status_code == 403
            assert missing_csrf.json()["detail"] == "CSRF validation failed."
            payloads = [
                ("POST", f"/api/requests/{request_id}/follow-ups", b"{"),
                ("POST", f"/api/requests/{request_id}/follow-ups", b""),
                (
                    "POST",
                    f"/api/requests/{request_id}/follow-ups",
                    b'{"assigned_user_id":"nope","description":"x","due_date":"2027-07-15","status":"Pending"}',
                ),
                ("PATCH", f"/api/follow-ups/{followup_id}", b"{"),
                ("PATCH", f"/api/follow-ups/{followup_id}", b'{"not_a_field":1}'),
                ("POST", f"/api/follow-ups/{followup_id}/complete", b""),
                ("POST", f"/api/follow-ups/{followup_id}/complete", b'{"completion_note":1}'),
                ("POST", f"/api/follow-ups/{followup_id}/cancel", b"{"),
                ("POST", f"/api/follow-ups/{SQLITE_TOO_BIG}/cancel", b"{"),
            ]
            for method, path, content in payloads:
                response = await _raw(client, layla, method, path, content=content)
                assert response.status_code == 403, (method, path, response.text)
                assert response.json()["detail"] == "Forbidden."
            assert _count("SELECT COUNT(*) FROM follow_ups") == 1
            assert _count(
                "SELECT COUNT(*) FROM follow_ups WHERE status = 'Pending'"
            ) == 1
        finally:
            await client.aclose()

    _run(_scenario)


def test_student_employee_forbidden_mutations_reject_before_validation() -> None:
    async def _scenario() -> None:
        _add_user(
            username="hessa.demo",
            role="staff",
            display_name="Hessa Demo",
            staff_label="Hessa",
        )
        _add_user(
            username="samira.employee.demo",
            role="student_employee",
            display_name="Samira Demo",
        )
        _add_user(
            username="omar.employee.demo",
            role="student_employee",
            display_name="Omar Demo Employee",
        )
        client = await _open_client()
        try:
            staff = await _caller(client, "hessa.demo", "staff")
            samira = await _caller(client, "samira.employee.demo", "student_employee")
            omar = await _caller(client, "omar.employee.demo", "student_employee")
            parent = await _staff_request(staff)
            request_id = int(parent["id"])
            own = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": samira.user_id,
                    "description": DESCRIPTION,
                    "due_date": DUE,
                },
            )
            hidden = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={
                    "assigned_user_id": omar.user_id,
                    "description": "Omar fictional follow-up",
                    "due_date": "2027-07-20",
                },
            )
            own_id = int(own.json()["id"])
            hidden_id = int(hidden.json()["id"])
            create_denied = await _raw(
                client,
                samira,
                "POST",
                f"/api/requests/{SQLITE_TOO_BIG}/follow-ups",
                content=b"{",
            )
            assert create_denied.status_code == 403
            edit_own = await _raw(
                client,
                samira,
                "PATCH",
                f"/api/follow-ups/{own_id}",
                content=b'{"status":"Completed"}',
            )
            assert edit_own.status_code == 403
            cancel_own = await _raw(
                client,
                samira,
                "POST",
                f"/api/follow-ups/{own_id}/cancel",
                content=b'{"reason":"no"}',
            )
            assert cancel_own.status_code == 403
            edit_hidden = await _raw(
                client,
                samira,
                "PATCH",
                f"/api/follow-ups/{hidden_id}",
                content=b"{",
            )
            assert edit_hidden.status_code == 404
            complete_hidden = await _raw(
                client,
                samira,
                "POST",
                f"/api/follow-ups/{hidden_id}/complete",
                content=b"{",
            )
            assert complete_hidden.status_code == 404
            assert edit_hidden.json() == complete_hidden.json()
            stored = await staff.request("GET", f"/api/requests/{request_id}/follow-ups")
            own_row = next(item for item in stored.json()["items"] if item["id"] == own_id)
            assert own_row["status"] == "Pending"
            assert own_row["description"] == DESCRIPTION
        finally:
            await client.aclose()

    _run(_scenario)


def test_followup_ids_reject_integers_outside_sqlite_range() -> None:
    async def _scenario() -> None:
        staff_id = _add_user(
            username="hessa.demo",
            role="staff",
            display_name="Hessa Demo",
            staff_label="Hessa",
        )
        client = await _open_client()
        try:
            staff = await _caller(client, "hessa.demo", "staff")
            parent = await _staff_request(staff)
            request_id = int(parent["id"])
            valid = {
                "assigned_user_id": staff_id,
                "description": DESCRIPTION,
                "due_date": DUE,
            }
            created = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json=valid,
            )
            assert created.status_code == 201
            before = _count("SELECT COUNT(*) FROM follow_ups")
            largest = await staff.request("PATCH", f"/api/follow-ups/{SQLITE_MAX}", json={"description": "x"})
            assert largest.status_code == 404
            too_big = await staff.request(
                "PATCH",
                f"/api/follow-ups/{SQLITE_TOO_BIG}",
                json={"description": "x"},
            )
            assert too_big.status_code == 422
            zero = await staff.request("GET", "/api/requests/0/follow-ups")
            negative = await staff.request(
                "POST",
                "/api/follow-ups/-1/cancel",
            )
            assert zero.status_code == 422
            assert negative.status_code == 422
            missing_request = await staff.request(
                "POST",
                f"/api/requests/{SQLITE_MAX}/follow-ups",
                json=valid,
            )
            assert missing_request.status_code == 404
            huge_request = await staff.request(
                "POST",
                f"/api/requests/{SQLITE_TOO_BIG}/follow-ups",
                json=valid,
            )
            assert huge_request.status_code == 422
            huge_assignee = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={**valid, "assigned_user_id": SQLITE_TOO_BIG},
            )
            assert huge_assignee.status_code == 422
            max_assignee = await staff.request(
                "POST",
                f"/api/requests/{request_id}/follow-ups",
                json={**valid, "assigned_user_id": SQLITE_MAX},
            )
            assert max_assignee.status_code == 422
            assert _count("SELECT COUNT(*) FROM follow_ups") == before
            filters = [
                {"assigned_user_id": SQLITE_TOO_BIG},
                {"assigned_user_id": 0},
                {"assigned_user_id": -1},
                {"request_id": SQLITE_TOO_BIG},
                {"request_id": 0},
                {"offset": -1},
                {"offset": SQLITE_TOO_BIG},
                {"limit": 0},
                {"limit": SQLITE_TOO_BIG},
            ]
            for params in filters:
                response = await staff.request("GET", "/api/follow-ups", params=params)
                assert response.status_code == 422, (params, response.text)
            max_filter = await staff.request(
                "GET",
                "/api/follow-ups",
                params={"assigned_user_id": SQLITE_MAX, "request_id": SQLITE_MAX, "offset": SQLITE_MAX},
            )
            assert max_filter.status_code == 200, max_filter.text
            assert max_filter.json()["items"] == []
            assert max_filter.json()["total"] == 0
        finally:
            await client.aclose()

    _run(_scenario)
