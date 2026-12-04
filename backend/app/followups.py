"""Follow-up queue for student-life requests.

Stored statuses are Pending, Completed, and Cancelled. Overdue, due today,
and upcoming are computed from the due date and today's Asia/Kuwait calendar
date. A pending follow-up due today is not overdue. Upcoming is the pending
rows due from today through seven days ahead, so due today is included in
upcoming. All three are subsets of pending. Completed and cancelled are not.

Staff can view and change every follow-up. A student employee can view and
complete only follow-ups assigned to that account. Students cannot call these
routes. Creating, editing, completing, and cancelling do not change the
parent request's status. Description text and completion notes are stored on
the follow-up and are never copied into activity values.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.auth import FORBIDDEN_DETAIL, AuthContext, get_auth_context, require_mutation
from app.database import get_db
from app.models import (
    ACTOR_TYPE_USER,
    FollowUp,
    FollowUpStatus,
    RequestEvent,
    RequestEventType,
    StudentRequest,
    User,
    UserRole,
    utc_now,
)
from app.schemas import (
    SQLITE_INT_MAX,
    FollowUpAssigneeRead,
    FollowUpCancel,
    FollowUpComplete,
    FollowUpCreate,
    FollowUpListStatus,
    FollowUpRead,
    FollowUpUpdate,
)

router = APIRouter(tags=["follow-ups"])

KUWAIT_TIMEZONE = ZoneInfo("Asia/Kuwait")
UPCOMING_WINDOW_DAYS = 7
DEFAULT_PAGE_LIMIT = 20
MAX_PAGE_LIMIT = 100
CONFLICT_DETAIL = "Follow-up is no longer pending."
FOLLOWUP_NOT_FOUND = "Follow-up not found"
REQUEST_NOT_FOUND = "Request not found"
ASSIGNEE_DETAIL = "Assignee must be an active staff or student-employee account."
DATE_RANGE_DETAIL = "due_from must be on or before due_to."
SUMMARY_OVERLAPS = (
    "overdue, due_today, and upcoming are subsets of pending. "
    "due_today is included in upcoming. "
    "overdue does not overlap due_today or upcoming. "
    "completed and cancelled are separate from pending. "
    "upcoming is a pending follow-up due from today through 7 days ahead, "
    "inclusive, on the Asia/Kuwait calendar. A pending follow-up due today "
    "is not overdue."
)
_OPERATIONAL_ROLES = {UserRole.STAFF.value, UserRole.STUDENT_EMPLOYEE.value}
_ASSIGNEE_ROLES = {UserRole.STAFF.value, UserRole.STUDENT_EMPLOYEE.value}


def kuwait_today(now: datetime | None = None) -> date:
    """Calendar date in Asia/Kuwait for ``now`` (default: current UTC time).

    Kuwait is UTC+3 with no daylight-saving shift. At 21:00 UTC the Kuwait
    date has already rolled to the next day. A naive datetime is treated as UTC.
    """
    current = utc_now() if now is None else now
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(KUWAIT_TIMEZONE).date()


def _forbidden() -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=FORBIDDEN_DETAIL)


def _followup_not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=FOLLOWUP_NOT_FOUND)


def _request_not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=REQUEST_NOT_FOUND)


def _conflict() -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=CONFLICT_DETAIL)


def _unprocessable(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=detail)


def _validation_error(exc: ValidationError) -> RequestValidationError:
    return RequestValidationError(exc.errors())


def _require_reader(auth: AuthContext) -> None:
    if auth.role not in _OPERATIONAL_ROLES:
        raise _forbidden()


def _require_staff(auth: AuthContext) -> None:
    if auth.role != UserRole.STAFF.value:
        raise _forbidden()


def _require_db_id(value: int, loc: tuple[str, ...]) -> None:
    """Reject ids SQLite cannot store before they reach the database.

    ``2**63 - 1`` is the largest signed integer SQLite accepts. Zero and
    negative values are not ids. A non-numeric path is already HTTP 422 from
    the router, before this runs.
    """
    if isinstance(value, bool) or not isinstance(value, int) or value < 1 or value > SQLITE_INT_MAX:
        raise RequestValidationError(
            [
                {
                    "type": "int_parsing_size",
                    "loc": loc,
                    "msg": "Input should be an integer from 1 to 9223372036854775807",
                    "input": value,
                }
            ]
        )


def _request_body_schema(model: type[BaseModel], *, required: bool) -> dict[str, object]:
    """Document a JSON body without letting FastAPI validate it first.

    Role and resource checks run in the handler before the body is read.
    Declaring the model as a parameter would return HTTP 422 for a forbidden
    role. ``openapi_extra`` only affects the schema.
    """
    return {
        "requestBody": {
            "required": required,
            "content": {
                "application/json": {"schema": model.model_json_schema()}
            },
        }
    }


def _before_pending_transition(followup: FollowUp, auth: AuthContext) -> None:
    """Hook immediately before the conditional update. Tests use it for races."""
    del followup, auth


async def _read_json_object(request: Request, *, allow_empty: bool = False) -> dict[str, object]:
    raw_body = await request.body()
    if raw_body == b"":
        if allow_empty:
            return {}
        raise RequestValidationError(
            [
                {
                    "type": "missing",
                    "loc": ("body",),
                    "msg": "Field required",
                    "input": None,
                }
            ]
        )
    try:
        raw = await request.json()
    except Exception as exc:
        raise RequestValidationError(
            [
                {
                    "type": "json_invalid",
                    "loc": ("body",),
                    "msg": "Input should be a JSON object.",
                    "input": None,
                }
            ]
        ) from exc
    if not isinstance(raw, dict):
        raise RequestValidationError(
            [
                {
                    "type": "model_attributes_type",
                    "loc": ("body",),
                    "msg": "Input should be an object.",
                    "input": raw,
                }
            ]
        )
    return raw


def _reject_explicit_nulls(payload: BaseModel) -> None:
    for name in payload.model_fields_set:
        if getattr(payload, name) is None:
            raise RequestValidationError(
                [
                    {
                        "type": "value_error",
                        "loc": ("body", name),
                        "msg": "Value cannot be null",
                        "input": None,
                    }
                ]
            )


def _as_date(value: date | datetime | str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _eligible_assignee(db: Session, user_id: int) -> User | None:
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.role not in _ASSIGNEE_ROLES:
        return None
    return user


def _require_assignee(db: Session, user_id: int) -> User:
    user = _eligible_assignee(db, user_id)
    if user is None:
        raise _unprocessable(ASSIGNEE_DETAIL)
    return user


def _load_users(db: Session, user_ids: set[int]) -> dict[int, User]:
    if not user_ids:
        return {}
    rows = db.scalars(select(User).where(User.id.in_(user_ids))).all()
    return {row.id: row for row in rows}


def _is_overdue(row: FollowUp, today: date) -> bool:
    return row.status == FollowUpStatus.PENDING.value and _as_date(row.due_date) < today


def _is_due_today(row: FollowUp, today: date) -> bool:
    return row.status == FollowUpStatus.PENDING.value and _as_date(row.due_date) == today


def _present(row: FollowUp, users: dict[int, User], today: date) -> dict[str, object]:
    assignee = users.get(row.assigned_user_id)
    body = FollowUpRead(
        id=row.id,
        request_id=row.request_id,
        assigned_user_id=row.assigned_user_id,
        assignee_display_name=None if assignee is None else assignee.display_name,
        assignee_username=None if assignee is None else assignee.username,
        assignee_role=None if assignee is None else assignee.role,
        description=row.description,
        due_date=_as_date(row.due_date),
        status=FollowUpStatus(row.status),
        is_overdue=_is_overdue(row, today),
        is_due_today=_is_due_today(row, today),
        created_by_user_id=row.created_by_user_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
        completed_at=row.completed_at,
        completed_by_user_id=row.completed_by_user_id,
        completion_note=row.completion_note,
    )
    return body.model_dump(mode="json")


def _present_many(db: Session, rows: list[FollowUp], today: date) -> list[dict[str, object]]:
    users = _load_users(db, {row.assigned_user_id for row in rows})
    return [_present(row, users, today) for row in rows]


def _visible_followup(db: Session, followup_id: int, auth: AuthContext) -> FollowUp:
    """Return the row, or 404 when it is missing or hidden from this account.

    A student employee who asks for a follow-up assigned to someone else gets
    the same 404 as a missing id.
    """
    _require_reader(auth)
    row = db.get(FollowUp, followup_id)
    if row is None:
        raise _followup_not_found()
    if auth.role == UserRole.STUDENT_EMPLOYEE.value and row.assigned_user_id != auth.user_id:
        raise _followup_not_found()
    return row


def _visible_request(db: Session, request_id: int, auth: AuthContext) -> StudentRequest:
    _require_reader(auth)
    record = db.get(StudentRequest, request_id)
    if record is None:
        raise _request_not_found()
    return record


def _add_event(
    db: Session,
    *,
    followup: FollowUp,
    event_type: RequestEventType,
    previous_value: str | None,
    new_value: str | None,
    created_at: datetime,
    auth: AuthContext,
) -> None:
    db.add(
        RequestEvent(
            request_id=followup.request_id,
            followup_id=followup.id,
            event_type=event_type.value,
            previous_value=previous_value,
            new_value=new_value,
            actor=auth.username,
            actor_type=ACTOR_TYPE_USER,
            actor_user_id=auth.user_id,
            created_at=created_at,
        )
    )


def _transition_pending(
    db: Session,
    followup_id: int,
    values: dict[str, object],
    *,
    assigned_user_id: int | None = None,
) -> bool:
    """Update one pending row.

    ``assigned_user_id`` is set for a student employee so the assignment check
    is in the same ``UPDATE`` as the status check. A reassignment that commits
    first makes ``rowcount`` 0 and the previous assignee cannot complete.
    Staff pass ``None`` and can complete any pending row.
    """
    conditions = [
        FollowUp.id == followup_id,
        FollowUp.status == FollowUpStatus.PENDING.value,
    ]
    if assigned_user_id is not None:
        conditions.append(FollowUp.assigned_user_id == assigned_user_id)
    result = db.execute(
        update(FollowUp)
        .where(*conditions)
        .values(**values)
        .execution_options(synchronize_session="fetch")
    )
    return result.rowcount == 1


def _lost_transition(db: Session, followup_id: int, auth: AuthContext) -> None:
    """Map a zero-row conditional update to 404 or 409. No event is written.

    Rollback first so the re-read sees the committed row, not this attempt.
    A student employee who no longer holds the assignment gets the same 404
    as a missing id. A row they can still see is no longer pending: 409.
    """
    db.rollback()
    db.expire_all()
    current = db.get(FollowUp, followup_id)
    if current is None or (
        auth.role == UserRole.STUDENT_EMPLOYEE.value
        and current.assigned_user_id != auth.user_id
    ):
        raise _followup_not_found()
    raise _conflict()


def _scope_filters(auth: AuthContext) -> list[object]:
    if auth.role == UserRole.STUDENT_EMPLOYEE.value:
        return [FollowUp.assigned_user_id == auth.user_id]
    return []


def _status_filters(status_filter: str, today: date) -> list[object]:
    pending = FollowUp.status == FollowUpStatus.PENDING.value
    horizon = today + timedelta(days=UPCOMING_WINDOW_DAYS)
    if status_filter == FollowUpStatus.PENDING.value:
        return [pending]
    if status_filter == FollowUpStatus.COMPLETED.value:
        return [FollowUp.status == FollowUpStatus.COMPLETED.value]
    if status_filter == FollowUpStatus.CANCELLED.value:
        return [FollowUp.status == FollowUpStatus.CANCELLED.value]
    if status_filter == "overdue":
        return [pending, FollowUp.due_date < today]
    if status_filter == "due_today":
        return [pending, FollowUp.due_date == today]
    if status_filter == "upcoming":
        return [pending, FollowUp.due_date >= today, FollowUp.due_date <= horizon]
    raise _unprocessable("Unknown follow-up status filter.")


def _queue_filters(
    auth: AuthContext,
    *,
    status_filter: str | None,
    assigned_user_id: int | None,
    request_id: int | None,
    due_from: date | None,
    due_to: date | None,
    today: date,
) -> list[object]:
    filters = _scope_filters(auth)
    if assigned_user_id is not None:
        filters.append(FollowUp.assigned_user_id == assigned_user_id)
    if request_id is not None:
        filters.append(FollowUp.request_id == request_id)
    if due_from is not None:
        filters.append(FollowUp.due_date >= due_from)
    if due_to is not None:
        filters.append(FollowUp.due_date <= due_to)
    if status_filter is not None:
        filters.extend(_status_filters(status_filter, today))
    return filters


@router.get("/api/follow-ups/summary")
def followup_summary(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Count follow-ups visible to the caller.

    Staff counts are global. A student employee counts only follow-ups
    assigned to that account. ``overdue``, ``due_today``, and ``upcoming``
    overlap with ``pending`` as described in ``overlaps``.
    """
    _require_reader(auth)
    today = kuwait_today()
    horizon = today + timedelta(days=UPCOMING_WINDOW_DAYS)
    pending = FollowUp.status == FollowUpStatus.PENDING.value
    counts = db.execute(
        select(
            func.count().filter(pending),
            func.count().filter(pending, FollowUp.due_date < today),
            func.count().filter(pending, FollowUp.due_date == today),
            func.count().filter(
                pending,
                FollowUp.due_date >= today,
                FollowUp.due_date <= horizon,
            ),
            func.count().filter(FollowUp.status == FollowUpStatus.COMPLETED.value),
            func.count().filter(FollowUp.status == FollowUpStatus.CANCELLED.value),
        ).where(*_scope_filters(auth))
    ).one()
    pending_count, overdue, due_today, upcoming, completed, cancelled = (
        int(value or 0) for value in counts
    )
    return {
        "pending": pending_count,
        "overdue": overdue,
        "due_today": due_today,
        "upcoming": upcoming,
        "completed": completed,
        "cancelled": cancelled,
        "timezone": "Asia/Kuwait",
        "upcoming_days": UPCOMING_WINDOW_DAYS,
        "overlaps": SUMMARY_OVERLAPS,
    }


