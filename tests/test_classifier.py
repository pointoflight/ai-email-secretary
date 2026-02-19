"""Tests for the escalation override rules (no LLM calls needed)."""

import pytest
from src.models.schemas import (
    ClassificationResult,
    EscalationLevel,
    ExtractedData,
    IncomingEmail,
)
from src.ai.classifier import apply_escalation_overrides


def _make_email(**kwargs) -> IncomingEmail:
    defaults = {
        "uid": 1,
        "message_id": "<test@example.com>",
        "from_email": "client@example.com",
        "from_name": "Test",
        "subject": "Test subject",
        "body_text": "Test body",
    }
    defaults.update(kwargs)
    return IncomingEmail(**defaults)


def _make_extracted(**kwargs) -> ExtractedData:
    defaults = {
        "sender_name": "Test",
        "company_name": "TestCo",
        "request_type": "price_inquiry",
        "language": "ru",
        "urgency": "normal",
    }
    defaults.update(kwargs)
    return ExtractedData(**defaults)


def _make_classification(**kwargs) -> ClassificationResult:
    defaults = {
        "template_code": "price_inquiry",
        "template_name": "Запрос цен",
        "escalation_level": EscalationLevel.AUTO_REPLY,
        "confidence": 0.9,
        "reasoning": "Test",
    }
    defaults.update(kwargs)
    return ClassificationResult(**defaults)


class TestEscalationOverrides:
    def test_chinese_email_forces_level3(self):
        result = _make_classification(escalation_level=EscalationLevel.AUTO_REPLY)
        extracted = _make_extracted(language="zh")
        email = _make_email()

        result = apply_escalation_overrides(result, extracted, email)
        assert result.escalation_level == EscalationLevel.FORWARD_ONLY

    def test_complaint_forces_level3(self):
        result = _make_classification(escalation_level=EscalationLevel.AUTO_REPLY)
        extracted = _make_extracted(request_type="complaint")
        email = _make_email()

        result = apply_escalation_overrides(result, extracted, email)
        assert result.escalation_level == EscalationLevel.FORWARD_ONLY

    def test_claim_forces_level3(self):
        result = _make_classification(escalation_level=EscalationLevel.REPLY_AND_NOTIFY)
        extracted = _make_extracted(request_type="claim")
        email = _make_email()

        result = apply_escalation_overrides(result, extracted, email)
        assert result.escalation_level == EscalationLevel.FORWARD_ONLY

    def test_price_negotiation_forces_level3(self):
        result = _make_classification(escalation_level=EscalationLevel.AUTO_REPLY)
        extracted = _make_extracted(request_type="price_negotiation")
        email = _make_email()

        result = apply_escalation_overrides(result, extracted, email)
        assert result.escalation_level == EscalationLevel.FORWARD_ONLY

    def test_discount_request_forces_level3(self):
        result = _make_classification(escalation_level=EscalationLevel.REPLY_AND_NOTIFY)
        extracted = _make_extracted(request_type="discount_request")
        email = _make_email()

        result = apply_escalation_overrides(result, extracted, email)
        assert result.escalation_level == EscalationLevel.FORWARD_ONLY

    def test_keyword_pretenziya_forces_level3(self):
        result = _make_classification(escalation_level=EscalationLevel.AUTO_REPLY)
        extracted = _make_extracted(request_type="general_inquiry")
        email = _make_email(body_text="Мы направляем вам претензия по качеству поставки")

        result = apply_escalation_overrides(result, extracted, email)
        assert result.escalation_level == EscalationLevel.FORWARD_ONLY

    def test_keyword_brak_forces_level3(self):
        result = _make_classification(escalation_level=EscalationLevel.AUTO_REPLY)
        extracted = _make_extracted(request_type="general_inquiry")
        email = _make_email(body_text="Обнаружен брак в партии подшипников")

        result = apply_escalation_overrides(result, extracted, email)
        assert result.escalation_level == EscalationLevel.FORWARD_ONLY

    def test_low_confidence_escalates_one_level(self):
        result = _make_classification(
            escalation_level=EscalationLevel.AUTO_REPLY,
            confidence=0.4,
        )
        extracted = _make_extracted()
        email = _make_email()

        result = apply_escalation_overrides(result, extracted, email)
        assert result.escalation_level == EscalationLevel.REPLY_AND_NOTIFY

    def test_low_confidence_from_level2_goes_to_level3(self):
        result = _make_classification(
            escalation_level=EscalationLevel.REPLY_AND_NOTIFY,
            confidence=0.4,
        )
        extracted = _make_extracted()
        email = _make_email()

        result = apply_escalation_overrides(result, extracted, email)
        assert result.escalation_level == EscalationLevel.FORWARD_ONLY

    def test_high_confidence_no_change(self):
        result = _make_classification(
            escalation_level=EscalationLevel.AUTO_REPLY,
            confidence=0.95,
        )
        extracted = _make_extracted()
        email = _make_email()

        result = apply_escalation_overrides(result, extracted, email)
        assert result.escalation_level == EscalationLevel.AUTO_REPLY

    def test_level3_stays_level3_even_with_overrides(self):
        result = _make_classification(escalation_level=EscalationLevel.FORWARD_ONLY)
        extracted = _make_extracted(language="zh", request_type="complaint")
        email = _make_email(body_text="претензия")

        result = apply_escalation_overrides(result, extracted, email)
        assert result.escalation_level == EscalationLevel.FORWARD_ONLY

    def test_normal_email_no_override(self):
        result = _make_classification(
            escalation_level=EscalationLevel.AUTO_REPLY,
            confidence=0.9,
        )
        extracted = _make_extracted(
            request_type="availability_check",
            language="ru",
        )
        email = _make_email(body_text="Проверьте наличие подшипников SKF 6205")

        result = apply_escalation_overrides(result, extracted, email)
        assert result.escalation_level == EscalationLevel.AUTO_REPLY
