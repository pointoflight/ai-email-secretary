"""SMTP email sender via Yandex.

Sends plain text + HTML replies, supports reply-to-thread
via In-Reply-To and References headers.
Supports sending from multiple accounts — replies go out from
the same address that originally received the email.
"""

from __future__ import annotations

import logging
import smtplib
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid

from config.settings import MailboxConfig, settings

logger = logging.getLogger(__name__)

_MIN_SEND_INTERVAL = 1.0
_last_send_time: float = 0.0


def _rate_limit() -> None:
    """Simple rate limiter to stay within Yandex sending limits."""
    global _last_send_time
    now = time.time()
    elapsed = now - _last_send_time
    if elapsed < _MIN_SEND_INTERVAL:
        time.sleep(_MIN_SEND_INTERVAL - elapsed)
    _last_send_time = time.time()


def _resolve_mailbox(from_account: str = "") -> MailboxConfig:
    """Resolve which mailbox to send from.

    If from_account is given, find its config. Otherwise use the first mailbox.
    """
    if from_account:
        mb = settings.get_mailbox_by_email(from_account)
        if mb:
            return mb

    mailboxes = settings.get_mailboxes()
    if mailboxes:
        return mailboxes[0]

    # Ultimate fallback to legacy settings
    return MailboxConfig(
        email=settings.yandex_email,
        password=settings.yandex_password,
        smtp_host=settings.yandex_smtp_host,
        smtp_port=settings.yandex_smtp_port,
    )


def send_email(
    to_email: str,
    subject: str,
    body_text: str,
    body_html: str = "",
    in_reply_to: str = "",
    references: str = "",
    from_account: str = "",
) -> str:
    """Send an email via Yandex SMTP.

    Args:
        from_account: The monitored account email to send from.
                      If empty, uses the first configured mailbox.

    Returns the Message-ID of the sent email.
    """
    mailbox = _resolve_mailbox(from_account)

    msg = MIMEMultipart("alternative")
    msg["From"] = formataddr((settings.company_name, mailbox.email))
    msg["To"] = to_email
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg_id = make_msgid(domain=mailbox.email.split("@")[-1])
    msg["Message-ID"] = msg_id

    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = references or in_reply_to

    msg.attach(MIMEText(body_text, "plain", "utf-8"))
    if body_html:
        msg.attach(MIMEText(body_html, "html", "utf-8"))

    _rate_limit()

    logger.info("Sending email from %s to %s, subject: %s", mailbox.email, to_email, subject)

    with smtplib.SMTP_SSL(mailbox.smtp_host, mailbox.smtp_port) as smtp:
        smtp.login(mailbox.email, mailbox.password)
        smtp.send_message(msg)

    logger.info("Email sent from %s, Message-ID: %s", mailbox.email, msg_id)
    return msg_id


def forward_email(
    to_email: str,
    original_subject: str,
    original_body_text: str,
    header_text: str = "",
    in_reply_to: str = "",
    from_account: str = "",
) -> str:
    """Forward an email to the manager with an optional header."""
    subject = f"Fwd: {original_subject}"

    body = ""
    if header_text:
        body += f"{header_text}\n\n{'=' * 60}\n\n"
    body += original_body_text

    return send_email(
        to_email=to_email,
        subject=subject,
        body_text=body,
        in_reply_to=in_reply_to,
        from_account=from_account,
    )
