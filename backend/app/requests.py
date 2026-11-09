"""HTTP API for student-life requests.

Create, list, and fetch only. Clients cannot set ``id``, ``status``, or
the timestamps, and this phase does not transition status.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import StudentRequest
from app.schemas import RequestCreate, RequestListResponse, RequestRead

router = APIRouter(prefix="/api/requests", tags=["requests"])

DEFAULT_PAGE_LIMIT = 20
MAX_PAGE_LIMIT = 100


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
) -> RequestListResponse:
    total = db.scalar(select(func.count()).select_from(StudentRequest)) or 0
    rows = db.scalars(
        select(StudentRequest)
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
