"""Optional integration tests exercising the real installed Tesseract executable."""

import shutil
from pathlib import Path
from typing import Optional

import pytest

from src.config import Settings
from src.ingestion.extractor import PDFExtractor
from src.ingestion.ocr import TesseractOCR
from src.ingestion.validator import PDFValidator
from src.models.document import ExtractionMethod
from tests.conftest import make_image_pdf


def _find_tesseract_cmd() -> Optional[str]:
    settings = Settings(_env_file=None)
    if settings.tesseract_cmd and Path(settings.tesseract_cmd).exists():
        return settings.tesseract_cmd
    return shutil.which("tesseract")


def _require_tesseract_and_lang(lang: str) -> TesseractOCR:
    cmd = _find_tesseract_cmd()
    if not cmd:
        pytest.skip("Tesseract executable is not installed.")

    ocr = TesseractOCR(language=lang, tesseract_cmd=cmd)
    try:
        available = ocr.get_available_languages()
    except Exception as exc:
        pytest.skip(f"Unable to query Tesseract languages: {exc}")

    if lang not in available:
        pytest.skip(f"Tesseract language '{lang}' is not installed (available: {sorted(available)}).")
    return ocr


@pytest.mark.integration
def test_real_tesseract_english_ocr_on_scanned_pdf(sample_scanned_pdf: bytes) -> None:
    ocr = _require_tesseract_and_lang("eng")
    validator = PDFValidator(max_file_size_bytes=5 * 1024 * 1024, max_page_count=10)
    validated = validator.validate("scanned_invoice.pdf", sample_scanned_pdf)

    extractor = PDFExtractor(
        ocr_provider=ocr,
        ocr_enabled=True,
        ocr_min_text_chars=50,
        ocr_dpi=200,
    )
    record = extractor.extract(validated, sample_scanned_pdf)

    assert record.ocr_pages_count == 1
    page = record.pages[0]
    assert page.extraction_method == ExtractionMethod.OCR
    assert page.ocr_applied is True
    assert page.ocr_language_used == "eng"
    assert "ACME" in page.text
    assert "INV-2026-0042" in page.text
    assert "2026-12-03" in page.text
    assert "1,250.00" in page.text


@pytest.mark.integration
def test_real_tesseract_indonesian_ocr() -> None:
    ocr = _require_tesseract_and_lang("ind")
    indonesian_pdf = make_image_pdf(
        [
            "PT NUSANTARA JAYA",
            "Faktur Penjualan: INV-2026-0088",
            "Tanggal: 03 Desember 2026",
            "Jumlah Total: Rp 5.500.000",
        ]
    )
    validator = PDFValidator(max_file_size_bytes=5 * 1024 * 1024, max_page_count=10)
    validated = validator.validate("faktur_id.pdf", indonesian_pdf)

    extractor = PDFExtractor(
        ocr_provider=ocr,
        ocr_enabled=True,
        ocr_min_text_chars=50,
        ocr_dpi=200,
    )
    record = extractor.extract(validated, indonesian_pdf)

    assert record.ocr_pages_count == 1
    page = record.pages[0]
    assert page.extraction_method == ExtractionMethod.OCR
    assert page.ocr_language_used == "ind"
    assert "NUSANTARA" in page.text
    assert "INV-2026-0088" in page.text
    assert "5.500.000" in page.text
