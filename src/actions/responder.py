"""Template-based response engine.

Loads the selected template, fills variables, and sends the reply.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Optional

import yaml

from src.models.schemas import ClassificationResult, ExtractedData, IncomingEmail

logger = logging.getLogger(__name__)

TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "config" / "templates"


def load_template_from_yaml(template_code: str) -> Optional[dict]:
    """Load a template from the YAML config files."""
    for yaml_file in TEMPLATES_DIR.glob("*.yml"):
        with open(yaml_file) as f:
            tmpl = yaml.safe_load(f)
        if tmpl and tmpl.get("code") == template_code:
            return tmpl
    return None


def load_all_templates() -> list[dict]:
    """Load all templates from YAML for classification prompt building."""
    templates = []
    for yaml_file in sorted(TEMPLATES_DIR.glob("*.yml")):
        with open(yaml_file) as f:
            tmpl = yaml.safe_load(f)
        if tmpl:
            templates.append(tmpl)
    return templates


def _format_items_list(items: list) -> str:
    """Render extracted items as a numbered list for template insertion."""
    if not items:
        return "(позиции не указаны)"

    lines = []
    for i, item in enumerate(items, 1):
        parts = []
        if item.part_number:
            parts.append(item.part_number)
        if item.name:
            parts.append(item.name)
        if item.manufacturer:
            parts.append(f"({item.manufacturer})")
        if item.quantity is not None:
            parts.append(f"— {item.quantity} шт.")

        lines.append(f"  {i}. {' '.join(parts)}")

    return "\n".join(lines)


def _build_items_description(items: list) -> str:
    """Build a short one-line description of the requested items for template insertion."""
    if not items:
        return ""

    parts = []
    for item in items[:3]:
        desc = ""
        if item.part_number and item.name:
            desc = f"{item.name} ({item.part_number})"
        elif item.part_number:
            desc = item.part_number
        elif item.name:
            desc = item.name
        if item.manufacturer:
            desc += f" {item.manufacturer}"
        if desc:
            parts.append(desc.strip())

    result = ", ".join(parts)
    if len(items) > 3:
        result += f" и ещё {len(items) - 3} поз."
    return result


def fill_template(
    template: dict,
    email_obj: IncomingEmail,
    extracted: ExtractedData,
    template_variables: dict[str, str] | None = None,
) -> tuple[str, str]:
    """Fill a template with data and return (subject, body).

    Returns the rendered subject line and body text.
    No signature is appended — the mail server adds it automatically.
    """
    subject_tmpl = template.get("subject_template", "Re: {original_subject}")
    body_tmpl = template.get("body_template", "")

    # Use AI-extracted first name for greetings. Empty string if AI couldn't determine it
    # (e.g. only initials or last name available).
    sender_name = extracted.sender_first_name or ""
    items_description = _build_items_description(extracted.items)

    variables = {
        "sender_name": sender_name,
        "original_subject": email_obj.subject,
        "items_description": items_description or "(позиции не указаны)",
        "items_list": _format_items_list(extracted.items),
    }

    # Merge in AI-provided template variables (e.g. estimated_date, wrong_item_type, declined_service)
    if template_variables:
        variables.update(template_variables)

    # Safe format: ignore missing placeholders rather than crash
    try:
        subject = subject_tmpl.format(**variables)
    except KeyError:
        subject = subject_tmpl.format_map(SafeDict(variables))

    try:
        body = body_tmpl.format(**variables)
    except KeyError:
        body = body_tmpl.format_map(SafeDict(variables))

    # If sender_name was empty, templates produce "Добрый день, ." — clean that up.
    if not sender_name:
        body = re.sub(r"(Добрый день),\s*\.", r"\1!", body)

    return subject, body


class SafeDict(dict):
    """Dict subclass that returns the key placeholder for missing keys."""

    def __missing__(self, key: str) -> str:
        return f"{{{key}}}"


def prepare_response(
    classification: ClassificationResult,
    email_obj: IncomingEmail,
    extracted: ExtractedData,
    db_template: Optional[dict] = None,
) -> Optional[tuple[str, str]]:
    """Prepare a response email (subject, body) based on classification.

    If db_template is provided (from DB), use that; otherwise load from YAML.
    Returns None if no template found.
    """
    template = db_template
    if not template:
        template = load_template_from_yaml(classification.template_code)

    if not template:
        logger.warning("Template not found: %s", classification.template_code)
        return None

    subject, body = fill_template(
        template, email_obj, extracted,
        template_variables=classification.template_variables,
    )
    return subject, body
