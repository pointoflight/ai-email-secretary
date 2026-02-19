"""Yandex IMAP email fetcher.

Connects to Yandex IMAP, fetches unread emails, parses MIME,
and returns structured IncomingEmail objects.
"""

from __future__ import annotations

import email
import email.header
import email.policy
import email.utils
import logging
import os
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Optional

from imapclient import IMAPClient

from config.settings import MailboxConfig, settings
from src.models.schemas import Attachment, IncomingEmail

logger = logging.getLogger(__name__)

STORAGE_BASE = Path(os.environ.get("EMAIL_STORAGE_DIR", "/app/storage/eml"))


def _storage_dir_for(account_email: str) -> Path:
    """Return a per-account storage directory to avoid UID collisions."""
    safe_name = account_email.replace("@", "_at_").replace(".", "_")
    return STORAGE_BASE / safe_name


def _decode_header(value: str | None) -> str:
    """Decode RFC 2047 encoded header value."""
    if not value:
        return ""
    parts = email.header.decode_header(value)
    decoded = []
    for part, charset in parts:
        if isinstance(part, bytes):
            decoded.append(part.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(part)
    return " ".join(decoded)


def _parse_address(addr_str: str | None) -> tuple[str, str]:
    """Extract (display_name, email_address) from a From header."""
    if not addr_str:
        return ("", "")
    name, address = email.utils.parseaddr(addr_str)
    return (_decode_header(name), address.lower())


def _extract_body(msg: EmailMessage) -> tuple[str, str]:
    """Return (plain_text, html) body from a MIME message."""
    text_body = ""
    html_body = ""

    if msg.is_multipart():
        for part in msg.walk():
            ct = part.get_content_type()
            disp = str(part.get("Content-Disposition", ""))
            if "attachment" in disp:
                continue
            if ct == "text/plain" and not text_body:
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    text_body = payload.decode(charset, errors="replace")
            elif ct == "text/html" and not html_body:
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    html_body = payload.decode(charset, errors="replace")
    else:
        ct = msg.get_content_type()
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            text = payload.decode(charset, errors="replace")
            if ct == "text/html":
                html_body = text
            else:
                text_body = text

    return (text_body, html_body)


def _extract_attachments(msg: EmailMessage) -> list[Attachment]:
    """Extract file attachments from a MIME message."""
    attachments: list[Attachment] = []
    if not msg.is_multipart():
        return attachments

    for part in msg.walk():
        disp = str(part.get("Content-Disposition", ""))
        ct = part.get_content_type()

        is_attachment = "attachment" in disp
        is_inline_image = ct.startswith("image/") and "inline" in disp

        if not (is_attachment or is_inline_image):
            continue

        payload = part.get_payload(decode=True)
        if not payload:
            continue

        filename = part.get_filename()
        if filename:
            filename = _decode_header(filename)
        else:
            ext = ct.split("/")[-1] if "/" in ct else "bin"
            filename = f"attachment.{ext}"

        attachments.append(
            Attachment(
                filename=filename,
                content_type=ct,
                size=len(payload),
                data=payload,
            )
        )

    return attachments


def _save_raw_eml(uid: int, raw: bytes, account_email: str = "") -> None:
    """Persist raw .eml to disk for audit (in per-account directory)."""
    storage = _storage_dir_for(account_email) if account_email else STORAGE_BASE
    storage.mkdir(parents=True, exist_ok=True)
    path = storage / f"{uid}.eml"
    path.write_bytes(raw)


def get_eml_path(uid: int, account_email: str = "") -> Path:
    """Return the path to a stored .eml file."""
    storage = _storage_dir_for(account_email) if account_email else STORAGE_BASE
    return storage / f"{uid}.eml"


def parse_raw_email(uid: int, raw: bytes, account_email: str = "") -> IncomingEmail:
    """Parse raw email bytes into an IncomingEmail model."""
    msg = email.message_from_bytes(raw, policy=email.policy.default)

    from_name, from_email_addr = _parse_address(msg.get("From"))
    _, to_email_addr = _parse_address(msg.get("To"))

    subject = _decode_header(msg.get("Subject"))
    message_id = msg.get("Message-ID", f"<uid-{uid}@unknown>")

    date_str = msg.get("Date")
    date: Optional[datetime] = None
    if date_str:
        parsed = email.utils.parsedate_to_datetime(date_str)
        date = parsed.astimezone(timezone.utc) if parsed else None

    text_body, html_body = _extract_body(msg)
    attachments = _extract_attachments(msg)

    return IncomingEmail(
        uid=uid,
        message_id=message_id,
        from_email=from_email_addr,
        from_name=from_name,
        to_email=to_email_addr,
        account_email=account_email,
        subject=subject,
        date=date,
        body_text=text_body,
        body_html=html_body,
        attachments=attachments,
        raw_eml=raw,
    )


def fetch_new_emails(
    mailbox: MailboxConfig,
    last_uid: int = 0,
) -> list[IncomingEmail]:
    """Connect to a Yandex IMAP mailbox and fetch emails newer than last_uid.

    Args:
        mailbox: The mailbox configuration to connect to.
        last_uid: Fetch only emails with UID greater than this.

    Returns a list of IncomingEmail objects sorted by UID ascending.
    """
    logger.info("Connecting to IMAP %s:%s for %s", mailbox.imap_host, mailbox.imap_port, mailbox.email)

    emails: list[IncomingEmail] = []

    with IMAPClient(mailbox.imap_host, port=mailbox.imap_port, ssl=True) as client:
        client.login(mailbox.email, mailbox.password)
        client.select_folder("INBOX", readonly=True)

        if last_uid > 0:
            criteria = [u"UID", f"{last_uid + 1}:*"]
        else:
            criteria = [u"UNSEEN"]

        uids = client.search(criteria)
        if not uids:
            logger.info("No new emails in %s", mailbox.email)
            return []

        if last_uid > 0:
            uids = [u for u in uids if u > last_uid]
        if not uids:
            return []

        logger.info("Found %d new email(s) in %s, fetching...", len(uids), mailbox.email)

        raw_messages = client.fetch(uids, ["RFC822"])

        for uid_val, data in raw_messages.items():
            raw = data.get(b"RFC822", b"")
            if not raw:
                continue
            try:
                _save_raw_eml(uid_val, raw, mailbox.email)
                parsed = parse_raw_email(uid_val, raw, account_email=mailbox.email)
                emails.append(parsed)
            except Exception:
                logger.exception("Failed to parse email UID %s in %s", uid_val, mailbox.email)

    emails.sort(key=lambda e: e.uid)
    logger.info("Fetched and parsed %d email(s) from %s", len(emails), mailbox.email)
    return emails
