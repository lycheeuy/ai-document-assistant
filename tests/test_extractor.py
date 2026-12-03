"""Tests for PyMuPDF page-by-page extraction and OCR fallback routing."""

import pymupdf
from PIL import Image

from src.ingestion.extractor import PDFExtractor, merge_digital_and_ocr_text
from src.ingestion.ocr import OCRResult
from src.ingestion.validator import PDFValidator
from src.models.document import ExtractionMethod
from tests.conftest import make_text_pdf


class StubOCRProvider:
    """Stub OCRProvider for testing extractor fallback without Tesseract."""

    def __init__(self, text: str = "Scanned page text", warnings: list[str] | None = None) -> None:
        self.text = text
        self.warnings = warnings or []
        self.called_count = 0

    def extract_text(self, image: Image.Image) -> OCRResult:
        self.called_count += 1
        return OCRResult(
            text=self.text,
            language_used="eng" if self.text else None,
            warnings=list(self.warnings),
        )


def test_text_pdf_extracts_all_pages_without_ocr(sample_text_pdf: bytes) -> None:
    validator = PDFValidator(max_file_size_bytes=5 * 1024 * 1024, max_page_count=50)
    validated = validator.validate("financial.pdf", sample_text_pdf)

    stub_ocr = StubOCRProvider()
    extractor = PDFExtractor(ocr_provider=stub_ocr, ocr_enabled=True, ocr_min_text_chars=20)
    record = extractor.extract(validated, sample_text_pdf)

    assert record.document_id == validated.document_id
    assert record.page_count == 2
    assert record.ocr_pages_count == 0
    assert stub_ocr.called_count == 0
    assert [p.page_number for p in record.pages] == [1, 2]
    assert all(p.extraction_method == ExtractionMethod.PYMUPDF for p in record.pages)
    assert "$1,234.56" in record.pages[0].text
    assert "Rp 50,000,000" in record.pages[1].text


def test_scanned_pdf_triggers_ocr_fallback(sample_scanned_pdf: bytes) -> None:
    validator = PDFValidator(max_file_size_bytes=5 * 1024 * 1024, max_page_count=50)
    validated = validator.validate("scan.pdf", sample_scanned_pdf)

    stub_ocr = StubOCRProvider(text="Invoice #9981 Total $42.00")
    extractor = PDFExtractor(ocr_provider=stub_ocr, ocr_enabled=True, ocr_min_text_chars=50)
    record = extractor.extract(validated, sample_scanned_pdf)

    assert stub_ocr.called_count == 1
    assert record.ocr_pages_count == 1
    assert record.pages[0].extraction_method == ExtractionMethod.OCR
    assert record.pages[0].ocr_applied is True
    assert record.pages[0].ocr_language_used == "eng"
    assert "Invoice #9981 Total $42.00" in record.pages[0].text


def test_scanned_pdf_with_ocr_disabled_skips_ocr(sample_scanned_pdf: bytes) -> None:
    validator = PDFValidator(max_file_size_bytes=5 * 1024 * 1024, max_page_count=50)
    validated = validator.validate("scan.pdf", sample_scanned_pdf)

    stub_ocr = StubOCRProvider()
    extractor = PDFExtractor(ocr_provider=stub_ocr, ocr_enabled=False)
    record = extractor.extract(validated, sample_scanned_pdf)

    assert stub_ocr.called_count == 0
    assert record.ocr_pages_count == 0
    assert record.pages[0].extraction_method == ExtractionMethod.EMPTY


def test_scanned_pdf_fixture_has_no_digital_text(sample_scanned_pdf: bytes) -> None:
    with pymupdf.open(stream=sample_scanned_pdf, filetype="pdf") as doc:
        assert doc.page_count == 1
        assert doc[0].get_text("text").strip() == ""


def test_partially_digital_page_deduplicates_overlapping_ocr_text() -> None:
    partial_pdf = make_text_pdf(["ACME CORPORATION\nInvoice #INV-42"])
    validator = PDFValidator(max_file_size_bytes=5 * 1024 * 1024, max_page_count=50)
    validated = validator.validate("partial.pdf", partial_pdf)

    stub_ocr = StubOCRProvider(
        text=(
            "ACME CORPORATION\n"
            "Invoice #INV-42.\n"
            "Date: 2026-12-03\n"
            "Total Due: $1,250.00"
        )
    )
    extractor = PDFExtractor(ocr_provider=stub_ocr, ocr_enabled=True, ocr_min_text_chars=100)
    record = extractor.extract(validated, partial_pdf)

    page = record.pages[0]
    assert page.extraction_method == ExtractionMethod.PYMUPDF_AND_OCR
    assert page.ocr_applied is True
    assert page.text.count("ACME CORPORATION") == 1
    assert page.text.count("INV-42") == 1
    assert "Date: 2026-12-03" in page.text
    assert "Total Due: $1,250.00" in page.text


def test_merge_digital_and_ocr_text_handles_mixed_sentence_line() -> None:
    digital = "Account Summary."
    ocr = "Account Summary. Balance Due: $500.00."
    merged = merge_digital_and_ocr_text(digital, ocr)

    assert merged.count("Account Summary.") == 1
    assert "Balance Due: $500.00." in merged
