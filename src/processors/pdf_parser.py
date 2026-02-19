"""PDF attachment parser.

Extracts tables and text from PDF files using pdfplumber.
Falls back to OCR for scanned (image-based) PDFs.
"""

from __future__ import annotations

import io
import logging
import re
from typing import Optional

import pdfplumber

from src.models.schemas import Attachment, ExtractedItem, PdfExtractionResult

logger = logging.getLogger(__name__)

HEADER_KEYWORDS = {
    "part_number": [
        "артикул", "article", "part number", "part no", "p/n",
        "код", "code", "каталожный", "номер", "sku",
    ],
    "name": [
        "наименование", "название", "description", "name", "товар",
        "product", "item", "позиция",
    ],
    "quantity": [
        "количество", "кол-во", "кол.", "qty", "quantity", "шт", "pcs",
    ],
    "manufacturer": [
        "производитель", "бренд", "brand", "manufacturer", "марка",
    ],
}


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).strip().lower())


def _detect_columns(header_row: list[str | None]) -> dict[str, int]:
    """Map field names to column indices based on header keywords."""
    mapping: dict[str, int] = {}
    for col_idx, cell in enumerate(header_row):
        if not cell:
            continue
        normed = _normalize(cell)
        for field, keywords in HEADER_KEYWORDS.items():
            if field in mapping:
                continue
            for kw in keywords:
                if kw in normed:
                    mapping[field] = col_idx
                    break
    return mapping


def _extract_from_table(table: list[list[str | None]]) -> list[ExtractedItem]:
    """Try to extract items from a pdfplumber table."""
    if len(table) < 2:
        return []

    mapping = _detect_columns(table[0])
    if len(mapping) < 2:
        return []

    items: list[ExtractedItem] = []
    for row in table[1:]:
        def get_val(field: str) -> str:
            idx = mapping.get(field)
            if idx is None or idx >= len(row):
                return ""
            v = row[idx]
            return str(v).strip() if v else ""

        part_number = get_val("part_number")
        name = get_val("name")
        if not part_number and not name:
            continue

        qty_str = get_val("quantity")
        quantity: Optional[float] = None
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


def _is_scanned_pdf(pdf: pdfplumber.PDF) -> bool:
    """Heuristic: if pages have very little text, it's likely scanned."""
    total_text = ""
    for page in pdf.pages[:3]:
        text = page.extract_text() or ""
        total_text += text
    return len(total_text.strip()) < 50


def parse_pdf(attachment: Attachment) -> PdfExtractionResult:
    """Parse a PDF attachment and extract tables or text."""
    all_items: list[ExtractedItem] = []
    raw_text_parts: list[str] = []

    with pdfplumber.open(io.BytesIO(attachment.data)) as pdf:
        page_count = len(pdf.pages)

        if _is_scanned_pdf(pdf):
            logger.info("PDF '%s' appears to be scanned, extracting page images for OCR", attachment.filename)
            ocr_text = _ocr_pdf_pages(pdf)
            raw_text_parts.append(ocr_text)
        else:
            for page in pdf.pages:
                page_text = page.extract_text() or ""
                raw_text_parts.append(page_text)

                tables = page.extract_tables() or []
                for table in tables:
                    items = _extract_from_table(table)
                    all_items.extend(items)

    logger.info(
        "PDF '%s': %d pages, %d items extracted",
        attachment.filename, page_count, len(all_items),
    )

    return PdfExtractionResult(
        filename=attachment.filename,
        items=all_items,
        raw_text="\n".join(raw_text_parts),
        page_count=page_count,
    )


def _ocr_pdf_pages(pdf: pdfplumber.PDF) -> str:
    """Extract images from PDF pages and run OCR on them."""
    texts: list[str] = []
    try:
        import pytesseract
        from PIL import Image

        for page in pdf.pages:
            img = page.to_image(resolution=200)
            pil_image = img.original
            text = pytesseract.image_to_string(pil_image, lang="rus+eng+chi_sim")
            if text.strip():
                texts.append(text)
    except Exception:
        logger.exception("OCR fallback for scanned PDF failed")

    return "\n".join(texts)
