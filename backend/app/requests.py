"""HTTP API for student-life requests.

Create, list, and fetch keep the Phase B1 and B3 filters. Assignment, the
clarification note, status, and activity keep the Phase C1 behavior. Every
route requires a signed-in account. The response model depends on the role
so ``clarification_note`` is not present for students or student employees.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ValidationError
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.auth import FORBIDDEN_DETAIL, AuthContext, require_mutation, get_auth_context
from app.database import get_db
from app.models import (
    ACTOR_TYPE_USER,
    FOLLOWUP_EVENT_TYPES,
    FollowUp,
    RequestCategory,
    RequestEvent,
    RequestEventType,
    RequestStatus,
    StudentRequest,
    User,
    utc_now,
)
from app.schemas import (
    RequestAssignmentUpdate,
    RequestCreate,
    RequestCreateStudent,
    RequestEventReadStaff,
    RequestEventReadStudent,
    RequestEventReadStudentEmployee,
    RequestNoteUpdate,
    RequestReadStaff,
    RequestReadStudent,
    RequestReadStudentEmployee,
    RequestStatusUpdate,
)

router = APIRouter(prefix="/api/requests", tags=["requests"])

DEFAULT_PAGE_LIMIT = 20
MAX_PAGE_LIMIT = 100
SEARCH_MAX_LENGTH = 200
_LIKE_ESCAPE = "\\"
_STUDENT_ACTIVITY = {
    RequestEventType.CREATED.value,
    RequestEventType.STATUS_CHANGED.value,
}


def _forbidden() -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=FORBIDDEN_DETAIL)


MISSING_STUDENT_IDENTITY_DETAIL = (
    "Your account has no registered student identity. Contact Student Life."
)


def _missing_identity() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=MISSING_STUDENT_IDENTITY_DETAIL,
    )


async def _read_json_object(request: Request) -> dict[str, object]:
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


def _validation_error(exc: ValidationError) -> RequestValidationError:
    return RequestValidationError(exc.errors())


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")


def _dump(model: BaseModel) -> dict[str, object]:
    return model.model_dump(mode="json")


def _staff_display_names(db: Session) -> dict[str, str]:
    rows = db.execute(
        select(User.staff_label, User.display_name).where(User.staff_label.is_not(None))
    ).all()
    return {str(label): str(name) for label, name in rows if label is not None}


def _present_request(
    record: StudentRequest,
    role: str,
    display_names: dict[str, str],
) -> dict[str, object]:
    """Serialize ``record`` with the schema for ``role``.

    Student and student-employee models have no ``clarification_note`` field.
    """
    if role == "student":
        return _dump(RequestReadStudent.model_validate(record))
    display_name = display_names.get(record.assigned_to) if record.assigned_to else None
    if role == "student_employee":
        body = RequestReadStudentEmployee.model_validate(record)
        return _dump(body.model_copy(update={"assignee_display_name": display_name}))
    if role == "staff":
        body = RequestReadStaff.model_validate(record)
        return _dump(body.model_copy(update={"assignee_display_name": display_name}))
    raise _forbidden()


def _present_event(
    row: RequestEvent,
    role: str,
    *,
    visible_followup_ids: set[int] | None = None,
) -> dict[str, object] | None:
    """Serialize one event for ``role``.

    Students never receive follow-up events. Student employees receive a
    follow-up event only when that follow-up is currently assigned to them.
    ``followup_id`` is omitted when it is null so request events keep their
    existing keys. Description and completion-note text are not event values.
    """
    if role == "student":
        if row.event_type not in _STUDENT_ACTIVITY:
            return None
        return _dump(RequestEventReadStudent.model_validate(row))
    if role == "student_employee" and row.event_type in FOLLOWUP_EVENT_TYPES:
        allowed = visible_followup_ids or set()
        if row.followup_id is None or row.followup_id not in allowed:
            return None
    if role == "student_employee":
        payload = _dump(RequestEventReadStudentEmployee.model_validate(row))
    elif role == "staff":
        payload = _dump(RequestEventReadStaff.model_validate(row))
    else:
        raise _forbidden()
    if payload.get("followup_id") is None:
        payload.pop("followup_id", None)
    return payload


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_request(
    request: Request,
    auth: AuthContext = Depends(require_mutation),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Create a request. The owner comes from the session, never the body.

    A student owns the new row. The name, student id, and contact are copied
    from that account. A student body that includes any of those fields is
    rejected and nothing is stored. A student account with no registered
    identity cannot create. Staff may still create an unowned intake row and
    type the student details. A student employee cannot create.
    """
    if auth.role == "student_employee":
        raise _forbidden()
    raw = await _read_json_object(request)
    if auth.role == "student":
        try:
            student_payload = RequestCreateStudent.model_validate(raw)
        except ValidationError as exc:
            raise _validation_error(exc) from exc
        account = db.get(User, auth.user_id)
        if (
            account is None
            or account.student_id is None
            or account.student_email is None
            or not account.display_name.strip()
        ):
            raise _missing_identity()
        record = StudentRequest(
            student_name=account.display_name,
            student_id=account.student_id,
            student_contact=account.student_email,
            category=student_payload.category.value,
            subject=student_payload.subject,
            description=student_payload.description,
            owner_user_id=auth.user_id,
        )
    elif auth.role == "staff":
        try:
            payload = RequestCreate.model_validate(raw)
        except ValidationError as exc:
            raise _validation_error(exc) from exc
        record = StudentRequest(
            student_name=payload.student_name,
            student_id=payload.student_id,
            student_contact=payload.student_contact,
            category=payload.category.value,
            subject=payload.subject,
            description=payload.description,
            owner_user_id=None,
        )
    else:
        raise _forbidden()
    db.add(record)
    db.flush()
    _record_event(
        db,
        request_id=record.id,
        event_type=RequestEventType.CREATED,
        previous_value=None,
        new_value=record.status,
        created_at=record.created_at,
        auth=auth,
    )
    db.commit()
    db.refresh(record)
    return _present_request(record, auth.role, _staff_display_names(db))


