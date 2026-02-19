"""CRM lead management — find or create leads, add comments, attach files.

Orchestrates Bitrix24 API calls for the pipeline's CRM sync step.
"""

from __future__ import annotations

import json
import logging
from typing import Optional

from config.settings import settings
from src.crm import client as b24
from src.models.schemas import (
    Attachment,
    ClassificationResult,
    ExtractedData,
    IncomingEmail,
)

logger = logging.getLogger(__name__)

REQUEST_TYPE_RU: dict[str, str] = {
    "price_inquiry": "Запрос цен",
    "availability_check": "Проверка наличия",
    "order_placement": "Размещение заказа",
    "order_status": "Статус заказа",
    "technical_question": "Технический вопрос",
    "documentation_request": "Запрос документации",
    "sample_request": "Запрос образцов",
    "delivery_inquiry": "Вопрос по доставке",
    "payment_question": "Вопрос по оплате",
    "complaint": "Жалоба",
    "claim": "Претензия",
    "return_request": "Возврат",
    "warranty_question": "Гарантийный вопрос",
    "partnership_proposal": "Предложение о партнёрстве",
    "meeting_request": "Запрос на встречу",
    "general_inquiry": "Общий запрос",
    "feedback": "Обратная связь",
    "price_negotiation": "Обсуждение цен",
    "discount_request": "Запрос скидки",
    "payment_terms": "Условия оплаты",
    "custom_clearance": "Таможенное оформление",
    "bulk_order": "Оптовый заказ",
    "repeat_order": "Повторный заказ",
    "catalog_request": "Запрос каталога",
    "company_info": "Информация о компании",
    "supplier_registration": "Регистрация поставщика",
    "tender_invitation": "Приглашение на тендер",
    "logistics_issue": "Проблема с доставкой",
    "invoice_request": "Запрос счёта",
    "other": "Прочее",
}


def _request_type_label(code: str) -> str:
    """Return a human-readable Russian label for a request_type code."""
    return REQUEST_TYPE_RU.get(code, code)


def _build_lead_title(extracted: ExtractedData) -> str:
    """Build a lead title from extracted data."""
    parts = []
    if extracted.company_name:
        parts.append(extracted.company_name)
    if extracted.request_type:
        parts.append(_request_type_label(extracted.request_type))
    return " — ".join(parts) if parts else "Новый запрос"


def _build_comment(
    extracted: ExtractedData,
    classification: ClassificationResult,
    response_sent: bool,
) -> str:
    """Build a detailed comment for the CRM timeline."""
    lines = [
        "📧 AI-Secretary обработал входящее письмо",
        "",
        f"Тип запроса: {_request_type_label(extracted.request_type)}",
        f"Язык: {extracted.language}",
        f"Резюме: {extracted.summary}",
        "",
        f"Шаблон: {classification.template_code} ({classification.template_name})",
        f"Уровень эскалации: {classification.escalation_level}",
        f"Уверенность AI: {classification.confidence:.0%}",
        f"Автоответ отправлен: {'Да' if response_sent else 'Нет'}",
    ]

    if extracted.items:
        lines.append("")
        lines.append(f"Позиции ({len(extracted.items)}):")
        for i, item in enumerate(extracted.items[:30], 1):
            parts = []
            if item.part_number:
                parts.append(item.part_number)
            if item.name:
                parts.append(item.name)
            if item.manufacturer:
                parts.append(f"[{item.manufacturer}]")
            if item.quantity is not None:
                parts.append(f"×{item.quantity}")
            lines.append(f"  {i}. {' '.join(parts)}")

    return "\n".join(lines)


def sync_to_crm(
    email_obj: IncomingEmail,
    extracted: ExtractedData,
    classification: ClassificationResult,
    response_sent: bool,
) -> Optional[int]:
    """Sync processing results to Bitrix24.

    Finds or creates a lead, adds a comment with the AI processing summary,
    and attaches files.

    Returns the lead ID or None if CRM sync failed.
    """
    if not settings.bitrix24_webhook_url:
        logger.warning("Bitrix24 webhook URL not configured, skipping CRM sync")
        return None

    try:
        lead_id = _find_or_create_lead(email_obj, extracted)
    except Exception:
        logger.exception("Failed to find/create lead for %s", email_obj.from_email)
        return None

    try:
        comment = _build_comment(extracted, classification, response_sent)
        b24.add_timeline_comment("lead", lead_id, comment)
    except Exception:
        logger.exception("Failed to add comment to lead #%d", lead_id)

    for att in email_obj.attachments[:5]:
        try:
            b24.upload_file_to_lead(lead_id, att.filename, att.data)
        except Exception:
            logger.exception("Failed to upload %s to lead #%d", att.filename, lead_id)

    logger.info("CRM sync complete: lead #%d for %s", lead_id, email_obj.from_email)
    return lead_id


def _find_or_create_lead(
    email_obj: IncomingEmail,
    extracted: ExtractedData,
) -> int:
    """Find an existing open lead for the sender, or create a new one."""
    contact_id = b24.find_contact_by_email(email_obj.from_email)

    if contact_id:
        logger.info("Found existing contact #%d for %s", contact_id, email_obj.from_email)
        leads = b24.find_leads_by_contact(contact_id)
        if leads:
            lead_id = int(leads[0]["ID"])
            logger.info("Found existing open lead #%d", lead_id)
            _update_lead_with_new_data(lead_id, extracted, email_obj)
            return lead_id

    lead_fields = {
        "TITLE": _build_lead_title(extracted),
        "NAME": extracted.sender_name or email_obj.from_name,
        "COMPANY_TITLE": extracted.company_name,
        "EMAIL": [{"VALUE": email_obj.from_email, "VALUE_TYPE": "WORK"}],
        "SOURCE_ID": "EMAIL",
        "COMMENTS": extracted.summary,
    }

    if contact_id:
        lead_fields["CONTACT_ID"] = contact_id

    lead_id = b24.create_lead(lead_fields)
    logger.info("Created new lead #%d for %s", lead_id, email_obj.from_email)
    return lead_id


def _update_lead_with_new_data(
    lead_id: int,
    extracted: ExtractedData,
    email_obj: IncomingEmail,
) -> None:
    """Update an existing lead with information from the new email."""
    update_fields = {}

    if extracted.company_name:
        update_fields["COMPANY_TITLE"] = extracted.company_name

    if update_fields:
        try:
            b24.update_lead(lead_id, update_fields)
        except Exception:
            logger.exception("Failed to update lead #%d", lead_id)
