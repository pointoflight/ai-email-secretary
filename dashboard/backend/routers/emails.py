"""Email log endpoints — list, detail, and search."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func

from dashboard.backend.deps import AuthUser, DbSession
from src.db.orm import ProcessedEmail, ProcessingLog

router = APIRouter(prefix="/api/emails", tags=["emails"])


class EmailSummary(BaseModel):
    id: int
    message_id: str
    from_email: str
    from_name: str
    company: str
    subject: str
    received_at: Optional[datetime]
    processed_at: Optional[datetime]
    template_code: Optional[str]
    template_name: Optional[str]
    escalation_level: Optional[int]
    confidence: Optional[float]
    status: str
    response_sent: bool
    manager_notified: bool
    bitrix_lead_id: Optional[int]


class EmailDetail(EmailSummary):
    extracted_data: Optional[dict]
    raw_body: str
    filter_reason: Optional[str]
    error_message: str
    processing_logs: list[dict]


class EmailListResponse(BaseModel):
    items: list[EmailSummary]
    total: int
    page: int
    page_size: int


@router.get("", response_model=EmailListResponse)
def list_emails(
    _user: AuthUser,
    db: DbSession,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    status: Optional[str] = None,
    escalation_level: Optional[int] = None,
    template_code: Optional[str] = None,
    from_email: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    search: Optional[str] = None,
):
    """List processed emails with filters and pagination."""
    query = db.query(ProcessedEmail)

    if status:
        query = query.filter(ProcessedEmail.status == status)
    if escalation_level is not None:
        query = query.filter(ProcessedEmail.escalation_level == escalation_level)
    if template_code:
        query = query.filter(ProcessedEmail.template_code == template_code)
    if from_email:
        query = query.filter(ProcessedEmail.from_email.ilike(f"%{from_email}%"))
    if date_from:
        query = query.filter(ProcessedEmail.processed_at >= date_from)
    if date_to:
        query = query.filter(ProcessedEmail.processed_at <= date_to)
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            (ProcessedEmail.subject.ilike(pattern))
            | (ProcessedEmail.from_email.ilike(pattern))
            | (ProcessedEmail.company.ilike(pattern))
        )

    total = query.count()
    items = (
        query.order_by(ProcessedEmail.processed_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return EmailListResponse(
        items=[_to_summary(e) for e in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{email_id}", response_model=EmailDetail)
def get_email(email_id: int, _user: AuthUser, db: DbSession):
    """Get full details of a processed email."""
    email = db.query(ProcessedEmail).filter_by(id=email_id).first()
    if not email:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Email not found")

    logs = (
        db.query(ProcessingLog)
        .filter_by(email_id=email_id)
        .order_by(ProcessingLog.created_at)
        .all()
    )

    return EmailDetail(
        **_to_summary(email).model_dump(),
        extracted_data=email.extracted_data,
        raw_body=email.raw_body or "",
        filter_reason=email.filter_reason,
        error_message=email.error_message or "",
        processing_logs=[
            {
                "step": log.step,
                "status": log.status,
                "detail": log.detail,
                "error": log.error_message,
                "duration_ms": log.duration_ms,
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log in logs
        ],
    )


def _to_summary(e: ProcessedEmail) -> EmailSummary:
    return EmailSummary(
        id=e.id,
        message_id=e.message_id,
        from_email=e.from_email,
        from_name=e.from_name or "",
        company=e.company or "",
        subject=e.subject or "",
        received_at=e.received_at,
        processed_at=e.processed_at,
        template_code=e.template_code,
        template_name=e.template_name,
        escalation_level=e.escalation_level,
        confidence=e.confidence,
        status=e.status,
        response_sent=e.response_sent or False,
        manager_notified=e.manager_notified or False,
        bitrix_lead_id=e.bitrix_lead_id,
    )
