"""Celery task: poll all configured mailboxes for new emails and enqueue processing."""

from __future__ import annotations

import logging

from config.settings import MailboxConfig, settings
from src.tasks.celery_app import app
from src.db.database import SyncSessionLocal
from src.db.orm import AppSetting, ProcessedEmail

logger = logging.getLogger(__name__)


def _uid_key(account_email: str) -> str:
    """DB key for storing the last processed UID per account."""
    safe = account_email.replace("@", "_at_").replace(".", "_")
    return f"last_uid_{safe}"


def _get_last_uid(account_email: str) -> int:
    """Get the last processed UID for a specific mailbox."""
    session = SyncSessionLocal()
    try:
        key = _uid_key(account_email)
        setting = session.query(AppSetting).filter_by(key=key).first()
        if setting:
            return int(setting.value)
        return 0
    finally:
        session.close()


def _set_last_uid(account_email: str, uid: int) -> None:
    """Save the last processed UID for a specific mailbox."""
    session = SyncSessionLocal()
    try:
        key = _uid_key(account_email)
        setting = session.query(AppSetting).filter_by(key=key).first()
        if setting:
            setting.value = str(uid)
        else:
            setting = AppSetting(key=key, value=str(uid))
            session.add(setting)
        session.commit()
    finally:
        session.close()


def _poll_single_mailbox(mailbox: MailboxConfig) -> int:
    """Poll a single mailbox and enqueue new emails. Returns count enqueued."""
    from src.email.fetcher import fetch_new_emails
    from src.tasks.process_task import process_single_email

    last_uid = _get_last_uid(mailbox.email)
    logger.info("Polling %s (last_uid=%d)...", mailbox.email, last_uid)

    emails = fetch_new_emails(mailbox, last_uid)
    if not emails:
        return 0

    max_uid = last_uid
    enqueued = 0

    for email_obj in emails:
        # Check for duplicate processing
        session = SyncSessionLocal()
        try:
            existing = (
                session.query(ProcessedEmail)
                .filter_by(message_id=email_obj.message_id)
                .first()
            )
            if existing:
                logger.info("Skipping duplicate message_id: %s", email_obj.message_id)
                max_uid = max(max_uid, email_obj.uid)
                continue
        finally:
            session.close()

        email_data = {
            "uid": email_obj.uid,
            "message_id": email_obj.message_id,
            "from_email": email_obj.from_email,
            "from_name": email_obj.from_name,
            "to_email": email_obj.to_email,
            "account_email": email_obj.account_email,
            "subject": email_obj.subject,
            "date": email_obj.date.isoformat() if email_obj.date else None,
            "body_text": email_obj.body_text,
            "body_html": email_obj.body_html,
            "attachments": [
                {
                    "filename": att.filename,
                    "content_type": att.content_type,
                    "size": att.size,
                }
                for att in email_obj.attachments
            ],
        }

        process_single_email.delay(email_data)
        enqueued += 1
        max_uid = max(max_uid, email_obj.uid)

    if max_uid > last_uid:
        _set_last_uid(mailbox.email, max_uid)

    return enqueued


@app.task(name="src.tasks.poll_task.poll_inbox", bind=True, max_retries=2)
def poll_inbox(self):
    """Poll all configured Yandex mailboxes for new emails."""
    try:
        mailboxes = settings.get_mailboxes()
        if not mailboxes:
            logger.warning("No mailboxes configured")
            return {"status": "ok", "new_emails": 0, "mailboxes": 0}

        total_enqueued = 0
        results = {}

        for mailbox in mailboxes:
            try:
                count = _poll_single_mailbox(mailbox)
                total_enqueued += count
                results[mailbox.email] = count
                logger.info("Mailbox %s: %d new email(s)", mailbox.email, count)
            except Exception:
                logger.exception("Error polling mailbox %s", mailbox.email)
                results[mailbox.email] = "error"

        logger.info(
            "Poll complete: %d mailbox(es), %d total new email(s)",
            len(mailboxes), total_enqueued,
        )
        return {
            "status": "ok",
            "new_emails": total_enqueued,
            "mailboxes": results,
        }

    except Exception as exc:
        logger.exception("Error in poll_inbox")
        raise self.retry(exc=exc, countdown=60)


@app.task(name="src.tasks.poll_task.health_check")
def health_check():
    """Periodic health check: verify DB connectivity and list configured mailboxes."""
    status = {"db": False, "timestamp": None, "mailboxes": []}

    try:
        session = SyncSessionLocal()
        session.execute("SELECT 1")  # noqa
        session.close()
        status["db"] = True
    except Exception as e:
        logger.error("Health check DB failed: %s", e)

    status["mailboxes"] = [mb.email for mb in settings.get_mailboxes()]

    from datetime import datetime, timezone
    status["timestamp"] = datetime.now(timezone.utc).isoformat()

    logger.info("Health check: %s", status)
    return status
