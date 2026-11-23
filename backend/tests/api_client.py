"""HTTP helper that signs existing request tests in as one staff account.

The account is fictional and exists only in the temporary database for that
test. State-changing calls send the session cookie and ``X-CSRF-Token``.
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from app import database
from app.config import COOKIE_NAME
from app.main import app, lifespan
from app.models import User, utc_now
from app.passwords import hash_password

STAFF_USERNAME = "staff.demo"
STAFF_PASSWORD = "staff-demo-password"
STAFF_DISPLAY_NAME = "Staff Demo"
_UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
_state: dict[str, Any] = {"cookie": None, "csrf": None, "user_id": None}


def staff_user_id() -> int:
    user_id = _state["user_id"]
    assert isinstance(user_id, int)
    return user_id


async def _raw(
    method: str,
    path: str,
    *,
    json: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.request(method, path, json=json, headers=headers)
        await response.aread()
        return response


async def _bootstrap_staff() -> None:
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    assert database.engine is not None
    with Session(database.engine) as session:
        user = session.scalar(select(User).where(User.username == STAFF_USERNAME))
        if user is None:
            user = User(
                username=STAFF_USERNAME,
                display_name=STAFF_DISPLAY_NAME,
                role="staff",
                staff_label="Hessa",
                password_hash=hash_password(STAFF_PASSWORD),
                is_active=True,
                created_at=utc_now(),
            )
            session.add(user)
            session.commit()
        _state["user_id"] = user.id

    response = await _raw(
        "POST",
        "/api/auth/login",
        json={"username": STAFF_USERNAME, "password": STAFF_PASSWORD},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["username"] == STAFF_USERNAME
    assert "password" not in body
    token = _cookie_value(response)
    assert token not in response.text
    _state["cookie"] = token
    _state["csrf"] = body["csrf_token"]


def _cookie_value(response: httpx.Response) -> str:
    header = response.headers.get("set-cookie", "")
    prefix = f"{COOKIE_NAME}="
    assert prefix in header
    return header.split(prefix, 1)[1].split(";", 1)[0]


async def _request(
    method: str,
    path: str,
    *,
    json: dict[str, object] | None = None,
    params: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    merged = dict(headers or {})
    cookie = _state["cookie"]
    csrf = _state["csrf"]
    if cookie:
        merged.setdefault("Cookie", f"{COOKIE_NAME}={cookie}")
    if method.upper() in _UNSAFE and csrf:
        merged.setdefault("X-CSRF-Token", csrf)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.request(
            method,
            path,
            json=json,
            params=params,
            headers=merged,
        )
        await response.aread()
        return response


def _run(scenario):
    async def _wrapped():
        _state["cookie"] = None
        _state["csrf"] = None
        _state["user_id"] = None
        async with lifespan(app):
            await _bootstrap_staff()
            return await scenario()

    return asyncio.run(_wrapped())
