"""Bitrix24 REST API client using incoming webhooks.

Provides low-level methods for CRM operations with rate limiting
and retry logic.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Optional

import httpx

from config.settings import settings

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT = 30
MAX_RETRIES = 3
RETRY_BACKOFF = 1.5
RATE_LIMIT_INTERVAL = 0.5

_last_request_time: float = 0.0


def _rate_limit() -> None:
    """Enforce minimum interval between requests (~2 req/sec)."""
    global _last_request_time
    now = time.time()
    elapsed = now - _last_request_time
    if elapsed < RATE_LIMIT_INTERVAL:
        time.sleep(RATE_LIMIT_INTERVAL - elapsed)
    _last_request_time = time.time()


def _call(method: str, params: dict | None = None) -> dict[str, Any]:
    """Make a Bitrix24 REST API call with retry logic.

    Args:
        method: Bitrix24 REST method (e.g. 'crm.lead.add').
        params: Method parameters.

    Returns:
        The 'result' field from the Bitrix24 response.

    Raises:
        RuntimeError: If all retries fail.
    """
    url = f"{settings.bitrix24_webhook_url.rstrip('/')}/{method}"
    params = params or {}

    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        _rate_limit()
        try:
            with httpx.Client(timeout=REQUEST_TIMEOUT) as client:
                resp = client.post(url, json=params)

            if resp.status_code == 200:
                data = resp.json()
                if "result" in data:
                    return data["result"]
                return data

            if resp.status_code == 503:
                wait = RETRY_BACKOFF * attempt
                logger.warning(
                    "Bitrix24 rate limit (503), retrying in %.1fs (attempt %d/%d)",
                    wait, attempt, MAX_RETRIES,
                )
                time.sleep(wait)
                continue

            resp.raise_for_status()

        except Exception as e:
            last_error = e
            if attempt < MAX_RETRIES:
                wait = RETRY_BACKOFF * attempt
                logger.warning(
                    "Bitrix24 API error: %s, retrying in %.1fs (attempt %d/%d)",
                    e, wait, attempt, MAX_RETRIES,
                )
                time.sleep(wait)
            else:
                logger.error("Bitrix24 API failed after %d attempts: %s", MAX_RETRIES, e)

    raise RuntimeError(f"Bitrix24 API call failed after {MAX_RETRIES} attempts: {last_error}")


# ---------------------------------------------------------------------------
# Contacts
# ---------------------------------------------------------------------------

def find_contact_by_email(email_addr: str) -> Optional[int]:
    """Find a contact in Bitrix24 by email address.

    Returns the contact ID or None.
    """
    result = _call("crm.contact.list", {
        "filter": {"EMAIL": email_addr},
        "select": ["ID"],
    })
    if result and isinstance(result, list) and len(result) > 0:
        return int(result[0]["ID"])
    return None


def get_contact(contact_id: int) -> dict[str, Any]:
    """Get full contact data by ID."""
    return _call("crm.contact.get", {"id": contact_id})


# ---------------------------------------------------------------------------
# Leads
# ---------------------------------------------------------------------------

def find_leads_by_contact(contact_id: int) -> list[dict]:
    """Find open leads associated with a contact."""
    result = _call("crm.lead.list", {
        "filter": {
            "CONTACT_ID": contact_id,
            "STATUS_SEMANTIC_ID": "P",  # P = processing (open)
        },
        "select": ["ID", "TITLE", "STATUS_ID", "DATE_CREATE"],
        "order": {"DATE_CREATE": "DESC"},
    })
    if isinstance(result, list):
        return result
    return []


def create_lead(fields: dict[str, Any]) -> int:
    """Create a new lead and return its ID."""
    result = _call("crm.lead.add", {"fields": fields})
    lead_id = int(result)
    logger.info("Created Bitrix24 lead #%d", lead_id)
    return lead_id


def update_lead(lead_id: int, fields: dict[str, Any]) -> bool:
    """Update an existing lead's fields."""
    result = _call("crm.lead.update", {"id": lead_id, "fields": fields})
    return bool(result)


# ---------------------------------------------------------------------------
# Timeline / Comments
# ---------------------------------------------------------------------------

def add_timeline_comment(
    entity_type: str,
    entity_id: int,
    comment: str,
) -> Optional[int]:
    """Add a timeline comment to a CRM entity (lead, contact, deal).

    entity_type: 'lead', 'contact', 'deal'
    """
    type_map = {"lead": 1, "contact": 3, "deal": 2}
    owner_type_id = type_map.get(entity_type, 1)

    result = _call("crm.timeline.comment.add", {
        "fields": {
            "ENTITY_ID": entity_id,
            "ENTITY_TYPE": entity_type,
            "OWNER_TYPE_ID": owner_type_id,
            "COMMENT": comment,
        }
    })
    if result:
        return int(result)
    return None


# ---------------------------------------------------------------------------
# File upload
# ---------------------------------------------------------------------------

def upload_file_to_lead(lead_id: int, filename: str, file_data: bytes) -> bool:
    """Upload a file and attach it to a lead."""
    import base64
    encoded = base64.b64encode(file_data).decode("utf-8")

    try:
        _call("crm.lead.update", {
            "id": lead_id,
            "fields": {
                "UF_CRM_LEAD_FILE": {
                    "fileData": [filename, encoded],
                }
            }
        })
        return True
    except Exception:
        logger.exception("Failed to upload file '%s' to lead #%d", filename, lead_id)
        return False
