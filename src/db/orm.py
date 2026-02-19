"""SQLAlchemy ORM models."""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class ProcessedEmail(Base):
    __tablename__ = "processed_emails"

    id = Column(Integer, primary_key=True, autoincrement=True)
    message_id = Column(String(512), unique=True, nullable=False)
    uid = Column(Integer, nullable=False)
    from_email = Column(String(320), nullable=False)
    from_name = Column(String(512), default="")
    account_email = Column(String(320), default="")  # which monitored mailbox received this
    company = Column(String(512), default="")
    subject = Column(String(1024), default="")
    received_at = Column(DateTime(timezone=True), nullable=True)
    processed_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    # Classification
    template_code = Column(String(128), nullable=True)
    template_name = Column(String(256), nullable=True)
    escalation_level = Column(Integer, nullable=True)
    confidence = Column(Float, nullable=True)

    # Status
    status = Column(String(32), nullable=False, default="processed")
    filter_reason = Column(String(64), nullable=True)
    error_message = Column(Text, default="")

    # Data
    extracted_data = Column(JSONB, nullable=True)
    raw_body = Column(Text, default="")

    # Actions taken
    response_sent = Column(Boolean, default=False)
    manager_notified = Column(Boolean, default=False)

    # CRM
    bitrix_lead_id = Column(Integer, nullable=True)

    # Relationships
    processing_logs = relationship(
        "ProcessingLog", back_populates="email", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_processed_emails_from_email", "from_email"),
        Index("ix_processed_emails_status", "status"),
        Index("ix_processed_emails_processed_at", "processed_at"),
    )


class ResponseTemplate(Base):
    __tablename__ = "response_templates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(128), unique=True, nullable=False)
    name = Column(String(256), nullable=False)
    description = Column(Text, default="")
    escalation_level = Column(Integer, nullable=False, default=1)
    subject_template = Column(String(1024), default="Re: {original_subject}")
    body_template = Column(Text, nullable=False)
    variables = Column(JSONB, default=list)
    is_active = Column(Boolean, default=True)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class ProcessingLog(Base):
    __tablename__ = "processing_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email_id = Column(
        Integer,
        ForeignKey("processed_emails.id", ondelete="CASCADE"),
        nullable=False,
    )
    step = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False)
    detail = Column(Text, default="")
    error_message = Column(Text, default="")
    duration_ms = Column(Integer, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    email = relationship("ProcessedEmail", back_populates="processing_logs")

    __table_args__ = (
        Index("ix_processing_logs_email_id", "email_id"),
    )


class AppSetting(Base):
    """Runtime-editable settings (poll interval, manager email, etc.)."""
    __tablename__ = "app_settings"

    key = Column(String(128), primary_key=True)
    value = Column(Text, nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
