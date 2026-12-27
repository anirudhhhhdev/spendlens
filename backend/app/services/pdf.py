"""PDF bills (B3): Swiggy, Zomato, Amazon and most utility bills are text PDFs, so no OCR is needed.

The text goes through the same parser as a photo. If a PDF has no text (a scan), its first page is rendered to
an image and read with OCR. pdfium does both jobs in one small library; it is not thread-safe, hence the lock.
"""
from __future__ import annotations

import io
import threading

import pypdfium2 as pdfium

from ..pipeline.ocr import OcrLine

MAX_PAGES = 5
MIN_LETTERS = 40  # fewer than this on the first pages: it is a scan
_lock = threading.Lock()


def read_pdf(data: bytes) -> tuple[list[OcrLine] | None, bytes]:
    """(text lines or None for a scanned PDF, first page as JPEG). ValueError with a message for the user."""
    with _lock:
        try:
            doc = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as e:
            if "password" in str(e).lower():
                raise ValueError("This PDF is protected with a password. Save an unprotected copy and try again.") from e
            raise ValueError("Could not read this PDF. It may be damaged.") from e
        try:
            if len(doc) == 0:
                raise ValueError("This PDF has no pages")
            lines: list[OcrLine] = []
            for i in range(min(len(doc), MAX_PAGES)):
                text = doc[i].get_textpage().get_text_range()
                lines += [OcrLine(" ".join(t.split()), 100.0) for t in text.splitlines() if t.strip()]
            page = doc[0]
            # about 200 dpi for A4, and never more than 2400 px for an oversized page
            scale = min(200 / 72, 2400 / max(page.get_size()))
            buf = io.BytesIO()
            page.render(scale=scale).to_pil().convert("RGB").save(buf, "JPEG", quality=92)
        finally:
            doc.close()
    has_text = sum(c.isalpha() for ln in lines for c in ln.text) >= MIN_LETTERS
    return (lines if has_text else None), buf.getvalue()
