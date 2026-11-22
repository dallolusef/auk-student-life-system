"""HTTP API for student-life requests.

Create, list, and fetch only. Clients cannot set ``id``, ``status``, or
the timestamps, and this phase does not transition status.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import RequestCategory, RequestStatus, StudentRequest
from app.schemas import RequestCreate, RequestListResponse, RequestRead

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
    db.commit()
    db.refresh(record)
    return RequestRead.model_validate(record)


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
    record = db.get(StudentRequest, request_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")
    return RequestRead.model_validate(record)
