"""Role, session, CSRF, and CORS tests. Accounts and rows are fictional."""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Iterator
from datetime import timedelta

import httpx
import pytest
from fastapi.routing import APIRoute
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app import auth as auth_module
from app import database
from app.auth import LOGIN_FAILURE_DETAIL
from app.config import COOKIE_NAME
from app.main import app, lifespan
from app.models import User, UserSession, utc_now
from app.passwords import dummy_password_hash, hash_password
from app.schemas import RequestReadStaff, RequestReadStudent, RequestReadStudentEmployee

PASSWORD = "test-password-value"
REQUEST_BODY = {
    "student_name": "Fictional Student",
    "student_id": "00012345",
    "student_contact": "fictional.student@example.test",
    "category": "General Student Life Inquiries",
    "subject": "Fictional question",
    "description": "Fictional inquiry used only by the automated test suite.",
}
PUBLIC_ROUTES = {
    ("GET", "/api/health"),
    ("POST", "/api/auth/login"),
    ("GET", "/docs"),
    ("GET", "/redoc"),
    ("GET", "/openapi.json"),
    ("GET", "/docs/oauth2-redirect"),
}


@pytest.fixture(autouse=True)
def _isolated_database(database_url: str) -> Iterator[str]:
    yield database_url


def _run(scenario):
    async def _wrapped():
        async with lifespan(app):
            return await scenario()

    return asyncio.run(_wrapped())


def _add_user(
    *,
    username: str,
    role: str,
    display_name: str,
    staff_label: str | None = None,
    student_id: str | None = None,
    student_email: str | None = None,
    is_active: bool = True,
    password: str = PASSWORD,
) -> int:
    assert database.engine is not None
    with Session(database.engine) as session:
        user = User(
            username=username,
            display_name=display_name,
            role=role,
            staff_label=staff_label,
            student_id=student_id,
            student_email=student_email,
            password_hash=hash_password(password),
            is_active=is_active,
            created_at=utc_now(),
        )
        session.add(user)
        session.commit()
        return int(user.id)


class Caller:
    def __init__(self, client: httpx.AsyncClient, cookie: str, csrf: str, user_id: int, role: str):
        self.client = client
        self.cookie = cookie
        self.csrf = csrf
        self.user_id = user_id
        self.role = role

    async def request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, object] | None = None,
        params: dict[str, object] | None = None,
        headers: dict[str, str] | None = None,
        csrf: str | None = None,
        include_csrf: bool = True,
    ) -> httpx.Response:
        merged = {"Cookie": f"{COOKIE_NAME}={self.cookie}"}
        if headers:
            merged.update(headers)
        if method.upper() in {"POST", "PUT", "PATCH", "DELETE"} and include_csrf:
            merged.setdefault("X-CSRF-Token", self.csrf if csrf is None else csrf)
        response = await self.client.request(
            method,
            path,
            json=json,
            params=params,
            headers=merged,
        )
        await response.aread()
        return response


def _cookie_value(response: httpx.Response) -> str:
    header = response.headers["set-cookie"]
    return header.split(f"{COOKIE_NAME}=", 1)[1].split(";", 1)[0]


async def _login(
    client: httpx.AsyncClient,
    username: str,
    *,
    password: str = PASSWORD,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    response = await client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
        headers=headers,
    )
    await response.aread()
    return response


async def _open_client() -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url="http://testserver")


async def _caller(client: httpx.AsyncClient, username: str, role: str) -> Caller:
    response = await _login(client, username)
    assert response.status_code == 200, response.text
    body = response.json()
    client.cookies.clear()
    return Caller(
        client,
        _cookie_value(response),
        body["csrf_token"],
        int(body["id"]),
        role,
    )


