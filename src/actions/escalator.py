"""Escalation actions — notify manager and/or forward emails.

Level 1: No escalation (auto-reply only).
Level 2: Auto-reply to client + summary email to manager.
Level 3: Forward original to manager, NO reply to client.

All manager notifications are also mirrored to Telegram (if configured).
"""

from __future__ import annotations

import json
import logging

from config.settings import settings
from src.email.sender import forward_email, send_email
from src.models.schemas import (
    ClassificationResult,
    EscalationLevel,
    ExtractedData,
    IncomingEmail,
)
from src.notifications.telegram import notify_manager_telegram

logger = logging.getLogger(__name__)


def _get_runtime_settings() -> tuple[bool, str]:
    """Read manager notification settings from the DB at runtime.

    Returns (email_enabled, manager_email).
    Falls back to env-var defaults when no DB overrides exist.
    """
    email_enabled = settings.notify_manager_email
    manager_email = settings.manager_email
    try:
        from src.db.database import SyncSessionLocal
        from src.db.orm import AppSetting

        with SyncSessionLocal() as db:
            rows = (
                db.query(AppSetting)
                .filter(AppSetting.key.in_(["notify_manager_email", "manager_email"]))
                .all()
            )
            for row in rows:
                if row.key == "notify_manager_email":
                    email_enabled = str(row.value).lower() in ("true", "1", "yes")
                elif row.key == "manager_email":
                    manager_email = row.value
    except Exception:
        logger.debug("Could not read runtime settings from DB, using env defaults")
    return email_enabled, manager_email


def _build_manager_summary(
    email_obj: IncomingEmail,
    extracted: ExtractedData,
    classification: ClassificationResult,
    bitrix_lead_id: int | None = None,
) -> str:
    """Build a rich summary email body for the manager."""
    lines = [
        "🤖 AI-Secretary: новое письмо требует вашего внимания",
        "",
        f"От: {extracted.sender_name} <{email_obj.from_email}>",
        f"Компания: {extracted.company_name or 'не определена'}",
        f"Тема: {email_obj.subject}",
        f"Тип запроса: {extracted.request_type}",
        f"Язык: {extracted.language}",
        f"Срочность: {extracted.urgency}",
        "",
        f"Шаблон: {classification.template_code} ({classification.template_name})",
        f"Уровень эскалации: {classification.escalation_level}",
        f"Уверенность AI: {classification.confidence:.0%}",
        f"Обоснование: {classification.reasoning}",
    ]

    if bitrix_lead_id:
        lines.append(f"Bitrix24 лид: #{bitrix_lead_id}")

    if extracted.items:
        lines.append("")
        lines.append(f"Позиции ({len(extracted.items)}):")
        for i, item in enumerate(extracted.items[:20], 1):
            parts = []
            if item.part_number:
                parts.append(item.part_number)
            if item.name:
                parts.append(item.name)
            if item.manufacturer:
                parts.append(f"[{item.manufacturer}]")
            if item.quantity is not None:
                parts.append(f"x{item.quantity}")
            lines.append(f"  {i}. {' '.join(parts)}")
        if len(extracted.items) > 20:
            lines.append(f"  ... ещё {len(extracted.items) - 20} позиций")

    lines.append("")
    lines.append("=" * 60)
    lines.append("ОРИГИНАЛЬНОЕ ПИСЬМО:")
    lines.append("=" * 60)
    lines.append(email_obj.body_text[:5000] if email_obj.body_text else "(пустое тело письма)")

    return "\n".join(lines)


