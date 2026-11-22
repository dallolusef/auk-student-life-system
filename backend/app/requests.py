"""HTTP API for student-life requests.

Create, list, and fetch stay compatible with Phase B1 and B3. Phase C1 adds
assignment, one clarification note, status changes, and an append-only
activity list. Those mutation routes are demo-only: there is no
authentication, and staff-only access is not enforced.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    DEMO_ACTOR,
    RequestCategory,
    RequestEvent,
    RequestEventType,
    RequestStatus,
    StudentRequest,
    utc_now,
)
from app.schemas import (
    RequestActivityResponse,
    RequestAssignmentUpdate,
    RequestCreate,
    RequestEventRead,
    RequestListResponse,
    RequestNoteUpdate,
    RequestRead,
    RequestStatusUpdate,
)

router = APIRouter(prefix="/api/requests", tags=["requests"])

DEFAULT_PAGE_LIMIT = 20
MAX_PAGE_LIMIT = 100
SEARCH_MAX_LENGTH = 200
_LIKE_ESCAPE = "\\"


@router.post("", response_model=RequestRead, status_code=status.HTTP_201_CREATED)
def create_request(payload: RequestCreate, db: Session = Depends(get_db)) -> RequestRead:
    record = StudentRequest(
        student_name=payload.student_name,
        student_id=payload.student_id,
        student_contact=payload.student_contact,
        category=payload.category.value,
        subject=payload.subject,
        description=payload.description,
    )
    db.add(record)
    db.flush()
    _record_event(
        db,
        request_id=record.id,
        event_type=RequestEventType.CREATED,
        previous_value=None,
        new_value=record.status,
        created_at=record.created_at,
    )
    db.commit()
    db.refresh(record)
    return RequestRead.model_validate(record)


def _require_request(db: Session, request_id: int) -> StudentRequest:
    record = db.get(StudentRequest, request_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")
    return record


def _record_event(
    db: Session,
    *,
    request_id: int,
    event_type: RequestEventType,
    previous_value: str | None,
    new_value: str | None,
    created_at: datetime,
) -> None:
    db.add(
        RequestEvent(
            request_id=request_id,
            event_type=event_type.value,
            previous_value=previous_value,
            new_value=new_value,
            actor=DEMO_ACTOR,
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
) -> Select[tuple[object]]:
    """Apply list filters to ``statement``.

    Access scope belongs in this function when authentication exists.
    A Student would see only their own requests, a Student Employee or
    other staff member would see the requests they are permitted to see,
    and a Supervisor would see all. This phase does not implement roles.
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
    return statement


@router.get("", response_model=RequestListResponse)
def list_requests(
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
) -> RequestListResponse:
    term = normalize_search_term(q)
    total = db.scalar(
        apply_request_filters(
            select(func.count()).select_from(StudentRequest),
            q=term,
            category=category,
            status_value=status_filter,
        )
    ) or 0
    rows = db.scalars(
        apply_request_filters(
            select(StudentRequest),
            q=term,
            category=category,
            status_value=status_filter,
        )
        .order_by(StudentRequest.created_at.desc(), StudentRequest.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return RequestListResponse(
        items=[RequestRead.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{request_id}", response_model=RequestRead)
def get_request(request_id: int, db: Session = Depends(get_db)) -> RequestRead:
    return RequestRead.model_validate(_require_request(db, request_id))


@router.patch("/{request_id}/assignment", response_model=RequestRead)
def update_assignment(
    request_id: int,
    payload: RequestAssignmentUpdate,
    db: Session = Depends(get_db),
) -> RequestRead:
    """Set or clear ``assigned_to``.

    Assigning a request that is unassigned and ``New`` also moves it to
    ``In Progress`` and writes both events. Reassignment keeps the current
    status and the note. Unassigning keeps the status. Sending the stored
    value again, including null when it is already null, does not write an
    event and does not change ``updated_at``.
    """
    record = _require_request(db, request_id)
    new_assignee = None if payload.assigned_to is None else payload.assigned_to.value
    if record.assigned_to == new_assignee:
        return RequestRead.model_validate(record)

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
        )
    record.updated_at = now
    db.commit()
    db.refresh(record)
    return RequestRead.model_validate(record)


@router.patch("/{request_id}/note", response_model=RequestRead)
def update_note(
    request_id: int,
    payload: RequestNoteUpdate,
    db: Session = Depends(get_db),
) -> RequestRead:
    """Replace the single clarification note.

    Note text is not copied into activity history. Setting the same stored
    value again does not change ``updated_at``.
    """
    record = _require_request(db, request_id)
    if record.clarification_note == payload.clarification_note:
        return RequestRead.model_validate(record)
    record.clarification_note = payload.clarification_note
    record.updated_at = utc_now()
    db.commit()
    db.refresh(record)
    return RequestRead.model_validate(record)


@router.patch("/{request_id}/status", response_model=RequestRead)
def update_status(
    request_id: int,
    payload: RequestStatusUpdate,
    db: Session = Depends(get_db),
) -> RequestRead:
    """Set status to any approved value.

    The same status again does not write an event and does not change
    ``updated_at``. A note is not required for any status, including Resolved.
    """
    record = _require_request(db, request_id)
    new_status = payload.status.value
    if record.status == new_status:
        return RequestRead.model_validate(record)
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
    )
    db.commit()
    db.refresh(record)
    return RequestRead.model_validate(record)


@router.get("/{request_id}/activity", response_model=RequestActivityResponse)
def list_activity(request_id: int, db: Session = Depends(get_db)) -> RequestActivityResponse:
    """Return every event for the request, oldest first.

    There is no update or delete route for these rows. The list is not paged.
    """
    record = _require_request(db, request_id)
    rows = db.scalars(
        select(RequestEvent)
        .where(RequestEvent.request_id == record.id)
        .order_by(RequestEvent.created_at.asc(), RequestEvent.id.asc())
    ).all()
    items = [RequestEventRead.model_validate(row) for row in rows]
    return RequestActivityResponse(items=items, total=len(items))
