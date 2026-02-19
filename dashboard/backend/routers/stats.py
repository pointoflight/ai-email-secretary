"""Statistics endpoints — aggregated metrics and time series."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import case, cast, func, Date

from dashboard.backend.deps import AuthUser, DbSession
from src.db.orm import ProcessedEmail

router = APIRouter(prefix="/api/stats", tags=["stats"])


class OverviewStats(BaseModel):
    total_processed: int
    total_skipped: int
    total_errors: int
    auto_response_rate: float
    avg_confidence: Optional[float]
    escalation_breakdown: dict[str, int]
    top_templates: list[dict]
    avg_processing_time_ms: Optional[float]


class DailyPoint(BaseModel):
    date: str
    total: int
    processed: int
    skipped: int
    errors: int


@router.get("", response_model=OverviewStats)
def get_stats(
    _user: AuthUser,
    db: DbSession,
    days: int = Query(30, ge=1, le=365),
):
    """Get aggregated statistics for the last N days."""
    since = datetime.now(timezone.utc) - timedelta(days=days)

    base = db.query(ProcessedEmail).filter(ProcessedEmail.processed_at >= since)

    total_processed = base.filter(ProcessedEmail.status == "processed").count()
    total_skipped = base.filter(ProcessedEmail.status == "skipped").count()
    total_errors = base.filter(ProcessedEmail.status == "error").count()

    auto_responded = base.filter(
        ProcessedEmail.status == "processed",
        ProcessedEmail.response_sent == True,
    ).count()

    auto_response_rate = 0.0
    if total_processed > 0:
        auto_response_rate = round(auto_responded / total_processed * 100, 1)

    avg_conf = (
        db.query(func.avg(ProcessedEmail.confidence))
        .filter(
            ProcessedEmail.processed_at >= since,
            ProcessedEmail.confidence.isnot(None),
        )
        .scalar()
    )

    # Escalation breakdown
    escalation_rows = (
        db.query(
            ProcessedEmail.escalation_level,
            func.count(ProcessedEmail.id),
        )
        .filter(
            ProcessedEmail.processed_at >= since,
            ProcessedEmail.status == "processed",
        )
        .group_by(ProcessedEmail.escalation_level)
        .all()
    )
    escalation_breakdown = {
        f"level_{row[0]}": row[1] for row in escalation_rows if row[0] is not None
    }

    # Top templates
    template_rows = (
        db.query(
            ProcessedEmail.template_code,
            ProcessedEmail.template_name,
            func.count(ProcessedEmail.id).label("count"),
        )
        .filter(
            ProcessedEmail.processed_at >= since,
            ProcessedEmail.template_code.isnot(None),
        )
        .group_by(ProcessedEmail.template_code, ProcessedEmail.template_name)
        .order_by(func.count(ProcessedEmail.id).desc())
        .limit(10)
        .all()
    )
    top_templates = [
        {"code": r[0], "name": r[1] or r[0], "count": r[2]}
        for r in template_rows
    ]

    return OverviewStats(
        total_processed=total_processed,
        total_skipped=total_skipped,
        total_errors=total_errors,
        auto_response_rate=auto_response_rate,
        avg_confidence=round(avg_conf, 3) if avg_conf else None,
        escalation_breakdown=escalation_breakdown,
        top_templates=top_templates,
        avg_processing_time_ms=None,
    )


@router.get("/daily", response_model=list[DailyPoint])
def get_daily_stats(
    _user: AuthUser,
    db: DbSession,
    days: int = Query(30, ge=1, le=365),
):
    """Get daily email processing counts."""
    since = datetime.now(timezone.utc) - timedelta(days=days)

    rows = (
        db.query(
            cast(ProcessedEmail.processed_at, Date).label("day"),
            func.count(ProcessedEmail.id).label("total"),
            func.sum(
                case((ProcessedEmail.status == "processed", 1), else_=0)
            ).label("processed"),
            func.sum(
                case((ProcessedEmail.status == "skipped", 1), else_=0)
            ).label("skipped"),
            func.sum(
                case((ProcessedEmail.status == "error", 1), else_=0)
            ).label("errors"),
        )
        .filter(ProcessedEmail.processed_at >= since)
        .group_by(cast(ProcessedEmail.processed_at, Date))
        .order_by(cast(ProcessedEmail.processed_at, Date))
        .all()
    )

    return [
        DailyPoint(
            date=str(row.day),
            total=row.total,
            processed=row.processed or 0,
            skipped=row.skipped or 0,
            errors=row.errors or 0,
        )
        for row in rows
    ]
