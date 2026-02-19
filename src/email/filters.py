"""Email filters: spam, auto-reply, and irrelevance detection.

Each filter returns (should_skip: bool, reason: FilterReason | None).
"""

from __future__ import annotations

import email
import email.policy
import logging
import re
from typing import Optional

from src.models.schemas import FilterReason, IncomingEmail

logger = logging.getLogger(__name__)

AUTO_REPLY_HEADERS = {
    "auto-submitted": ["auto-replied", "auto-generated", "auto-notified"],
    "x-autoreply": [],
    "x-auto-response-suppress": [],
    "x-autorespond": [],
    "precedence": ["bulk", "junk", "list"],
}

AUTO_REPLY_SUBJECT_PATTERNS = [
    re.compile(r"automatic reply", re.IGNORECASE),
    re.compile(r"auto.?reply", re.IGNORECASE),
    re.compile(r"out of office", re.IGNORECASE),
    re.compile(r"автоответ", re.IGNORECASE),
    re.compile(r"отсутстви[ея]", re.IGNORECASE),
    re.compile(r"不在办公室", re.IGNORECASE),  # Chinese OOO
    re.compile(r"Delivery Status Notification", re.IGNORECASE),
    re.compile(r"Mail delivery failed", re.IGNORECASE),
    re.compile(r"Undeliverable", re.IGNORECASE),
    re.compile(r"Returned mail", re.IGNORECASE),
    re.compile(r"failure notice", re.IGNORECASE),
]

SPAM_SENDER_PATTERNS = [
    re.compile(r"noreply@", re.IGNORECASE),
    re.compile(r"no-reply@", re.IGNORECASE),
    re.compile(r"mailer-daemon@", re.IGNORECASE),
    re.compile(r"postmaster@", re.IGNORECASE),
]


def _check_auto_reply_headers(raw_eml: bytes) -> bool:
    """Check email headers for auto-reply indicators."""
    msg = email.message_from_bytes(raw_eml, policy=email.policy.default)

    for header_name, known_values in AUTO_REPLY_HEADERS.items():
        value = msg.get(header_name, "")
        if not value:
            continue
        if not known_values:
            return True
        for kv in known_values:
            if kv.lower() in value.lower():
                return True
    return False


def check_auto_reply(em: IncomingEmail) -> tuple[bool, Optional[FilterReason]]:
    """Detect auto-replies and delivery status notifications."""
    if em.raw_eml and _check_auto_reply_headers(em.raw_eml):
        logger.info("Filtered auto-reply: %s from %s", em.subject, em.from_email)
        return True, FilterReason.AUTO_REPLY

    for pattern in AUTO_REPLY_SUBJECT_PATTERNS:
        if pattern.search(em.subject):
            logger.info("Filtered auto-reply by subject: %s", em.subject)
            return True, FilterReason.AUTO_REPLY

    return False, None


def check_spam(em: IncomingEmail) -> tuple[bool, Optional[FilterReason]]:
    """Basic spam heuristics."""
    for pattern in SPAM_SENDER_PATTERNS:
        if pattern.search(em.from_email):
            logger.info("Filtered spam sender: %s", em.from_email)
            return True, FilterReason.SPAM

    if not em.body_text.strip() and not em.body_html.strip() and not em.attachments:
        logger.info("Filtered empty email from %s", em.from_email)
        return True, FilterReason.SPAM

    return False, None


def check_relevance_quick(em: IncomingEmail) -> tuple[bool, Optional[FilterReason]]:
    """Quick rule-based relevance check (no LLM needed for obvious cases).

    Returns (should_skip, reason). For borderline cases, returns (False, None)
    and the LLM-based check in the pipeline will handle it.
    """
    text = (em.subject + " " + em.body_text).lower()

    newsletter_indicators = [
        "unsubscribe",
        "отписаться",
        "рассылка",
        "newsletter",
        "click here to unsubscribe",
    ]
    score = sum(1 for ind in newsletter_indicators if ind in text)
    if score >= 2:
        logger.info("Filtered likely newsletter from %s", em.from_email)
        return True, FilterReason.IRRELEVANT

    return False, None


def run_all_filters(em: IncomingEmail) -> tuple[bool, Optional[FilterReason]]:
    """Run all filters in order. Returns (should_skip, reason)."""
    for check_fn in [check_auto_reply, check_spam, check_relevance_quick]:
        should_skip, reason = check_fn(em)
        if should_skip:
            return True, reason
    return False, None