def _require_request(db: Session, request_id: int, auth: AuthContext) -> StudentRequest:
    """Return the row, or 404 when it is missing or hidden from this student.

    Students who ask for someone else's request get the same 404 as a missing
    id. That avoids confirming that the id exists. Staff and student employees
    can read every row, including historical rows whose owner is null.
    """
    record = db.get(StudentRequest, request_id)
    if record is None:
        raise _not_found()
    if auth.role == "student" and record.owner_user_id != auth.user_id:
        raise _not_found()
    return record


def _require_staff(auth: AuthContext) -> None:
    if auth.role != "staff":
        raise _forbidden()


def _require_assignment_role(auth: AuthContext) -> None:
    if auth.role not in {"staff", "student_employee"}:
        raise _forbidden()


def _record_event(
    db: Session,
    *,
    request_id: int,
    event_type: RequestEventType,
    previous_value: str | None,
    new_value: str | None,
    created_at: datetime,
    auth: AuthContext,
) -> None:
    """Append one event. The actor is the authenticated account, not the body."""
    db.add(
        RequestEvent(
            request_id=request_id,
            event_type=event_type.value,
            previous_value=previous_value,
            new_value=new_value,
            actor=auth.username,
            actor_type=ACTOR_TYPE_USER,
            actor_user_id=auth.user_id,
            created_at=created_at,
        )
    )


def _contains_like_pattern(term: str) -> str:
    """Build a LIKE pattern that matches ``term`` as a literal substring.

    ``%``, ``_``, and the escape character are escaped so they are not
    wildcards. The result is bound as a parameter, not concatenated into SQL.
    """
    escaped = (
        term.replace(_LIKE_ESCAPE, _LIKE_ESCAPE + _LIKE_ESCAPE)
        .replace("%", _LIKE_ESCAPE + "%")
        .replace("_", _LIKE_ESCAPE + "_")
    )
    return f"%{escaped}%"