def test_login_failures_are_generic_and_still_verify_a_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    real = auth_module.verify_password

    def spy(password_hash: str, password: str) -> bool:
        seen.append(password_hash)
        return real(password_hash, password)

    monkeypatch.setattr(auth_module, "verify_password", spy)

    async def _scenario() -> list[httpx.Response]:
        _add_user(
            username="layla.student.demo",
            role="student",
            display_name="Layla Demo Student",
        )
        _add_user(
            username="inactive.student.demo",
            role="student",
            display_name="Inactive Demo Student",
            is_active=False,
        )
        client = await _open_client()
        try:
            unknown = await _login(client, "missing.demo")
            wrong = await _login(client, "layla.student.demo", password="not-the-password")
            inactive = await _login(client, "inactive.student.demo")
            return [unknown, wrong, inactive]
        finally:
            await client.aclose()

    unknown, wrong, inactive = _run(_scenario)
    assert unknown.status_code == wrong.status_code == inactive.status_code == 401
    assert unknown.json() == wrong.json() == inactive.json() == {"detail": LOGIN_FAILURE_DETAIL}
    for response in (unknown, wrong, inactive):
        assert "set-cookie" not in response.headers
        assert PASSWORD not in response.text
        assert "$argon2" not in response.text
    assert seen[0] == dummy_password_hash()
    assert seen[1] != dummy_password_hash()
    assert seen[2] != dummy_password_hash()
    assert database.engine is not None
    with database.engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM sessions")).scalar_one() == 0


