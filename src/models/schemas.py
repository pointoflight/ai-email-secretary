"""Pydantic models for all data flowing through the pipeline."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class EscalationLevel(int, Enum):
    AUTO_REPLY = 1
    REPLY_AND_NOTIFY = 2
    FORWARD_ONLY = 3


class ProcessingStatus(str, Enum):
    PROCESSED = "processed"
    SKIPPED = "skipped"
    ERROR = "error"


class FilterReason(str, Enum):
    SPAM = "spam"
    AUTO_REPLY = "auto_reply"
    IRRELEVANT = "irrelevant"


# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------

class Attachment(BaseModel):
    filename: str
    content_type: str
    size: int
    data: bytes = Field(exclude=True, repr=False)

    model_config = {"arbitrary_types_allowed": True}


class IncomingEmail(BaseModel):
    uid: int
    message_id: str
    from_email: str
    from_name: str = ""
    to_email: str = ""
    account_email: str = ""  # which monitored mailbox received this email
    subject: str = ""
    date: Optional[datetime] = None
    body_text: str = ""
    body_html: str = ""
    attachments: list[Attachment] = Field(default_factory=list)
    raw_eml: bytes = Field(default=b"", exclude=True, repr=False)

    model_config = {"arbitrary_types_allowed": True}


# ---------------------------------------------------------------------------
# Extraction results from processors
# ---------------------------------------------------------------------------

class OcrResult(BaseModel):
    filename: str = ""
    manufacturer: str = ""
    model: str = ""
    serial_number: str = ""
    other_text: str = ""
    raw_text: str = ""
    confidence: float = 0.0


class ExtractedItem(BaseModel):
    part_number: str = ""
    name: str = ""
    manufacturer: str = ""
    quantity: Optional[float] = None
    description: str = ""
    notes: str = ""


class ExcelExtractionResult(BaseModel):
    filename: str = ""
    items: list[ExtractedItem] = Field(default_factory=list)
    sheet_names: list[str] = Field(default_factory=list)


class PdfExtractionResult(BaseModel):
    filename: str = ""
    items: list[ExtractedItem] = Field(default_factory=list)
    raw_text: str = ""
    page_count: int = 0


class AttachmentResults(BaseModel):
    ocr_results: list[OcrResult] = Field(default_factory=list)
    excel_results: list[ExcelExtractionResult] = Field(default_factory=list)
    pdf_results: list[PdfExtractionResult] = Field(default_factory=list)
    other_filenames: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# AI extraction / classification
# ---------------------------------------------------------------------------

class ExtractedData(BaseModel):
    sender_name: str = ""
    sender_first_name: str = ""  # First name only for greetings, empty if unknown
    company_name: str = ""
    items: list[ExtractedItem] = Field(default_factory=list)
    request_type: str = ""
    language: str = "ru"
    urgency: str = "normal"
    summary: str = ""


class ClassificationResult(BaseModel):
    template_code: str = ""
    template_name: str = ""
    escalation_level: EscalationLevel = EscalationLevel.FORWARD_ONLY
    confidence: float = 0.0
    reasoning: str = ""
    template_variables: dict[str, str] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Pipeline result
# ---------------------------------------------------------------------------

class ProcessingResult(BaseModel):
    email_uid: int
    message_id: str
    status: ProcessingStatus
    filter_reason: Optional[FilterReason] = None
    extracted_data: Optional[ExtractedData] = None
    classification: Optional[ClassificationResult] = None
    bitrix_lead_id: Optional[int] = None
    response_sent: bool = False
    manager_notified: bool = False
    error_message: str = ""