def normalize_search_term(q: str | None) -> str | None:
    """Trim a search term. Blank means no filter. Over 200 characters is 422."""
    if q is None:
        return None
    trimmed = q.strip()
    if not trimmed:
        return None
    if len(trimmed) > SEARCH_MAX_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Search text must be 200 characters or fewer.",
        )
    return trimmed


def apply_request_filters(
    statement: Select[tuple[object]],
    *,
    q: str | None = None,
    category: RequestCategory | None = None,
    status_value: RequestStatus | None = None,
    owner_user_id: int | None = None,
) -> Select[tuple[object]]:
    """Apply list filters to ``statement``.

    ``owner_user_id`` scopes a student to rows they own. Staff and student
    employees pass None, which does not add an owner predicate, so historical
    rows with a null owner stay visible to them. A null owner never matches a
    student's id.
    """
    if q:
        pattern = _contains_like_pattern(q)
        statement = statement.where(
            or_(
                StudentRequest.subject.ilike(pattern, escape=_LIKE_ESCAPE),
                StudentRequest.student_name.ilike(pattern, escape=_LIKE_ESCAPE),
                StudentRequest.student_id.ilike(pattern, escape=_LIKE_ESCAPE),
            )
        )
    if category is not None:
        statement = statement.where(StudentRequest.category == category.value)
    if status_value is not None:
        statement = statement.where(StudentRequest.status == status_value.value)
    if owner_user_id is not None:
        statement = statement.where(StudentRequest.owner_user_id == owner_user_id)
    return statement