def test_login_cookie_flags_and_secrets_stay_out_of_json(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _scenario() -> tuple[httpx.Response, httpx.Response]:
        _add_user(
            username="hessa.demo",
            role="staff",
            display_name="Hessa Demo",
            staff_label="Hessa",
        )
        client = await _open_client()
        try:
            plain = await _login(client, "hessa.demo")
            return plain, plain
        finally:
            await client.aclose()

    plain, _same = _run(_scenario)
    header = plain.headers["set-cookie"]
    assert "HttpOnly" in header
    assert "SameSite=lax" in header
    assert "Path=/" in header
    assert "Secure" not in header.split(";", 1)[1]
    body = plain.json()
    token = _cookie_value(plain)
    assert token not in plain.text
    assert PASSWORD not in plain.text
    assert "$argon2" not in plain.text
    assert body["staff_label"] == "Hessa"
    assert "password" not in body
    assert "password_hash" not in body
    assert "token_hash" not in body
    assert database.engine is not None
    with database.engine.connect() as connection:
        stored = connection.execute(text("SELECT token_hash, csrf_token FROM sessions")).one()
    assert stored.token_hash != token
    assert stored.token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert stored.csrf_token == body["csrf_token"]
    assert token not in stored.token_hash

    monkeypatch.setenv("AUK_COOKIE_SECURE", "true")

    async def _secure() -> str:
        client = await _open_client()
        try:
            response = await _login(client, "hessa.demo")
            return response.headers["set-cookie"]
        finally:
            await client.aclose()

    secure_header = _run(_secure)
    assert "Secure" in secure_header
    assert "HttpOnly" in secure_header
    assert "SameSite=lax" in secure_header


def test_login_rotates_the_presented_session() -> None:
    async def _scenario() -> tuple[int, int]:
        _add_user(username="omar.student.demo", role="student", display_name="Omar Demo Student")
        client = await _open_client()
        try:
            first = await _login(client, "omar.student.demo")
            first_cookie = _cookie_value(first)
            second = await _login(
                client,
                "omar.student.demo",
                headers={"Cookie": f"{COOKIE_NAME}={first_cookie}"},
            )
            second_cookie = _cookie_value(second)
            stale = await client.get("/api/auth/me", headers={"Cookie": f"{COOKIE_NAME}={first_cookie}"})
            await stale.aread()
            current = await client.get(
                "/api/auth/me",
                headers={"Cookie": f"{COOKIE_NAME}={second_cookie}"},
            )
            await current.aread()
            return stale.status_code, current.status_code
        finally:
            await client.aclose()

    stale, current = _run(_scenario)
    assert stale == 401
    assert current == 200
    assert database.engine is not None
    with Session(database.engine) as session:
        rows = session.scalars(select(UserSession)).all()
    assert len(rows) == 2
    assert sum(row.revoked_at is not None for row in rows) == 1


def test_logout_requires_csrf_then_revokes_the_session() -> None:
    async def _scenario() -> tuple[int, int, int]:
        _add_user(username="layla.student.demo", role="student", display_name="Layla Demo Student")
        client = await _open_client()
        try:
            caller = await _caller(client, "layla.student.demo", "student")
            blocked = await caller.request("POST", "/api/auth/logout", include_csrf=False)
            still = await caller.request("GET", "/api/auth/me")
            done = await caller.request("POST", "/api/auth/logout")
            return blocked.status_code, still.status_code, done.status_code, done.headers.get("set-cookie", "")
        finally:
            await client.aclose()

    blocked, still, done, cleared = _run(_scenario)
    assert blocked == 403
    assert still == 200
    assert done == 204
    assert "Max-Age=0" in cleared
    assert database.engine is not None
    with Session(database.engine) as session:
        row = session.scalars(select(UserSession)).one()
    assert row.revoked_at is not None


def _revoked_cookie_is_rejected():
    async def _scenario() -> int:
        _add_user(username="layla.student.demo", role="student", display_name="Layla Demo Student")
        client = await _open_client()
        try:
            caller = await _caller(client, "layla.student.demo", "student")
            await caller.request("POST", "/api/auth/logout")
            again = await caller.request("GET", "/api/auth/me")
            return again.status_code
        finally:
            await client.aclose()

    return _scenario


def test_revoked_cookie_is_rejected() -> None:
    assert _run(_revoked_cookie_is_rejected()) == 401


def test_expired_session_is_rejected_and_removed() -> None:
    async def _scenario() -> int:
        _add_user(username="layla.student.demo", role="student", display_name="Layla Demo Student")
        client = await _open_client()
        try:
            caller = await _caller(client, "layla.student.demo", "student")
            assert database.engine is not None
            with database.engine.begin() as connection:
                connection.execute(text("UPDATE sessions SET expires_at = :stamp"), {"stamp": "2000-01-01 00:00:00"})
            response = await caller.request("GET", "/api/auth/me")
            with database.engine.connect() as connection:
                remaining = connection.execute(text("SELECT COUNT(*) FROM sessions")).scalar_one()
            assert remaining == 0
            return response.status_code
        finally:
            await client.aclose()

    assert _run(_scenario) == 401


def test_session_expires_when_the_clock_moves(monkeypatch: pytest.MonkeyPatch) -> None:
    original = auth_module.utc_now

    async def _scenario() -> int:
        _add_user(username="layla.student.demo", role="student", display_name="Layla Demo Student")
        client = await _open_client()
        try:
            caller = await _caller(client, "layla.student.demo", "student")
            monkeypatch.setattr(auth_module, "utc_now", lambda: original() + timedelta(hours=9))
            response = await caller.request("GET", "/api/auth/me")
            return response.status_code
        finally:
            await client.aclose()

    assert _run(_scenario) == 401


def test_idle_timeout_rejects_a_stale_session(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUK_SESSION_IDLE_TIMEOUT_SECONDS", "60")

    async def _scenario() -> int:
        _add_user(username="layla.student.demo", role="student", display_name="Layla Demo Student")
        client = await _open_client()
        try:
            caller = await _caller(client, "layla.student.demo", "student")
            assert database.engine is not None
            with database.engine.begin() as connection:
                connection.execute(
                    text("UPDATE sessions SET last_seen_at = :stamp"),
                    {"stamp": "2000-01-01 00:00:00"},
                )
            response = await caller.request("GET", "/api/auth/me")
            return response.status_code
        finally:
            await client.aclose()

    assert _run(_scenario) == 401


def test_inactive_account_session_is_revoked_immediately() -> None:
    async def _scenario() -> int:
        user_id = _add_user(
            username="layla.student.demo",
            role="student",
            display_name="Layla Demo Student",
        )
        client = await _open_client()
        try:
            caller = await _caller(client, "layla.student.demo", "student")
            assert database.engine is not None
            with database.engine.begin() as connection:
                connection.execute(
                    text("UPDATE users SET is_active = 0 WHERE id = :user_id"),
                    {"user_id": user_id},
                )
            response = await caller.request("GET", "/api/auth/me")
            with Session(database.engine) as session:
                row = session.scalars(select(UserSession)).one()
            assert row.revoked_at is not None
            return response.status_code
        finally:
            await client.aclose()

    assert _run(_scenario) == 401


def test_me_returns_csrf_and_staff_label_only_for_staff() -> None:
    async def _scenario() -> tuple[dict[str, object], dict[str, object]]:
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
            student = await _caller(client, "layla.student.demo", "student")
            staff_me = await staff.request("GET", "/api/auth/me")
            student_me = await student.request("GET", "/api/auth/me")
            assert staff_me.json()["csrf_token"] == staff.csrf
            return staff_me.json(), student_me.json()
        finally:
            await client.aclose()

    staff_body, student_body = _run(_scenario)
    assert staff_body["role"] == "staff"
    assert staff_body["staff_label"] == "Hessa"
    assert "student_id" not in staff_body
    assert "student_email" not in staff_body
    assert set(student_body) == {
        "id",
        "username",
        "display_name",
        "role",
        "csrf_token",
        "student_id",
        "student_email",
    }
    assert "staff_label" not in student_body
    assert student_body["role"] == "student"
    assert student_body["student_id"] == "DEMO-2026-001"
    assert student_body["student_email"] == "layla.demo@example.com"


def test_csrf_missing_wrong_and_valid_and_untrusted_origin() -> None:
    async def _scenario() -> list[int]:
        _add_user(
            username="hessa.demo",
            role="staff",
            display_name="Hessa Demo",
            staff_label="Hessa",
        )
        client = await _open_client()
        try:
            staff = await _caller(client, "hessa.demo", "staff")
            missing = await staff.request("POST", "/api/requests", json=REQUEST_BODY, include_csrf=False)
            wrong = await staff.request(
                "POST",
                "/api/requests",
                json=REQUEST_BODY,
                csrf="not-the-token",
            )
            evil = await staff.request(
                "POST",
                "/api/requests",
                json=REQUEST_BODY,
                headers={"Origin": "http://evil.example"},
            )
            login_evil = await _login(
                client,
                "hessa.demo",
                headers={"Origin": "http://evil.example"},
            )
            created = await staff.request("POST", "/api/requests", json=REQUEST_BODY)
            no_origin = await staff.request(
                "PATCH",
                f"/api/requests/{created.json()['id']}/status",
                json={"status": "Pending"},
            )
            return [
                missing.status_code,
                wrong.status_code,
                evil.status_code,
                login_evil.status_code,
                created.status_code,
                no_origin.status_code,
            ]
        finally:
            await client.aclose()

    assert _run(_scenario) == [403, 403, 403, 403, 201, 200]


def test_cors_allows_the_vite_origin_and_rejects_others() -> None:
    async def _scenario() -> tuple[httpx.Response, httpx.Response, httpx.Response]:
        client = await _open_client()
        try:
            allowed = await client.get("/api/health", headers={"Origin": "http://127.0.0.1:5173"})
            await allowed.aread()
            denied = await client.get("/api/health", headers={"Origin": "http://evil.example"})
            await denied.aread()
            preflight = await client.options(
                "/api/requests",
                headers={
                    "Origin": "http://localhost:5173",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "X-CSRF-Token, Content-Type",
                },
            )
            await preflight.aread()
            return allowed, denied, preflight
        finally:
            await client.aclose()

    allowed, denied, preflight = _run(_scenario)
    assert allowed.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
    assert allowed.headers["access-control-allow-credentials"] == "true"
    assert "access-control-allow-origin" not in denied.headers
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"
    allow_headers = preflight.headers["access-control-allow-headers"].lower()
    assert "x-csrf-token" in allow_headers
    assert preflight.headers["access-control-allow-origin"] != "*"
    assert "*" not in preflight.headers["access-control-allow-methods"].split(",")


def test_every_non_public_route_requires_auth() -> None:
    discovered: list[tuple[str, str]] = []
    for route in app.routes:
        routes = [route]
        original = getattr(route, "original_router", None)
        if original is not None:
            routes = list(original.routes)
        for candidate in routes:
            if not isinstance(candidate, APIRoute):
                continue
            for method in sorted(candidate.methods):
                if method in {"HEAD", "OPTIONS"}:
                    continue
                discovered.append((method, candidate.path))

    assert ("GET", "/api/health") in discovered
    assert ("POST", "/api/auth/login") in discovered
    assert ("GET", "/api/requests") in discovered
    assert ("PATCH", "/api/requests/{request_id}/note") in discovered

    bodies = {
        ("POST", "/api/requests"): REQUEST_BODY,
        ("PATCH", "/api/requests/{request_id}/assignment"): {"assigned_to": "Hessa"},
        ("PATCH", "/api/requests/{request_id}/note"): {"clarification_note": "Fictional note"},
        ("PATCH", "/api/requests/{request_id}/status"): {"status": "Pending"},
        ("POST", "/api/auth/logout"): {},
        ("POST", "/api/requests/{request_id}/follow-ups"): {
            "assigned_user_id": 1,
            "description": "Fictional follow-up",
            "due_date": "2026-12-01",
        },
        ("PATCH", "/api/follow-ups/{followup_id}"): {"description": "Fictional follow-up"},
        ("POST", "/api/follow-ups/{followup_id}/complete"): {
            "completion_note": "Fictional completion note",
        },
        ("POST", "/api/follow-ups/{followup_id}/cancel"): {},
    }

    async def _scenario() -> list[tuple[str, str, int]]:
        client = await _open_client()
        failures: list[tuple[str, str, int]] = []
        try:
            for method, path in discovered:
                if (method, path) in PUBLIC_ROUTES:
                    continue
                concrete = path.replace("{request_id}", "1").replace("{followup_id}", "1")
                response = await client.request(method, concrete, json=bodies.get((method, path)))
                await response.aread()
                if response.status_code != 401:
                    failures.append((method, concrete, response.status_code))
            return failures
        finally:
            await client.aclose()

    assert _run(_scenario) == []


def test_role_matrix_ownership_and_hidden_note() -> None:
    async def _scenario() -> None:
        _add_user(username="hessa.demo", role="staff", display_name="Hessa Demo", staff_label="Hessa")
        _add_user(username="fay.demo", role="staff", display_name="Fay Demo", staff_label="Fay")
        _add_user(
            username="samira.employee.demo",
            role="student_employee",
            display_name="Samira Demo (Student Employee)",
        )
        _add_user(
            username="layla.student.demo",
            role="student",
            display_name="Layla Demo Student",
            student_id="DEMO-2026-001",
            student_email="layla.demo@example.com",
        )
        _add_user(username="omar.student.demo", role="student", display_name="Omar Demo Student")
        client = await _open_client()
        try:
            staff = await _caller(client, "hessa.demo", "staff")
            employee = await _caller(client, "samira.employee.demo", "student_employee")
            layla = await _caller(client, "layla.student.demo", "student")
            omar = await _caller(client, "omar.student.demo", "student")

            rejected_owner = await layla.request(
                "POST",
                "/api/requests",
                json={**REQUEST_BODY, "owner_user_id": 1, "actor": "demo-system"},
            )
            assert rejected_owner.status_code == 422
            student_body = {
                "category": REQUEST_BODY["category"],
                "subject": "Layla fictional request",
                "description": REQUEST_BODY["description"],
            }
            owned = await layla.request("POST", "/api/requests", json=student_body)
            assert owned.status_code == 201
            owned_body = owned.json()
            assert owned_body["student_name"] == "Layla Demo Student"
            assert owned_body["student_id"] == "DEMO-2026-001"
            assert owned_body["student_contact"] == "layla.demo@example.com"
            assert "clarification_note" not in owned_body
            assert "assigned_to" not in owned_body
            assert "owner_user_id" not in owned_body
            owned_id = int(owned_body["id"])
            assert database.engine is not None
            with database.engine.connect() as connection:
                owner = connection.execute(
                    text("SELECT owner_user_id FROM requests WHERE id = :request_id"),
                    {"request_id": owned_id},
                ).scalar_one()
                created_actor = connection.execute(
                    text(
                        "SELECT actor, actor_type, actor_user_id FROM request_events "
                        "WHERE request_id = :request_id AND event_type = 'created'"
                    ),
                    {"request_id": owned_id},
                ).one()
            assert owner == layla.user_id
            assert created_actor == ("layla.student.demo", "user", layla.user_id)

            staff_extra = await staff.request(
                "POST",
                "/api/requests",
                json={**REQUEST_BODY, "owner_user_id": layla.user_id, "actor_user_id": staff.user_id},
            )
            assert staff_extra.status_code == 422
            staff_created = await staff.request(
                "POST",
                "/api/requests",
                json={**REQUEST_BODY, "subject": "Staff intake", "student_id": "00022222"},
            )
            assert staff_created.status_code == 201
            assert staff_created.json()["owner_user_id"] is None
            assert staff_created.json()["clarification_note"] is None
            intake_id = int(staff_created.json()["id"])

            employee_create = await employee.request("POST", "/api/requests", json=REQUEST_BODY)
            assert employee_create.status_code == 403

            noted = await staff.request(
                "PATCH",
                f"/api/requests/{owned_id}/note",
                json={"clarification_note": "Staff-only fictional note"},
            )
            assert noted.status_code == 200
            assert noted.json()["clarification_note"] == "Staff-only fictional note"

            for caller, expected in (
                (employee, 403),
                (layla, 403),
                (omar, 403),
            ):
                status_response = await caller.request(
                    "PATCH",
                    f"/api/requests/{owned_id}/status",
                    json={"status": "Pending"},
                )
                note_response = await caller.request(
                    "PATCH",
                    f"/api/requests/{owned_id}/note",
                    json={"clarification_note": "should not stick"},
                )
                assert status_response.status_code == expected
                assert note_response.status_code == expected

            assigned = await employee.request(
                "PATCH",
                f"/api/requests/{owned_id}/assignment",
                json={"assigned_to": "Hessa"},
            )
            assert assigned.status_code == 200
            assigned_body = assigned.json()
            assert "clarification_note" not in assigned_body
            assert assigned_body["assigned_to"] == "Hessa"
            assert assigned_body["assignee_display_name"] == "Hessa Demo"
            assert assigned_body["status"] == "In Progress"
            reassigned = await employee.request(
                "PATCH",
                f"/api/requests/{owned_id}/assignment",
                json={"assigned_to": "Fay"},
            )
            assert reassigned.status_code == 200
            assert reassigned.json()["assigned_to"] == "Fay"
            assert "clarification_note" not in reassigned.json()
            cleared = await employee.request(
                "PATCH",
                f"/api/requests/{intake_id}/assignment",
                json={"assigned_to": "Hessa"},
            )
            assert cleared.status_code == 200
            unassigned = await employee.request(
                "PATCH",
                f"/api/requests/{intake_id}/assignment",
                json={"assigned_to": None},
            )
            assert unassigned.status_code == 200
            assert unassigned.json()["assigned_to"] is None

            student_assign = await layla.request(
                "PATCH",
                f"/api/requests/{owned_id}/assignment",
                json={"assigned_to": "Anas"},
            )
            assert student_assign.status_code == 403

            with database.engine.connect() as connection:
                assignment_actor = connection.execute(
                    text(
                        "SELECT actor, actor_user_id FROM request_events "
                        "WHERE request_id = :request_id AND event_type = 'assignment_changed' "
                        "ORDER BY id DESC LIMIT 1"
                    ),
                    {"request_id": owned_id},
                ).one()
            assert assignment_actor == ("samira.employee.demo", employee.user_id)

            layla_list = await layla.request("GET", "/api/requests")
            assert layla_list.status_code == 200
            assert [item["id"] for item in layla_list.json()["items"]] == [owned_id]
            assert "clarification_note" not in layla_list.json()["items"][0]
            omar_detail = await omar.request("GET", f"/api/requests/{owned_id}")
            assert omar_detail.status_code == 404
            assert omar_detail.json()["detail"] == "Request not found"
            omar_activity = await omar.request("GET", f"/api/requests/{owned_id}/activity")
            assert omar_activity.status_code == 404
            missing = await omar.request("GET", "/api/requests/99999")
            assert missing.status_code == 404
            assert missing.json() == omar_detail.json()

            employee_detail = await employee.request("GET", f"/api/requests/{owned_id}")
            assert employee_detail.status_code == 200
            assert "clarification_note" not in employee_detail.json()
            employee_list = await employee.request("GET", "/api/requests")
            assert employee_list.json()["total"] == 2
            assert all("clarification_note" not in item for item in employee_list.json()["items"])

            staff_detail = await staff.request("GET", f"/api/requests/{owned_id}")
            assert staff_detail.json()["clarification_note"] == "Staff-only fictional note"
            assert staff_detail.json()["assigned_to"] == "Fay"

            layla_activity = await layla.request("GET", f"/api/requests/{owned_id}/activity")
            assert layla_activity.status_code == 200
            layla_events = layla_activity.json()["items"]
            assert [item["event_type"] for item in layla_events] == ["created", "status_changed"]
            for item in layla_events:
                assert "actor" not in item
                assert "actor_user_id" not in item
                assert "Fay" not in str(item)
                assert "Hessa" not in str(item)
                assert "Staff-only" not in str(item)

            employee_activity = await employee.request("GET", f"/api/requests/{owned_id}/activity")
            employee_types = [item["event_type"] for item in employee_activity.json()["items"]]
            assert "assignment_changed" in employee_types
            assert all("actor_user_id" not in item for item in employee_activity.json()["items"])
            assert all("Staff-only" not in str(item) for item in employee_activity.json()["items"])

            staff_activity = await staff.request("GET", f"/api/requests/{owned_id}/activity")
            assert any(item["actor_user_id"] == employee.user_id for item in staff_activity.json()["items"])

            historical_id = _insert_historical_request()
            staff_historical = await staff.request("GET", f"/api/requests/{historical_id}")
            assert staff_historical.status_code == 200
            assert staff_historical.json()["owner_user_id"] is None
            assert staff_historical.json()["assigned_to"] == "Nouriah"
            employee_historical = await employee.request("GET", f"/api/requests/{historical_id}")
            assert employee_historical.status_code == 200
            assert "clarification_note" not in employee_historical.json()
            assert "Historical staff note" not in employee_historical.text
            layla_historical = await layla.request("GET", f"/api/requests/{historical_id}")
            assert layla_historical.status_code == 404
            layla_again = await layla.request("GET", "/api/requests")
            assert historical_id not in [item["id"] for item in layla_again.json()["items"]]
            history = await staff.request("GET", f"/api/requests/{historical_id}/activity")
            assert history.json()["items"][0]["actor"] == "demo-system"
            assert history.json()["items"][0]["actor_type"] == "system"
            assert history.json()["items"][0]["actor_user_id"] is None
            employee_history = await employee.request("GET", f"/api/requests/{historical_id}/activity")
            assert employee_history.json()["items"][0]["actor"] == "demo-system"
            assert "actor_user_id" not in employee_history.json()["items"][0]

            filtered = await layla.request(
                "GET",
                "/api/requests",
                params={"q": "Layla fictional", "status": "In Progress", "limit": 1, "offset": 0},
            )
            assert filtered.status_code == 200
            assert filtered.json()["total"] == 1
            assert filtered.json()["limit"] == 1
            assert [item["id"] for item in filtered.json()["items"]] == [owned_id]
        finally:
            await client.aclose()

    _run(_scenario)
    assert "clarification_note" not in RequestReadStudent.model_fields
    assert "clarification_note" not in RequestReadStudentEmployee.model_fields
    assert "clarification_note" in RequestReadStaff.model_fields


def _insert_historical_request() -> int:
    assert database.engine is not None
    with database.engine.begin() as connection:
        connection.execute(
            text(
                """
                INSERT INTO requests (
                    student_name, student_id, student_contact, category, subject,
                    description, status, assigned_to, clarification_note, owner_user_id,
                    created_at, updated_at
                ) VALUES (
                    'Fictional Historical Student', '00077777', 'historical.student@example.test',
                    'Other Requests', 'Historical fictional row',
                    'Unowned row from before accounts existed.',
                    'Pending', 'Nouriah', 'Historical staff note', NULL,
                    '2025-01-01 00:00:00.000000', '2025-01-02 00:00:00.000000'
                )
                """
            )
        )
        request_id = connection.execute(text("SELECT last_insert_rowid()")).scalar_one()
        connection.execute(
            text(
                """
                INSERT INTO request_events (
                    request_id, event_type, previous_value, new_value, actor,
                    actor_type, actor_user_id, created_at
                ) VALUES (
                    :request_id, 'created', NULL, 'New', 'demo-system',
                    'system', NULL, '2025-01-01 00:00:00.000000'
                )
                """
            ),
            {"request_id": request_id},
        )
    return int(request_id)


def test_staff_status_change_records_the_authenticated_actor() -> None:
    async def _scenario() -> None:
        _add_user(username="hessa.demo", role="staff", display_name="Hessa Demo", staff_label="Hessa")
        client = await _open_client()
        try:
            staff = await _caller(client, "hessa.demo", "staff")
            created = await staff.request("POST", "/api/requests", json=REQUEST_BODY)
            updated = await staff.request(
                "PATCH",
                f"/api/requests/{created.json()['id']}/status",
                json={"status": "Resolved"},
            )
            assert updated.status_code == 200
            assert database.engine is not None
            with database.engine.connect() as connection:
                actor = connection.execute(
                    text(
                        "SELECT actor, actor_type, actor_user_id FROM request_events "
                        "WHERE event_type = 'status_changed'"
                    )
                ).one()
            assert actor == ("hessa.demo", "user", staff.user_id)
        finally:
            await client.aclose()

    _run(_scenario)