@router.get("/api/follow-ups/assignees")
def followup_assignees(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Active staff and student-employee accounts, display name then username."""
    _require_staff(auth)
    rows = db.scalars(
        select(User)
        .where(
            User.is_active.is_(True),
            User.role.in_((UserRole.STAFF.value, UserRole.STUDENT_EMPLOYEE.value)),
        )
        .order_by(User.display_name.asc(), User.username.asc(), User.id.asc())
    ).all()
    items = [
        FollowUpAssigneeRead(
            id=row.id,
            username=row.username,
            display_name=row.display_name,
            role=row.role,  # type: ignore[arg-type]
        ).model_dump(mode="json")
        for row in rows
    ]
    return {"items": items}


@router.get("/api/follow-ups")
def list_followups(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    limit: int = Query(DEFAULT_PAGE_LIMIT, ge=1, le=MAX_PAGE_LIMIT),
    offset: int = Query(0, ge=0, le=SQLITE_INT_MAX),
    status_filter: FollowUpListStatus | None = Query(
        None,
        alias="status",
        description=(
            "Pending, Completed, or Cancelled, or the computed filters "
            "overdue, due_today, and upcoming. Pending includes overdue and "
            "due today. overdue and due_today do not overlap."
        ),
    ),
    assigned_user_id: int | None = Query(None, ge=1, le=SQLITE_INT_MAX),
    request_id: int | None = Query(None, ge=1, le=SQLITE_INT_MAX),
    due_from: date | None = Query(None, description="Inclusive due date, YYYY-MM-DD."),
    due_to: date | None = Query(None, description="Inclusive due date, YYYY-MM-DD."),
) -> dict[str, object]:
    """Global queue, soonest due date first.

    Staff see every row. A student employee sees only rows assigned to that
    account, including when ``assigned_user_id`` names someone else: the
    intersection is empty. Students are rejected before the query.
    """
    _require_reader(auth)
    if due_from is not None and due_to is not None and due_from > due_to:
        raise _unprocessable(DATE_RANGE_DETAIL)
    today = kuwait_today()
    filters = _queue_filters(
        auth,
        status_filter=status_filter,
        assigned_user_id=assigned_user_id,
        request_id=request_id,
        due_from=due_from,
        due_to=due_to,
        today=today,
    )
    total = db.scalar(select(func.count()).select_from(FollowUp).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(FollowUp)
            .where(*filters)
            .order_by(FollowUp.due_date.asc(), FollowUp.id.asc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return {
        "items": _present_many(db, rows, today),
        "total": int(total),
        "limit": limit,
        "offset": offset,
    }


@router.get("/api/requests/{request_id}/follow-ups")
def list_request_followups(
    request_id: int,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Follow-ups for one request, soonest due date first. Not paged."""
    _require_reader(auth)
    _require_db_id(request_id, ("path", "request_id"))
    record = _visible_request(db, request_id, auth)
    today = kuwait_today()
    filters: list[object] = [FollowUp.request_id == record.id]
    if auth.role == UserRole.STUDENT_EMPLOYEE.value:
        filters.append(FollowUp.assigned_user_id == auth.user_id)
    rows = list(
        db.scalars(
            select(FollowUp)
            .where(*filters)
            .order_by(FollowUp.due_date.asc(), FollowUp.id.asc())
        ).all()
    )
    return {"items": _present_many(db, rows, today), "total": len(rows)}


@router.post(
    "/api/requests/{request_id}/follow-ups",
    status_code=status.HTTP_201_CREATED,
    openapi_extra=_request_body_schema(FollowUpCreate, required=True),
)
async def create_followup(
    request_id: int,
    request: Request,
    auth: AuthContext = Depends(require_mutation),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Create a pending follow-up. Staff only. The parent status stays put."""
    _require_staff(auth)
    _require_db_id(request_id, ("path", "request_id"))
    record = db.get(StudentRequest, request_id)
    if record is None:
        raise _request_not_found()
    raw = await _read_json_object(request)
    try:
        payload = FollowUpCreate.model_validate(raw)
    except ValidationError as exc:
        raise _validation_error(exc) from exc
    _require_assignee(db, payload.assigned_user_id)
    followup = FollowUp(
        request_id=record.id,
        assigned_user_id=payload.assigned_user_id,
        description=payload.description,
        due_date=payload.due_date,
        status=FollowUpStatus.PENDING.value,
        created_by_user_id=auth.user_id,
        completed_at=None,
        completed_by_user_id=None,
        completion_note=None,
    )
    db.add(followup)
    db.flush()
    _add_event(
        db,
        followup=followup,
        event_type=RequestEventType.FOLLOWUP_CREATED,
        previous_value=None,
        new_value=FollowUpStatus.PENDING.value,
        created_at=followup.created_at,
        auth=auth,
    )
    db.commit()
    db.refresh(followup)
    today = kuwait_today()
    return _present(followup, _load_users(db, {followup.assigned_user_id}), today)


@router.patch(
    "/api/follow-ups/{followup_id}",
    openapi_extra=_request_body_schema(FollowUpUpdate, required=True),
)
async def update_followup(
    followup_id: int,
    request: Request,
    auth: AuthContext = Depends(require_mutation),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Edit a pending follow-up. Staff only.

    Sending the stored values again does not write an event and does not
    change ``updated_at``. A follow-up that is no longer pending is HTTP 409.
    A student employee who cannot see the row gets HTTP 404; one who can see
    it gets HTTP 403. Both of those checks happen before the body is read.
    """
    _require_reader(auth)
    _require_db_id(followup_id, ("path", "followup_id"))
    followup = _visible_followup(db, followup_id, auth)
    _require_staff(auth)
    raw = await _read_json_object(request)
    try:
        payload = FollowUpUpdate.model_validate(raw)
    except ValidationError as exc:
        raise _validation_error(exc) from exc
    _reject_explicit_nulls(payload)
    if followup.status != FollowUpStatus.PENDING.value:
        raise _conflict()

    changes: dict[str, object] = {}
    if (
        "assigned_user_id" in payload.model_fields_set
        and payload.assigned_user_id != followup.assigned_user_id
    ):
        _require_assignee(db, int(payload.assigned_user_id))
        changes["assigned_user_id"] = payload.assigned_user_id
    if "description" in payload.model_fields_set and payload.description != followup.description:
        changes["description"] = payload.description
    if "due_date" in payload.model_fields_set and payload.due_date != _as_date(followup.due_date):
        changes["due_date"] = payload.due_date
    if not changes:
        today = kuwait_today()
        return _present(followup, _load_users(db, {followup.assigned_user_id}), today)

    now = utc_now()
    values: dict[str, object] = dict(changes)
    values["updated_at"] = now
    _before_pending_transition(followup, auth)
    if not _transition_pending(db, followup.id, values):
        _lost_transition(db, followup.id, auth)
    _add_event(
        db,
        followup=followup,
        event_type=RequestEventType.FOLLOWUP_EDITED,
        previous_value=None,
        new_value=",".join(sorted(changes)),
        created_at=now,
        auth=auth,
    )
    db.commit()
    db.refresh(followup)
    today = kuwait_today()
    return _present(followup, _load_users(db, {followup.assigned_user_id}), today)


@router.post(
    "/api/follow-ups/{followup_id}/complete",
    openapi_extra=_request_body_schema(FollowUpComplete, required=True),
)
async def complete_followup(
    followup_id: int,
    request: Request,
    auth: AuthContext = Depends(require_mutation),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Complete a pending follow-up. Staff, or the assigned student employee.

    The note is required. The completing account and timestamp are taken from
    the session. A second complete is HTTP 409 and does not write an event.
    A student employee is authorized inside the ``UPDATE`` by assignee, so a
    reassignment that lands first is HTTP 404 and writes no event.
    """
    _require_reader(auth)
    _require_db_id(followup_id, ("path", "followup_id"))
    followup = _visible_followup(db, followup_id, auth)
    raw = await _read_json_object(request)
    try:
        payload = FollowUpComplete.model_validate(raw)
    except ValidationError as exc:
        raise _validation_error(exc) from exc
    if followup.status != FollowUpStatus.PENDING.value:
        raise _conflict()
    now = utc_now()
    assignee_guard = (
        auth.user_id if auth.role == UserRole.STUDENT_EMPLOYEE.value else None
    )
    _before_pending_transition(followup, auth)
    if not _transition_pending(
        db,
        followup.id,
        {
            "status": FollowUpStatus.COMPLETED.value,
            "completed_at": now,
            "completed_by_user_id": auth.user_id,
            "completion_note": payload.completion_note,
            "updated_at": now,
        },
        assigned_user_id=assignee_guard,
    ):
        _lost_transition(db, followup.id, auth)
    _add_event(
        db,
        followup=followup,
        event_type=RequestEventType.FOLLOWUP_COMPLETED,
        previous_value=FollowUpStatus.PENDING.value,
        new_value=FollowUpStatus.COMPLETED.value,
        created_at=now,
        auth=auth,
    )
    db.commit()
    db.refresh(followup)
    today = kuwait_today()
    return _present(followup, _load_users(db, {followup.assigned_user_id}), today)


@router.post(
    "/api/follow-ups/{followup_id}/cancel",
    openapi_extra=_request_body_schema(FollowUpCancel, required=False),
)
async def cancel_followup(
    followup_id: int,
    request: Request,
    auth: AuthContext = Depends(require_mutation),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Cancel a pending follow-up. Staff only. It cannot be reopened."""
    _require_reader(auth)
    _require_db_id(followup_id, ("path", "followup_id"))
    followup = _visible_followup(db, followup_id, auth)
    _require_staff(auth)
    raw = await _read_json_object(request, allow_empty=True)
    try:
        FollowUpCancel.model_validate(raw)
    except ValidationError as exc:
        raise _validation_error(exc) from exc
    if followup.status != FollowUpStatus.PENDING.value:
        raise _conflict()
    now = utc_now()
    _before_pending_transition(followup, auth)
    if not _transition_pending(
        db,
        followup.id,
        {
            "status": FollowUpStatus.CANCELLED.value,
            "updated_at": now,
        },
    ):
        _lost_transition(db, followup.id, auth)
    _add_event(
        db,
        followup=followup,
        event_type=RequestEventType.FOLLOWUP_CANCELLED,
        previous_value=FollowUpStatus.PENDING.value,
        new_value=FollowUpStatus.CANCELLED.value,
        created_at=now,
        auth=auth,
    )
    db.commit()
    db.refresh(followup)
    today = kuwait_today()
    return _present(followup, _load_users(db, {followup.assigned_user_id}), today)
