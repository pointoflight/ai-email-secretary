"""Tests for the responder / template filling logic."""

import pytest
from src.models.schemas import (
    ClassificationResult,
    EscalationLevel,
    ExtractedData,
    ExtractedItem,
    IncomingEmail,
)
from src.actions.responder import fill_template, _format_items_list, _build_items_description


class TestItemsListFormatting:
    def test_empty_items(self):
        result = _format_items_list([])
        assert "не указаны" in result

    def test_single_item(self):
        items = [
            ExtractedItem(part_number="SKF 6205", name="Подшипник", manufacturer="SKF", quantity=100)
        ]
        result = _format_items_list(items)
        assert "SKF 6205" in result
        assert "Подшипник" in result
        assert "(SKF)" in result
        assert "100" in result

    def test_multiple_items(self):
        items = [
            ExtractedItem(part_number="A-001", name="Деталь 1", quantity=10),
            ExtractedItem(part_number="B-002", name="Деталь 2", quantity=20),
        ]
        result = _format_items_list(items)
        assert "1." in result
        assert "2." in result
        assert "A-001" in result
        assert "B-002" in result


class TestItemsDescription:
    def test_empty(self):
        assert _build_items_description([]) == ""

    def test_single_item_with_name_and_part(self):
        items = [ExtractedItem(part_number="SKF 6205", name="Подшипник", manufacturer="SKF")]
        result = _build_items_description(items)
        assert "Подшипник" in result
        assert "SKF 6205" in result
        assert "SKF" in result

    def test_many_items_truncated(self):
        items = [ExtractedItem(name=f"Деталь {i}") for i in range(5)]
        result = _build_items_description(items)
        assert "ещё 2 поз." in result


class TestFillTemplate:
    def test_basic_fill(self):
        template = {
            "subject_template": "Re: {original_subject}",
            "body_template": "Добрый день, {sender_name}.\n\nЗапрос получен и отправлен в работу.",
        }
        email = IncomingEmail(
            uid=1,
            message_id="<test@test.com>",
            from_email="client@test.com",
            from_name="Иван Петров",
            subject="Запрос цен",
            body_text="Тест",
        )
        extracted = ExtractedData(
            sender_name="Иван Петров",
            company_name="ТестКомпания",
            request_type="price_inquiry",
        )

        subject, body = fill_template(template, email, extracted)

        assert subject == "Re: Запрос цен"
        assert "Иван Петров" in body
        assert "Запрос получен" in body

    def test_fill_with_items(self):
        template = {
            "subject_template": "Re: {original_subject}",
            "body_template": "Добрый день, {sender_name}.\n\nВысылаю коммерческое предложение на {items_description}.",
        }
        email = IncomingEmail(
            uid=1,
            message_id="<test@test.com>",
            from_email="client@test.com",
            subject="Order",
            body_text="Test",
        )
        extracted = ExtractedData(
            sender_name="Test",
            items=[
                ExtractedItem(part_number="X-1", name="Widget", quantity=5),
            ],
        )

        subject, body = fill_template(template, email, extracted)
        assert "Widget (X-1)" in body

    def test_fill_with_template_variables(self):
        template = {
            "subject_template": "Re: {original_subject}",
            "body_template": "Добрый день, {sender_name}.\n\n{declined_service} не входит в наш профиль услуг.",
        }
        email = IncomingEmail(
            uid=1,
            message_id="<test@test.com>",
            from_email="client@test.com",
            subject="Ремонт",
            body_text="Test",
        )
        extracted = ExtractedData(sender_name="Клиент")

        subject, body = fill_template(
            template, email, extracted,
            template_variables={"declined_service": "Выездной ремонт"},
        )
        assert "Выездной ремонт" in body

    def test_missing_variable_safe(self):
        template = {
            "subject_template": "Re: {original_subject}",
            "body_template": "Добрый день, {sender_name}.\n\nОтправка к {estimated_date}.",
        }
        email = IncomingEmail(
            uid=1,
            message_id="<test@test.com>",
            from_email="client@test.com",
            subject="Test",
            body_text="Test",
        )
        extracted = ExtractedData(sender_name="Test")

        # If the AI didn't provide estimated_date, template should not crash
        subject, body = fill_template(template, email, extracted)
        assert "{estimated_date}" in body  # placeholder preserved, not a crash
