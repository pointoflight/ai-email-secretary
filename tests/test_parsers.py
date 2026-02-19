"""Tests for Excel and PDF parsers."""

import io
import pytest
from openpyxl import Workbook

from src.models.schemas import Attachment
from src.processors.excel_parser import parse_excel


class TestExcelParser:
    def _make_excel_attachment(self, rows: list[list]) -> Attachment:
        """Create a minimal .xlsx in-memory and wrap as an Attachment."""
        wb = Workbook()
        ws = wb.active
        for row in rows:
            ws.append(row)
        buf = io.BytesIO()
        wb.save(buf)
        data = buf.getvalue()
        return Attachment(
            filename="test.xlsx",
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            size=len(data),
            data=data,
        )

    def test_basic_extraction(self):
        rows = [
            ["Артикул", "Наименование", "Количество", "Производитель"],
            ["SKF 6205", "Подшипник", 100, "SKF"],
            ["FAG 32210", "Подшипник конический", 50, "FAG"],
            ["", "", None, ""],  # Empty row — should be skipped
        ]
        att = self._make_excel_attachment(rows)
        result = parse_excel(att)

        assert result.filename == "test.xlsx"
        assert len(result.items) == 2

        assert result.items[0].part_number == "SKF 6205"
        assert result.items[0].name == "Подшипник"
        assert result.items[0].quantity == 100
        assert result.items[0].manufacturer == "SKF"

        assert result.items[1].part_number == "FAG 32210"
        assert result.items[1].quantity == 50

    def test_header_in_second_row(self):
        rows = [
            ["Спецификация заказа", "", "", ""],
            ["Part No.", "Description", "Qty", "Brand"],
            ["ABC-123", "Pump seal", 10, "Grundfos"],
        ]
        att = self._make_excel_attachment(rows)
        result = parse_excel(att)

        assert len(result.items) == 1
        assert result.items[0].part_number == "ABC-123"

    def test_no_header_detected(self):
        rows = [
            ["random", "data", "here"],
            [1, 2, 3],
        ]
        att = self._make_excel_attachment(rows)
        result = parse_excel(att)
        assert len(result.items) == 0

    def test_chinese_headers(self):
        rows = [
            ["型号", "品名", "数量", "品牌"],
            ["ZYS-001", "轴承", 200, "ZWZ"],
        ]
        att = self._make_excel_attachment(rows)
        result = parse_excel(att)

        assert len(result.items) == 1
        assert result.items[0].part_number == "ZYS-001"
        assert result.items[0].quantity == 200

    def test_quantity_with_units(self):
        rows = [
            ["Артикул", "Наименование", "Кол-во"],
            ["X-100", "Деталь", "25 шт."],
        ]
        att = self._make_excel_attachment(rows)
        result = parse_excel(att)

        assert len(result.items) == 1
        assert result.items[0].quantity == 25