@router.get("")
def list_requests(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    limit: int = Query(
        DEFAULT_PAGE_LIMIT,
        ge=1,
        le=MAX_PAGE_LIMIT,
        description="Page size. Default 20. Maximum 100.",
    ),
    offset: int = Query(
        0,
        ge=0,
        description="Number of matching requests to skip. Must be zero or greater.",
    ),
    q: str | None = Query(
        None,
        description=(
            "Case-insensitive partial match on subject, student name, or "
            "student ID. Trimmed. Empty after trimming is ignored. "
            "Maximum 200 characters. Percent, underscore, and backslash are literal."
        ),
    ),
    category: RequestCategory | None = Query(
        None,
        description="Exact request category. Unknown values are rejected.",
    ),
    status_filter: RequestStatus | None = Query(
        None,
        alias="status",
        description="Exact request status. Unknown values are rejected.",
    ),
) -> dict[str, object]:
    term = normalize_search_term(q)
    owner_scope = auth.user_id if auth.role == "student" else None
    total = db.scalar(
        apply_request_filters(
            select(func.count()).select_from(StudentRequest),
            q=term,
            category=category,
            status_value=status_filter,
            owner_user_id=owner_scope,
        )
    ) or 0
    rows = db.scalars(
        apply_request_filters(
            select(StudentRequest),
            q=term,
            category=category,
            status_value=status_filter,
            owner_user_id=owner_scope,
        )
        .order_by(StudentRequest.created_at.desc(), StudentRequest.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    display_names = _staff_display_names(db)
    return {
        "items": [_present_request(row, auth.role, display_names) for row in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{request_id}")
def get_request(
    request_id: int,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    record = _require_request(db, request_id, auth)
    return _present_request(record, auth.role, _staff_display_names(db))


@router.patch("/{request_id}/assignment")
def update_assignment(
    request_id: int,
    payload: RequestAssignmentUpdate,
    auth: AuthContext = Depends(require_mutation),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Set or clear ``assigned_to``.

    Staff and student employees may assign, reassign, and unassign. Students
    may not. The body is still the label, not an account id. Assigning a
    request that is unassigned and ``New`` also moves it to ``In Progress``
    and writes both events. Reassignment keeps the current status and the
    note. Unassigning keeps the status. Sending the stored value again,
    including null when it is already null, does not write an event and does
    not change ``updated_at``.
    """
    _require_assignment_role(auth)
    record = _require_request(db, request_id, auth)
    new_assignee = None if payload.assigned_to is None else payload.assigned_to.value
    if record.assigned_to == new_assignee:
        return _present_request(record, auth.role, _staff_display_names(db))

    now = utc_now()
    previous_assignee = record.assigned_to
    record.assigned_to = new_assignee
    _record_event(
        db,
        request_id=record.id,
        event_type=RequestEventType.ASSIGNMENT_CHANGED,
        previous_value=previous_assignee,
        new_value=new_assignee,
        created_at=now,
        auth=auth,
    )
    if (
        previous_assignee is None
        and new_assignee is not None
        and record.status == RequestStatus.NEW.value
    ):
        previous_status = record.status
        record.status = RequestStatus.IN_PROGRESS.value
        _record_event(
            db,
            request_id=record.id,
            event_type=RequestEventType.STATUS_CHANGED,
            previous_value=previous_status,
            new_value=record.status,
            created_at=now,
            auth=auth,
        )
    record.updated_at = now
    db.commit()
    db.refresh(record)
    return _present_request(record, auth.role, _staff_display_names(db))


@router.patch("/{request_id}/note")
def update_note(
    request_id: int,
    payload: RequestNoteUpdate,
    auth: AuthContext = Depends(require_mutation),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Replace the single clarification note. Staff only.

    Note text is not copied into activity history. Setting the same stored
    value again does not change ``updated_at``. The response uses the staff
    schema, which is the only schema that includes the note.
    """
    _require_staff(auth)
    record = _require_request(db, request_id, auth)
    if record.clarification_note == payload.clarification_note:
        return _present_request(record, auth.role, _staff_display_names(db))
    record.clarification_note = payload.clarification_note
    record.updated_at = utc_now()
    db.commit()
    db.refresh(record)
    return _present_request(record, auth.role, _staff_display_names(db))


@router.patch("/{request_id}/status")
def update_status(
    request_id: int,
    payload: RequestStatusUpdate,
    auth: AuthContext = Depends(require_mutation),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Set status to any approved value. Staff only.

    The same status again does not write an event and does not change
    ``updated_at``. A note is not required for any status, including Resolved.
    """
    _require_staff(auth)
    record = _require_request(db, request_id, auth)
    new_status = payload.status.value
    if record.status == new_status:
        return _present_request(record, auth.role, _staff_display_names(db))
    now = utc_now()
    previous_status = record.status
    record.status = new_status
    record.updated_at = now
    _record_event(
        db,
        request_id=record.id,
        event_type=RequestEventType.STATUS_CHANGED,
        previous_value=previous_status,
        new_value=new_status,
        created_at=now,
        auth=auth,
    )
    db.commit()
    db.refresh(record)
    return _present_request(record, auth.role, _staff_display_names(db))


@router.get("/{request_id}/activity")
def list_activity(
    request_id: int,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Return permitted events for the request, oldest first.

    Staff see every event, including ``actor_user_id`` and, on follow-up
    events, ``followup_id``. Student employees see request events, and
    follow-up events only for follow-ups currently assigned to them. Students
    see ``created`` and ``status_changed`` for their own requests, without
    actor fields and without follow-up events. There is no update or delete
    route. The list is not paged.
    """
    record = _require_request(db, request_id, auth)
    visible_followup_ids: set[int] | None = None
    if auth.role == "student_employee":
        visible_followup_ids = set(
            db.scalars(
                select(FollowUp.id).where(
                    FollowUp.request_id == record.id,
                    FollowUp.assigned_user_id == auth.user_id,
                )
            ).all()
        )
    rows = db.scalars(
        select(RequestEvent)
        .where(RequestEvent.request_id == record.id)
        .order_by(RequestEvent.created_at.asc(), RequestEvent.id.asc())
    ).all()
    items = [
        item
        for row in rows
        if (
            item := _present_event(
                row,
                auth.role,
                visible_followup_ids=visible_followup_ids,
            )
        )
        is not None
    ]
    return {"items": items, "total": len(items)}
