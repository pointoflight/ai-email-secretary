"""OCR processor using GPT-4o Vision (primary) and Tesseract (fallback).

Extracts text from equipment nameplate photos.
"""

from __future__ import annotations

import base64
import io
import json
import logging
from typing import Any

from PIL import Image

from config.settings import settings
from src.models.schemas import Attachment, OcrResult

logger = logging.getLogger(__name__)

MAX_IMAGE_DIMENSION = 2048

VISION_PROMPT = """You are analyzing a photo that may contain an industrial equipment nameplate, label, or specification plate.

Extract ALL visible text from the image. Focus especially on:
- Manufacturer name
- Model / type designation
- Serial number
- Any part numbers or codes

Return ONLY valid JSON with this structure:
{
  "manufacturer": "...",
  "model": "...",
  "serial_number": "...",
  "other_text": "any other readable text",
  "confidence": 0.0 to 1.0
}

If no nameplate or text is visible, return:
{
  "manufacturer": "",
  "model": "",
  "serial_number": "",
  "other_text": "description of what is visible in the image",
  "confidence": 0.0
}"""


def _resize_image(data: bytes) -> bytes:
    """Resize image so the longest side is at most MAX_IMAGE_DIMENSION."""
    img = Image.open(io.BytesIO(data))
    w, h = img.size
    if max(w, h) <= MAX_IMAGE_DIMENSION:
        return data

    ratio = MAX_IMAGE_DIMENSION / max(w, h)
    new_size = (int(w * ratio), int(h * ratio))
    img = img.resize(new_size, Image.LANCZOS)

    buf = io.BytesIO()
    fmt = img.format or "JPEG"
    if fmt.upper() not in ("JPEG", "PNG", "WEBP"):
        fmt = "JPEG"
    img.save(buf, format=fmt)
    return buf.getvalue()


def _call_gpt4o_vision(image_data: bytes, content_type: str) -> dict[str, Any]:
    """Send image to GPT-4o Vision and parse the JSON response."""
    import openai

    client = openai.OpenAI(api_key=settings.openai_api_key)

    b64 = base64.b64encode(image_data).decode("utf-8")
    media_type = content_type.split(";")[0].strip()
    if media_type not in ("image/jpeg", "image/png", "image/gif", "image/webp"):
        media_type = "image/jpeg"

    response = client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": VISION_PROMPT},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{media_type};base64,{b64}",
                            "detail": "high",
                        },
                    },
                ],
            }
        ],
        max_tokens=1024,
        temperature=0.1,
    )

    raw_text = response.choices[0].message.content or ""
    raw_text = raw_text.strip()
    if raw_text.startswith("```"):
        raw_text = raw_text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

    return json.loads(raw_text)


def _tesseract_fallback(image_data: bytes) -> str:
    """Run Tesseract OCR as a fallback."""
    try:
        import pytesseract
        img = Image.open(io.BytesIO(image_data))
        return pytesseract.image_to_string(img, lang="rus+eng+chi_sim")
    except Exception:
        logger.exception("Tesseract OCR failed")
        return ""


def process_image(attachment: Attachment) -> OcrResult:
    """Process an image attachment and extract text via OCR."""
    resized = _resize_image(attachment.data)

    try:
        parsed = _call_gpt4o_vision(resized, attachment.content_type)
        result = OcrResult(
            filename=attachment.filename,
            manufacturer=parsed.get("manufacturer", ""),
            model=parsed.get("model", ""),
            serial_number=parsed.get("serial_number", ""),
            other_text=parsed.get("other_text", ""),
            raw_text=json.dumps(parsed, ensure_ascii=False),
            confidence=float(parsed.get("confidence", 0.0)),
        )
        logger.info(
            "GPT-4o Vision result for %s: manufacturer=%s, model=%s, confidence=%.2f",
            attachment.filename, result.manufacturer, result.model, result.confidence,
        )
        return result

    except Exception:
        logger.exception("GPT-4o Vision failed for %s, trying Tesseract", attachment.filename)

        fallback_text = _tesseract_fallback(resized)
        return OcrResult(
            filename=attachment.filename,
            raw_text=fallback_text,
            other_text=fallback_text[:500],
            confidence=0.3,
        )
