"""LLM-based structured data extraction from email text and attachment context."""

from __future__ import annotations

import json
import logging

import openai

from config.settings import settings
from src.ai.prompts import EXTRACTION_SYSTEM_PROMPT, RELEVANCE_CHECK_PROMPT
from src.models.schemas import (
    AttachmentResults,
    ExtractedData,
    ExtractedItem,
    IncomingEmail,
)

logger = logging.getLogger(__name__)


def _build_context(email_obj: IncomingEmail, att_results: AttachmentResults) -> str:
    """Build a text context from email body and attachment results."""
    parts: list[str] = []

    parts.append(f"FROM: {email_obj.from_name} <{email_obj.from_email}>")
    parts.append(f"SUBJECT: {email_obj.subject}")
    parts.append(f"DATE: {email_obj.date}")
    parts.append("")
    parts.append("EMAIL BODY:")
    body = email_obj.body_text or ""
    if not body.strip() and email_obj.body_html:
        body = email_obj.body_html[:5000]
    parts.append(body[:8000])

    if att_results.ocr_results:
        parts.append("\n--- OCR RESULTS FROM IMAGES ---")
        for ocr in att_results.ocr_results:
            parts.append(f"File: {ocr.filename}")
            if ocr.manufacturer:
                parts.append(f"  Manufacturer: {ocr.manufacturer}")
            if ocr.model:
                parts.append(f"  Model: {ocr.model}")
            if ocr.serial_number:
                parts.append(f"  Serial: {ocr.serial_number}")
            if ocr.other_text:
                parts.append(f"  Other text: {ocr.other_text}")

    if att_results.excel_results:
        parts.append("\n--- DATA FROM EXCEL FILES ---")
        for excel in att_results.excel_results:
            parts.append(f"File: {excel.filename} (sheets: {', '.join(excel.sheet_names)})")
            for i, item in enumerate(excel.items[:50], 1):
                line = f"  {i}. {item.part_number or '-'} | {item.name or '-'} | qty: {item.quantity or '-'} | {item.manufacturer or '-'}"
                parts.append(line)
            if len(excel.items) > 50:
                parts.append(f"  ... and {len(excel.items) - 50} more items")

    if att_results.pdf_results:
        parts.append("\n--- DATA FROM PDF FILES ---")
        for pdf in att_results.pdf_results:
            parts.append(f"File: {pdf.filename} ({pdf.page_count} pages)")
            if pdf.items:
                for i, item in enumerate(pdf.items[:50], 1):
                    line = f"  {i}. {item.part_number or '-'} | {item.name or '-'} | qty: {item.quantity or '-'} | {item.manufacturer or '-'}"
                    parts.append(line)
            elif pdf.raw_text:
                parts.append(f"  Text: {pdf.raw_text[:2000]}")

    if att_results.other_filenames:
        parts.append(f"\n--- OTHER ATTACHMENTS: {', '.join(att_results.other_filenames)} ---")

    return "\n".join(parts)


def _parse_json_response(text: str) -> dict:
    """Extract JSON from LLM response, handling markdown code blocks."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    return json.loads(text)


def extract_data(email_obj: IncomingEmail, att_results: AttachmentResults) -> ExtractedData:
    """Call GPT-4o to extract structured data from the email and attachments."""
    context = _build_context(email_obj, att_results)

    client = openai.OpenAI(api_key=settings.openai_api_key)

    logger.info("Calling LLM for data extraction (email from %s)", email_obj.from_email)

    response = client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
            {"role": "user", "content": context},
        ],
        temperature=0.1,
        max_tokens=2048,
        response_format={"type": "json_object"},
    )

    raw = response.choices[0].message.content or "{}"
    parsed = _parse_json_response(raw)

    items = []
    for item_data in parsed.get("items", []):
        items.append(
            ExtractedItem(
                part_number=item_data.get("part_number", ""),
                name=item_data.get("name", ""),
                manufacturer=item_data.get("manufacturer", ""),
                quantity=item_data.get("quantity"),
                description=item_data.get("description", ""),
            )
        )

    # Merge items from attachment processors that the LLM may have missed
    _merge_attachment_items(items, att_results)

    result = ExtractedData(
        sender_name=parsed.get("sender_name", email_obj.from_name),
        sender_first_name=parsed.get("sender_first_name", ""),
        company_name=parsed.get("company_name", ""),
        items=items,
        request_type=parsed.get("request_type", "other"),
        language=parsed.get("language", "ru"),
        urgency=parsed.get("urgency", "normal"),
        summary=parsed.get("summary", ""),
    )

    logger.info(
        "Extraction complete: %d items, type=%s, lang=%s",
        len(result.items), result.request_type, result.language,
    )
    return result


def _merge_attachment_items(
    items: list[ExtractedItem], att_results: AttachmentResults
) -> None:
    """Add any attachment-extracted items that the LLM missed."""
    existing_parts = {
        item.part_number.lower()
        for item in items
        if item.part_number
    }

    for source in [att_results.excel_results, att_results.pdf_results]:
        for result in source:
            for att_item in result.items:
                if att_item.part_number and att_item.part_number.lower() not in existing_parts:
                    items.append(att_item)
                    existing_parts.add(att_item.part_number.lower())


def check_relevance_llm(email_obj: IncomingEmail) -> tuple[bool, str]:
    """Use a cheap LLM call to check if an email is relevant.

    Returns (is_relevant, reason).
    """
    context = f"FROM: {email_obj.from_email}\nSUBJECT: {email_obj.subject}\nBODY:\n{email_obj.body_text[:2000]}"

    client = openai.OpenAI(api_key=settings.openai_api_key)

    response = client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {"role": "system", "content": RELEVANCE_CHECK_PROMPT},
            {"role": "user", "content": context},
        ],
        temperature=0.0,
        max_tokens=256,
        response_format={"type": "json_object"},
    )

    raw = response.choices[0].message.content or '{"is_relevant": true}'
    parsed = _parse_json_response(raw)

    is_relevant = parsed.get("is_relevant", True)
    reason = parsed.get("reason", "")
    return is_relevant, reason
