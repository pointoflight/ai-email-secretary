"""Telegram Bot API notifications.

Sends manager-level notifications to a Telegram chat so the client
gets the same information as the manager email — instantly on their phone.
"""

from __future__ import annotations

import logging

import httpx

from config.settings import settings

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"
MAX_MESSAGE_LENGTH = 4096


def _is_configured() -> bool:
    """Check if Telegram credentials are set."""
    return bool(settings.telegram_bot_token and settings.telegram_chat_id)


def _truncate(text: str, limit: int = MAX_MESSAGE_LENGTH) -> str:
    """Truncate text to fit Telegram's message length limit."""
    if len(text) <= limit:
        return text
    return text[: limit - 30] + "\n\n… (сообщение обрезано)"


def _escape_html(text: str) -> str:
    """Escape HTML special characters for Telegram HTML parse mode."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def send_telegram(text: str, parse_mode: str | None = None) -> bool:
    """Send a plain text message to the configured Telegram chat.

    Args:
        text: Message body (plain text or HTML depending on parse_mode).
        parse_mode: "HTML" or None for plain text.

    Returns:
        True if sent successfully, False otherwise.
    """
    if not _is_configured():
        logger.debug("Telegram not configured, skipping notification")
        return False

    url = TELEGRAM_API.format(token=settings.telegram_bot_token)
    payload: dict = {
        "chat_id": settings.telegram_chat_id,
        "text": _truncate(text),
    }
    if parse_mode:
        payload["parse_mode"] = parse_mode

    try:
        with httpx.Client(timeout=15) as client:
            resp = client.post(url, json=payload)
            if resp.status_code == 200:
                logger.info("Telegram notification sent")
                return True
            else:
                logger.warning(
                    "Telegram API error %d: %s",
                    resp.status_code,
                    resp.text[:300],
                )
                return False
    except Exception:
        logger.exception("Failed to send Telegram notification")
        return False


def notify_manager_telegram(
    subject: str,
    body: str,
    level: int = 1,
) -> bool:
    """Format and send a manager notification to Telegram.

    Mirrors what the manager receives by email.

    Args:
        subject: Email subject line.
        body: Full email body text sent to the manager.
        level: Escalation level (1, 2, or 3) for the header emoji.
    """
    if not _is_configured():
        return False

    emoji = {1: "📩", 2: "⚠️", 3: "🚨"}.get(level, "📩")

    header = f"{emoji} <b>{_escape_html(subject)}</b>"
    content = _escape_html(body)

    message = f"{header}\n\n{content}"

    return send_telegram(message, parse_mode="HTML")
