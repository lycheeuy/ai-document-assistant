"""Tests for PDF upload validation and security checks."""

import pytest

from src.exceptions import (
    CorruptPDFError,
    EmptyFileError,
    FileSizeLimitError,
    InvalidFileTypeError,
    PageCountLimitError,
)
from src.ingestion.validator import PDFValidator, sanitize_filename
from tests.conftest import make_text_pdf


def test_valid_pdf_returns_stable_metadata(sample_text_pdf: bytes) -> None:
    validator = PDFValidator(max_file_size_bytes=5 * 1024 * 1024, max_page_count=50)
    first = validator.validate("report.pdf", sample_text_pdf)
    second = validator.validate("report.pdf", sample_text_pdf)

    assert first.document_id == second.document_id
    assert first.content_hash == second.content_hash
    assert first.page_count == 2
    assert first.size_bytes == len(sample_text_pdf)
    assert first.filename == "report.pdf"


def test_sanitize_filename_strips_traversal() -> None:
    assert sanitize_filename("../../secrets/evil?.pdf") == "evil_.pdf"


def test_empty_file_rejected() -> None:
    validator = PDFValidator(max_file_size_bytes=1024, max_page_count=10)
    with pytest.raises(EmptyFileError):
        validator.validate("empty.pdf", b"")


def test_non_pdf_extension_rejected() -> None:
    validator = PDFValidator(max_file_size_bytes=1024, max_page_count=10)
    with pytest.raises(InvalidFileTypeError):
        validator.validate("notes.txt", b"%PDF-1.4 fake")


def test_fake_pdf_magic_bytes_rejected() -> None:
    validator = PDFValidator(max_file_size_bytes=1024, max_page_count=10)
    with pytest.raises(InvalidFileTypeError):
        validator.validate("fake.pdf", b"NOT A PDF AT ALL")


def test_corrupt_pdf_rejected() -> None:
    validator = PDFValidator(max_file_size_bytes=1024, max_page_count=10)
    with pytest.raises(CorruptPDFError):
        validator.validate("corrupt.pdf", b"%PDF-1.4\n%corrupted-stream-data")


def test_oversized_pdf_rejected(sample_text_pdf: bytes) -> None:
    validator = PDFValidator(max_file_size_bytes=100, max_page_count=10)
    with pytest.raises(FileSizeLimitError):
        validator.validate("big.pdf", sample_text_pdf)


def test_page_count_limit_enforced() -> None:
    three_page_pdf = make_text_pdf(["p1", "p2", "p3"])
    validator = PDFValidator(max_file_size_bytes=5 * 1024 * 1024, max_page_count=2)
    with pytest.raises(PageCountLimitError):
        validator.validate("many_pages.pdf", three_page_pdf)
