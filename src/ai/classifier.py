"""LLM-based email classifier and escalation engine.

Selects the appropriate response template and escalation level,
then applies hard-coded override rules for safety-critical cases.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import openai
import yaml

from config.settings import settings
from src.ai.prompts import CLASSIFICATION_SYSTEM_PROMPT
from src.models.schemas import (
    ClassificationResult,
    EscalationLevel,
    ExtractedData,
    IncomingEmail,
)

logger = logging.getLogger(__name__)

ESCALATION_RULES_PATH = Path(__file__).resolve().parent.parent.parent / "config" / "escalation_rules.yml"


def _load_escalation_rules() -> dict[str, Any]:
    """Load escalation override rules from YAML config."""
    if ESCALATION_RULES_PATH.exists():
        with open(ESCALATION_RULES_PATH) as f:
            return yaml.safe_load(f) or {}
    return {}


def _build_template_list(templates: list[dict]) -> str:
    """Format the template list for the classification prompt."""
    lines = []
    for t in templates:
        line = f"- {t['code']} | {t['name']} | default level: {t.get('escalation_level', 1)}"
        if t.get("description"):
            line += f" | {t['description']}"
        lines.append(line)
    return "\n".join(lines)


def _parse_json_response(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    return json.loads(text)


def classify_email(
    email_obj: IncomingEmail,
    extracted: ExtractedData,
    templates: list[dict],
) -> ClassificationResult:
    """Call GPT-4o to classify the email into a template + escalation level.

    Args:
        email_obj: The original email.
        extracted: Structured data extracted from the email.
        templates: List of template dicts with 'code', 'name', 'description', 'escalation_level'.
    """
    template_list_str = _build_template_list(templates)
    system_prompt = CLASSIFICATION_SYSTEM_PROMPT.format(template_list=template_list_str)

    user_content = json.dumps(
        {
            "from": f"{extracted.sender_name} <{email_obj.from_email}>",
            "company": extracted.company_name,
            "subject": email_obj.subject,
            "request_type": extracted.request_type,
            "language": extracted.language,
            "urgency": extracted.urgency,
            "summary": extracted.summary,
            "items_count": len(extracted.items),
            "items_preview": [
                {"part_number": it.part_number, "name": it.name, "manufacturer": it.manufacturer}
                for it in extracted.items[:10]
            ],
        },
        ensure_ascii=False,
        indent=2,
    )

    client = openai.OpenAI(api_key=settings.openai_api_key)

    logger.info("Calling LLM for classification (email from %s)", email_obj.from_email)

    response = client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
        temperature=0.1,
        max_tokens=512,
        response_format={"type": "json_object"},
    )

    raw = response.choices[0].message.content or "{}"
    parsed = _parse_json_response(raw)

    # Extract template_variables (AI-provided values for dynamic placeholders)
    raw_vars = parsed.get("template_variables", {})
    tmpl_vars = {str(k): str(v) for k, v in raw_vars.items()} if isinstance(raw_vars, dict) else {}

    result = ClassificationResult(
        template_code=parsed.get("template_code", ""),
        template_name=parsed.get("template_name", ""),
        escalation_level=EscalationLevel(parsed.get("escalation_level", 3)),
        confidence=float(parsed.get("confidence", 0.0)),
        reasoning=parsed.get("reasoning", ""),
        template_variables=tmpl_vars,
    )

    logger.info(
        "LLM classification: template=%s, level=%d, confidence=%.2f",
        result.template_code, result.escalation_level, result.confidence,
    )

    result = apply_escalation_overrides(result, extracted, email_obj)
    return result


def apply_escalation_overrides(
    result: ClassificationResult,
    extracted: ExtractedData,
    email_obj: IncomingEmail,
) -> ClassificationResult:
    """Apply hard-coded escalation override rules.

    These rules can only escalate UP (never reduce the level).
    """
    original_level = result.escalation_level
    rules = _load_escalation_rules()

    # --- Rule: Chinese language ---
    if extracted.language == "zh":
        if result.escalation_level < EscalationLevel.FORWARD_ONLY:
            result.escalation_level = EscalationLevel.FORWARD_ONLY
            result.reasoning += " | Override: Chinese language → Level 3"
            logger.info("Escalation override: Chinese language → Level 3")

    # --- Rule: Complaint / claim types ---
    critical_types = {"complaint", "claim", "return_request"}
    if extracted.request_type in critical_types:
        if result.escalation_level < EscalationLevel.FORWARD_ONLY:
            result.escalation_level = EscalationLevel.FORWARD_ONLY
            result.reasoning += f" | Override: {extracted.request_type} → Level 3"
            logger.info("Escalation override: %s → Level 3", extracted.request_type)

    # --- Rule: Commercial decisions → at least Level 2 (manager notification) ---
    commercial_types = {"price_negotiation", "discount_request", "payment_terms"}
    if extracted.request_type in commercial_types:
        if result.escalation_level < EscalationLevel.REPLY_AND_NOTIFY:
            result.escalation_level = EscalationLevel.REPLY_AND_NOTIFY
            result.reasoning += f" | Override: {extracted.request_type} → Level 2"
            logger.info("Escalation override: commercial type %s → Level 2", extracted.request_type)

    # --- Rule: Force Level 3 keywords in body ---
    force_keywords = rules.get("force_level3_keywords", [])
    body_lower = (email_obj.body_text + " " + email_obj.subject).lower()
    for kw in force_keywords:
        if kw.lower() in body_lower:
            if result.escalation_level < EscalationLevel.FORWARD_ONLY:
                result.escalation_level = EscalationLevel.FORWARD_ONLY
                result.reasoning += f" | Override: keyword '{kw}' → Level 3"
                logger.info("Escalation override: keyword '%s' → Level 3", kw)
            break

    # --- Rule: Low confidence ---
    if result.confidence < settings.confidence_threshold:
        if result.escalation_level < EscalationLevel.FORWARD_ONLY:
            new_level = min(result.escalation_level + 1, EscalationLevel.FORWARD_ONLY)
            result.escalation_level = EscalationLevel(new_level)
            result.reasoning += f" | Override: low confidence ({result.confidence:.2f}) → Level {new_level}"
            logger.info("Escalation override: low confidence → Level %d", new_level)

    if result.escalation_level != original_level:
        logger.info(
            "Escalation changed from %d to %d for email from %s",
            original_level, result.escalation_level, email_obj.from_email,
        )

    return result
