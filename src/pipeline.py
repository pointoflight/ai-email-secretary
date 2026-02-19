"""Main processing pipeline — orchestrates the full email processing flow.

Each incoming email passes through:
1. Filter check
2. Attachment processing
3. LLM relevance check (if borderline)
4. LLM data extraction
5. LLM template classification
6. Escalation override rules
7. Response action (reply / reply+notify / forward)
8. Bitrix24 CRM sync
9. DB logging

If any step fails, the email is escalated to Level 3 (safe fallback).
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from config.settings import settings
from src.actions.escalator import execute_escalation
from src.actions.responder import load_all_templates, prepare_response
from src.ai.classifier import classify_email
from src.ai.extractor import check_relevance_llm, extract_data
from src.crm.lead_manager import sync_to_crm
from src.db.database import SyncSessionLocal
from src.db.orm import ProcessedEmail, ProcessingLog
from src.email.filters import run_all_filters
from src.models.schemas import (
    ClassificationResult,
    EscalationLevel,
    ExtractedData,
    FilterReason,
    IncomingEmail,
    ProcessingResult,
    ProcessingStatus,
)
from src.processors.router import process_attachments

logger = logging.getLogger(__name__)


def _log_step(session, email_db_id: int, step: str, status: str, detail: str = "", error: str = "", duration_ms: int = 0):
    """Write a processing step to the log table."""
    log_entry = ProcessingLog(
        email_id=email_db_id,
        step=step,
        status=status,
        detail=detail,
        error_message=error,
        duration_ms=duration_ms,
    )
    session.add(log_entry)
    session.flush()


def process_email(email_obj: IncomingEmail) -> ProcessingResult:
    """Process a single incoming email through the full pipeline."""
    session = SyncSessionLocal()
    email_db = None

    try:
        # Create the DB record upfront
        email_db = ProcessedEmail(
            message_id=email_obj.message_id,
            uid=email_obj.uid,
            from_email=email_obj.from_email,
            from_name=email_obj.from_name,
            account_email=email_obj.account_email,
            subject=email_obj.subject,
            received_at=email_obj.date,
            raw_body=email_obj.body_text[:50000],
            status="processing",
        )
        session.add(email_db)
        session.flush()

        # --- Step 1: Filters ---
        t0 = time.time()
        should_skip, filter_reason = run_all_filters(email_obj)
        dur = int((time.time() - t0) * 1000)
        _log_step(session, email_db.id, "filter", "ok", f"skip={should_skip}", duration_ms=dur)

        if should_skip:
            email_db.status = ProcessingStatus.SKIPPED.value
            email_db.filter_reason = filter_reason.value if filter_reason else None
            session.commit()
            logger.info("Email skipped: %s (reason: %s)", email_obj.from_email, filter_reason)
            return ProcessingResult(
                email_uid=email_obj.uid,
                message_id=email_obj.message_id,
                status=ProcessingStatus.SKIPPED,
                filter_reason=filter_reason,
            )

        # --- Step 2: Attachment processing ---
        t0 = time.time()
        att_results = process_attachments(email_obj.attachments)
        dur = int((time.time() - t0) * 1000)
        detail = (
            f"ocr={len(att_results.ocr_results)}, "
            f"excel={len(att_results.excel_results)}, "
            f"pdf={len(att_results.pdf_results)}"
        )
        _log_step(session, email_db.id, "attachments", "ok", detail, duration_ms=dur)

        # --- Step 3: LLM relevance check (for borderline emails) ---
        t0 = time.time()
        is_relevant, relevance_reason = check_relevance_llm(email_obj)
        dur = int((time.time() - t0) * 1000)
        _log_step(session, email_db.id, "relevance_check", "ok", f"relevant={is_relevant}: {relevance_reason}", duration_ms=dur)

        if not is_relevant:
            email_db.status = ProcessingStatus.SKIPPED.value
            email_db.filter_reason = FilterReason.IRRELEVANT.value
            session.commit()
            logger.info("Email deemed irrelevant by LLM: %s (%s)", email_obj.from_email, relevance_reason)
            return ProcessingResult(
                email_uid=email_obj.uid,
                message_id=email_obj.message_id,
                status=ProcessingStatus.SKIPPED,
                filter_reason=FilterReason.IRRELEVANT,
            )

        # --- Step 4: Data extraction ---
        t0 = time.time()
        extracted = extract_data(email_obj, att_results)
        dur = int((time.time() - t0) * 1000)
        _log_step(session, email_db.id, "extraction", "ok", f"items={len(extracted.items)}, type={extracted.request_type}", duration_ms=dur)

        email_db.company = extracted.company_name
        email_db.extracted_data = extracted.model_dump()

        # --- Step 5: Classification ---
        t0 = time.time()
        templates_list = load_all_templates()
        template_dicts = [
            {
                "code": t.get("code", ""),
                "name": t.get("name", ""),
                "description": t.get("description", ""),
                "escalation_level": t.get("escalation_level", 1),
            }
            for t in templates_list
        ]
        classification = classify_email(email_obj, extracted, template_dicts)
        dur = int((time.time() - t0) * 1000)
        _log_step(
            session, email_db.id, "classification", "ok",
            f"template={classification.template_code}, level={classification.escalation_level}, conf={classification.confidence:.2f}",
            duration_ms=dur,
        )

        email_db.template_code = classification.template_code
        email_db.template_name = classification.template_name
        email_db.escalation_level = classification.escalation_level.value
        email_db.confidence = classification.confidence

        # --- Step 6: Prepare response ---
        response_subject = ""
        response_body = ""

        if classification.escalation_level in (EscalationLevel.AUTO_REPLY, EscalationLevel.REPLY_AND_NOTIFY):
            tmpl = _find_template_dict(templates_list, classification.template_code)
            resp = prepare_response(classification, email_obj, extracted, tmpl)
            if resp:
                response_subject, response_body = resp

        # --- Step 7: CRM sync ---
        t0 = time.time()
        bitrix_lead_id = sync_to_crm(email_obj, extracted, classification, response_sent=False)
        dur = int((time.time() - t0) * 1000)
        _log_step(session, email_db.id, "crm_sync", "ok", f"lead_id={bitrix_lead_id}", duration_ms=dur)

        email_db.bitrix_lead_id = bitrix_lead_id

        # --- Step 8: Execute action ---
        t0 = time.time()
        response_sent, manager_notified = execute_escalation(
            level=classification.escalation_level,
            email_obj=email_obj,
            extracted=extracted,
            classification=classification,
            response_subject=response_subject,
            response_body=response_body,
            bitrix_lead_id=bitrix_lead_id,
            pilot_mode=settings.pilot_mode,
        )
        dur = int((time.time() - t0) * 1000)
        _log_step(
            session, email_db.id, "action", "ok",
            f"sent={response_sent}, notified={manager_notified}",
            duration_ms=dur,
        )

        email_db.response_sent = response_sent
        email_db.manager_notified = manager_notified
        email_db.status = ProcessingStatus.PROCESSED.value
        email_db.processed_at = datetime.now(timezone.utc)
        session.commit()

        logger.info(
            "Email processed: uid=%d, from=%s, template=%s, level=%d, sent=%s",
            email_obj.uid, email_obj.from_email, classification.template_code,
            classification.escalation_level, response_sent,
        )

        return ProcessingResult(
            email_uid=email_obj.uid,
            message_id=email_obj.message_id,
            status=ProcessingStatus.PROCESSED,
            extracted_data=extracted,
            classification=classification,
            bitrix_lead_id=bitrix_lead_id,
            response_sent=response_sent,
            manager_notified=manager_notified,
        )

    except Exception as e:
        logger.exception("Pipeline error for email uid=%d from %s", email_obj.uid, email_obj.from_email)

        if email_db and email_db.id:
            try:
                _log_step(session, email_db.id, "error", "error", error=str(e))
                email_db.status = ProcessingStatus.ERROR.value
                email_db.error_message = str(e)[:2000]
                session.commit()
            except Exception:
                session.rollback()

        # Safe fallback: forward to manager
        try:
            from src.email.sender import forward_email
            forward_email(
                to_email=settings.manager_email,
                original_subject=email_obj.subject,
                original_body_text=email_obj.body_text,
                header_text=f"AI-Secretary: ошибка обработки.\nАккаунт: {email_obj.account_email}\nОшибка: {str(e)[:500]}",
                in_reply_to=email_obj.message_id,
                from_account=email_obj.account_email,
            )
        except Exception:
            logger.exception("Failed to forward error email to manager")

        return ProcessingResult(
            email_uid=email_obj.uid,
            message_id=email_obj.message_id,
            status=ProcessingStatus.ERROR,
            error_message=str(e)[:2000],
        )

    finally:
        session.close()


def _find_template_dict(templates_list: list[dict], code: str) -> dict | None:
    """Find a template dict by code from the loaded YAML list."""
    for t in templates_list:
        if t.get("code") == code:
            return t
    return None
