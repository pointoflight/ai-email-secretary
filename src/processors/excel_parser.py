"""Excel attachment parser.

Reads .xlsx/.xls files using openpyxl, detects header rows with
heuristics, and extracts item rows (part numbers, quantities, etc.).
"""

from __future__ import annotations

import io
import logging
import re
from typing import Optional

from openpyxl import load_workbook

from src.models.schemas import Attachment, ExcelExtractionResult, ExtractedItem

logger = logging.getLogger(__name__)

HEADER_KEYWORDS = {
    "part_number": [
        "артикул", "article", "part number", "part no", "p/n",
        "код", "code", "каталожный", "номер", "sku",
        "型号", "零件号",
    ],
    "name": [
        "наименование", "название", "description", "name", "товар",
        "product", "item", "позиция", "描述", "品名",
    ],
    "quantity": [
        "количество", "кол-во", "кол.", "qty", "quantity", "шт",
        "pcs", "数量",
    ],
    "manufacturer": [
        "производитель", "бренд", "brand", "manufacturer", "марка",
        "maker", "изготовитель", "品牌", "制造商",
    ],
}


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).strip().lower())


def _detect_header_row(
    sheet, max_rows: int = 10
) -> tuple[Optional[int], dict[str, int]]:
    """Scan the first N rows to find a header row.

    Returns (row_number, column_mapping) where column_mapping maps
    our field names to 0-based column indices.
    """
    for row_idx in range(1, min(max_rows + 1, sheet.max_row + 1)):
        cells = [_normalize(cell.value) if cell.value else "" for cell in sheet[row_idx]]
        mapping: dict[str, int] = {}

        for col_idx, cell_text in enumerate(cells):
            if not cell_text:
                continue
            for field, keywords in HEADER_KEYWORDS.items():
                if field in mapping:
                    continue
                for kw in keywords:
                    if kw in cell_text:
                        mapping[field] = col_idx
                        break

        if len(mapping) >= 2:
            logger.info("Detected header at row %d with mapping: %s", row_idx, mapping)
            return row_idx, mapping

    return None, {}


def _extract_rows(sheet, header_row: int, mapping: dict[str, int]) -> list[ExtractedItem]:
    """Extract item rows starting after the header row."""
    items: list[ExtractedItem] = []

    for row_idx in range(header_row + 1, sheet.max_row + 1):
        cells = [cell.value for cell in sheet[row_idx]]

        if all(c is None or str(c).strip() == "" for c in cells):
            continue

        def get_val(field: str) -> str:
            idx = mapping.get(field)
            if idx is None or idx >= len(cells):
                return ""
            v = cells[idx]
            return str(v).strip() if v is not None else ""

        part_number = get_val("part_number")
        name = get_val("name")

        if not part_number and not name:
            continue

        qty_str = get_val("quantity")
        quantity = None
        if qty_str:
            try:
                quantity = float(re.sub(r"[^\d.,]", "", qty_str.replace(",", ".")))
            except (ValueError, TypeError):
                pass

        items.append(
            ExtractedItem(
                part_number=part_number,
                name=name,
                quantity=quantity,
                manufacturer=get_val("manufacturer"),
            )
        )

    return items


def parse_excel(attachment: Attachment) -> ExcelExtractionResult:
    """Parse an Excel attachment and extract structured item rows."""
    wb = load_workbook(filename=io.BytesIO(attachment.data), read_only=True, data_only=True)
    all_items: list[ExtractedItem] = []
    sheet_names = wb.sheetnames

    for sheet_name in sheet_names:
        sheet = wb[sheet_name]
        if sheet.max_row is None or sheet.max_row < 2:
            continue

        header_row, mapping = _detect_header_row(sheet)
        if header_row is None:
            logger.info("No header detected in sheet '%s'", sheet_name)
            continue

        items = _extract_rows(sheet, header_row, mapping)
        logger.info("Extracted %d items from sheet '%s'", len(items), sheet_name)
        all_items.extend(items)

    wb.close()

    return ExcelExtractionResult(
        filename=attachment.filename,
        items=all_items,
        sheet_names=sheet_names,
    )
