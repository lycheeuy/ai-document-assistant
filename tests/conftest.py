"""Shared pytest fixtures for generating in-memory PDFs with PyMuPDF and PIL."""

import io

import pymupdf
import pytest
from PIL import Image, ImageDraw, ImageFont


def _load_readable_font(size: int = 36) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    """Load a crisp TrueType font when available, falling back to Pillow's default."""
    for font_name in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(font_name, size=size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def make_text_pdf(pages_text: list[str]) -> bytes:
    """Create an in-memory PDF with one page per string in pages_text."""
    doc = pymupdf.open()
    try:
        for content in pages_text:
            page = doc.new_page()
            if content:
                page.insert_text((72, 72), content)
        return doc.tobytes()
    finally:
        doc.close()


def make_image_pdf(lines: list[str], width: int = 1200, height: int = 800) -> bytes:
    """Render text lines onto a white image and embed it into a PDF with no text layer."""
    image = Image.new("RGB", (width, height), color="white")
    draw = ImageDraw.Draw(image)
    font = _load_readable_font(size=36)

    y = 80
    for line in lines:
        draw.text((80, y), line, fill="black", font=font)
        y += 70

    img_buffer = io.BytesIO()
    image.save(img_buffer, format="PNG")

    doc = pymupdf.open()
    try:
        page = doc.new_page(width=595, height=842)
        page.insert_image(page.rect, stream=img_buffer.getvalue())
        return doc.tobytes()
    finally:
        doc.close()


@pytest.fixture
def sample_text_pdf() -> bytes:
    """Two-page text-based PDF with numbers, currency, and dates."""
    return make_text_pdf(
        [
            "Page 1: Quarterly Financial Report 2026-12-03. Revenue was $1,234.56 (up 12.5%).",
            "Page 2: Operating expenses totaled Rp 50,000,000 across 3 departments.",
        ]
    )


@pytest.fixture
def sample_scanned_pdf() -> bytes:
    """Single-page image-based PDF with no digitally extractable text."""
    return make_image_pdf(
        [
            "ACME CORPORATION",
            "Invoice Number: INV-2026-0042",
            "Date: 2026-12-03",
            "Total Amount: $1,250.00",
        ]
    )
