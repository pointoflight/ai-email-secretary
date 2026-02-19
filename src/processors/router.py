"""Attachment router — dispatches attachments to the correct processor by MIME type."""

from __future__ import annotations

import logging

from src.models.schemas import Attachment, AttachmentResults
from src.processors.excel_parser import parse_excel
from src.processors.ocr import process_image
from src.processors.pdf_parser import parse_pdf

logger = logging.getLogger(__name__)

IMAGE_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp", "image/bmp", "image/tiff"}

EXCEL_TYPES = {
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-excel",
    "application/x-excel",
}

PDF_TYPES = {"application/pdf"}


def process_attachments(attachments: list[Attachment]) -> AttachmentResults:
    """Route each attachment to the appropriate processor and aggregate results."""
    results = AttachmentResults()

    for att in attachments:
        ct = att.content_type.lower().split(";")[0].strip()
        logger.info("Processing attachment: %s (%s, %d bytes)", att.filename, ct, att.size)

        try:
            if ct in IMAGE_TYPES:
                ocr_result = process_image(att)
                results.ocr_results.append(ocr_result)

            elif ct in EXCEL_TYPES or att.filename.lower().endswith((".xlsx", ".xls")):
                excel_result = parse_excel(att)
                results.excel_results.append(excel_result)

            elif ct in PDF_TYPES or att.filename.lower().endswith(".pdf"):
                pdf_result = parse_pdf(att)
                results.pdf_results.append(pdf_result)

            else:
                logger.info("Unhandled attachment type: %s (%s)", att.filename, ct)
                results.other_filenames.append(att.filename)

        except Exception:
            logger.exception("Failed to process attachment: %s", att.filename)
            results.other_filenames.append(f"{att.filename} (processing error)")

    return results
