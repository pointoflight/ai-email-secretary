"""Celery task: process a single email through the pipeline.

Receives serialized email data, re-fetches the raw email from disk
to restore attachment bytes, then runs the full pipeline.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from src.tasks.celery_app import app

logger = logging.getLogger(__name__)


@app.task(
    name="src.tasks.process_task.process_single_email",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    acks_late=True,
)
def process_single_email(self, email_data: dict):
    """Process a single email through the AI pipeline.

    The email_data dict contains serialized email fields.
    Attachment bytes are re-loaded from the stored .eml file.
    """
    uid = email_data.get("uid", 0)
    from_email = email_data.get("from_email", "unknown")
    account_email = email_data.get("account_email", "")

    try:
        logger.info("Processing email uid=%d from %s (account: %s)", uid, from_email, account_email)

        from src.email.fetcher import get_eml_path, parse_raw_email
        from src.models.schemas import IncomingEmail
        from src.pipeline import process_email

        eml_path = get_eml_path(uid, account_email)
        if eml_path.exists():
            raw = eml_path.read_bytes()
            email_obj = parse_raw_email(uid, raw, account_email=account_email)
        else:
            logger.warning("Raw .eml not found for uid=%d, using serialized data", uid)
            date = None
            if email_data.get("date"):
                date = datetime.fromisoformat(email_data["date"])

            email_obj = IncomingEmail(
                uid=uid,
                message_id=email_data.get("message_id", f"<uid-{uid}@unknown>"),
                from_email=from_email,
                from_name=email_data.get("from_name", ""),
                to_email=email_data.get("to_email", ""),
                account_email=account_email,
                subject=email_data.get("subject", ""),
                date=date,
                body_text=email_data.get("body_text", ""),
                body_html=email_data.get("body_html", ""),
                attachments=[],
            )

        result = process_email(email_obj)

        logger.info(
            "Email uid=%d processed: status=%s, template=%s",
            uid,
            result.status.value,
            result.classification.template_code if result.classification else "N/A",
        )

        return {
            "uid": uid,
            "status": result.status.value,
            "template": result.classification.template_code if result.classification else None,
            "escalation": result.classification.escalation_level if result.classification else None,
            "account": account_email,
        }

    except Exception as exc:
        logger.exception("Error processing email uid=%d", uid)
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries))