def execute_escalation(
    level: EscalationLevel,
    email_obj: IncomingEmail,
    extracted: ExtractedData,
    classification: ClassificationResult,
    response_subject: str = "",
    response_body: str = "",
    bitrix_lead_id: int | None = None,
    pilot_mode: bool = False,
) -> tuple[bool, bool]:
    """Execute the appropriate escalation action.

    Returns (response_sent, manager_notified).
    """
    response_sent = False
    manager_notified = False
    send_manager_emails, mgr_email = _get_runtime_settings()

    # Replies should come from the same account that received the email
    acct = email_obj.account_email

    if level == EscalationLevel.AUTO_REPLY:
        if response_subject and response_body:
            if pilot_mode:
                _send_pilot_review(
                    email_obj, response_subject, response_body,
                    classification,
                    send_manager_emails=send_manager_emails,
                    manager_email=mgr_email,
                )
                manager_notified = True
            else:
                send_email(
                    to_email=email_obj.from_email,
                    subject=response_subject,
                    body_text=response_body,
                    in_reply_to=email_obj.message_id,
                    from_account=acct,
                )
                response_sent = True
                logger.info("Level 1: Auto-reply sent to %s from %s", email_obj.from_email, acct)

    elif level == EscalationLevel.REPLY_AND_NOTIFY:
        if response_subject and response_body:
            if pilot_mode:
                _send_pilot_review(
                    email_obj, response_subject, response_body,
                    classification,
                    send_manager_emails=send_manager_emails,
                    manager_email=mgr_email,
                )
            else:
                send_email(
                    to_email=email_obj.from_email,
                    subject=response_subject,
                    body_text=response_body,
                    in_reply_to=email_obj.message_id,
                    from_account=acct,
                )
                response_sent = True
                logger.info("Level 2: Reply sent to %s from %s", email_obj.from_email, acct)

        summary = _build_manager_summary(email_obj, extracted, classification, bitrix_lead_id)
        mgr_subject = f"[AI-Secretary] {extracted.request_type}: {email_obj.subject}"

        if send_manager_emails:
            send_email(
                to_email=mgr_email,
                subject=mgr_subject,
                body_text=summary,
                from_account=acct,
            )
            logger.info("Level 2: Manager notified at %s", mgr_email)
        else:
            logger.info("Level 2: Manager email disabled, skipping email to %s", mgr_email)

        manager_notified = True

        # Always mirror to Telegram regardless of email toggle
        notify_manager_telegram(mgr_subject, summary, level=2)

    elif level == EscalationLevel.FORWARD_ONLY:
        header = (
            f"AI-Secretary: эскалация уровня 3\n"
            f"Причина: {classification.reasoning}\n"
            f"Тип: {extracted.request_type} | Язык: {extracted.language}"
        )
        if bitrix_lead_id:
            header += f"\nBitrix24 лид: #{bitrix_lead_id}"

        fwd_subject = f"Fwd: {email_obj.subject}"
        fwd_body = f"{header}\n\n{'=' * 60}\nОРИГИНАЛЬНОЕ ПИСЬМО:\n{'=' * 60}\n"
        fwd_body += f"От: {email_obj.from_email}\nТема: {email_obj.subject}\n\n"
        fwd_body += email_obj.body_text[:5000] if email_obj.body_text else "(пустое)"

        if send_manager_emails:
            forward_email(
                to_email=mgr_email,
                original_subject=email_obj.subject,
                original_body_text=email_obj.body_text,
                header_text=header,
                in_reply_to=email_obj.message_id,
                from_account=acct,
            )
            logger.info("Level 3: Email forwarded to manager %s", mgr_email)
        else:
            logger.info("Level 3: Manager email disabled, skipping forward to %s", mgr_email)

        manager_notified = True

        # Always mirror to Telegram regardless of email toggle
        notify_manager_telegram(fwd_subject, fwd_body, level=3)

    return response_sent, manager_notified


def _send_pilot_review(
    email_obj: IncomingEmail,
    response_subject: str,
    response_body: str,
    classification: ClassificationResult,
    send_manager_emails: bool = True,
    manager_email: str = "",
) -> None:
    """In pilot mode, send the would-be reply to the manager for review."""
    mgr_email = manager_email or settings.manager_email

    review_text = (
        f"[PILOT] AI-Secretary хотел бы отправить этот ответ:\n"
        f"Аккаунт: {email_obj.account_email}\n"
        f"{'=' * 60}\n"
        f"Кому: {email_obj.from_email}\n"
        f"Тема: {response_subject}\n"
        f"Шаблон: {classification.template_code}\n"
        f"Уверенность: {classification.confidence:.0%}\n"
        f"{'=' * 60}\n\n"
        f"{response_body}\n\n"
        f"{'=' * 60}\n"
        f"ОРИГИНАЛЬНОЕ ПИСЬМО:\n"
        f"{'=' * 60}\n"
        f"От: {email_obj.from_email}\n"
        f"Тема: {email_obj.subject}\n\n"
        f"{email_obj.body_text[:3000]}"
    )

    pilot_subject = f"[PILOT REVIEW] {email_obj.subject}"

    if send_manager_emails:
        send_email(
            to_email=mgr_email,
            subject=pilot_subject,
            body_text=review_text,
            from_account=email_obj.account_email,
        )
        logger.info("Pilot review sent to %s for email from %s", mgr_email, email_obj.from_email)
    else:
        logger.info("Pilot review: manager email disabled, skipping email for %s", email_obj.from_email)

    # Always mirror to Telegram regardless of email toggle
    notify_manager_telegram(pilot_subject, review_text, level=classification.escalation_level.value)
