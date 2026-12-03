"""Tests for Pydantic document and batch ingestion model validation."""

import pytest
from pydantic import ValidationError

from src.models.document import (
    BatchIngestionResult,
    DocumentIngestionResult,
    DocumentRecord,
    ExtractionMethod,
    IngestionStatus,
    PageRecord,
)


def _make_page(
    document_id: str = "doc_1234567890abcdef",
    page_number: int = 1,
    ocr_applied: bool = False,
) -> PageRecord:
    return PageRecord(
        document_id=document_id,
        filename="sample.pdf",
        page_number=page_number,
        text="Sample text",
        raw_char_count=11,
        cleaned_char_count=11,
        extraction_method=ExtractionMethod.OCR if ocr_applied else ExtractionMethod.PYMUPDF,
        ocr_applied=ocr_applied,
        ocr_language_used="eng" if ocr_applied else None,
    )


def test_valid_document_record_passes_validation() -> None:
    pages = [
        _make_page(page_number=1, ocr_applied=False),
        _make_page(page_number=2, ocr_applied=True),
    ]
    doc = DocumentRecord(
        document_id="doc_1234567890abcdef",
        filename="sample.pdf",
        content_hash="a" * 64,
        size_bytes=1024,
        page_count=2,
        pages=pages,
        ocr_pages_count=1,
    )
    assert doc.page_count == 2
    assert doc.ocr_pages_count == 1


def test_document_record_rejects_mismatched_page_count() -> None:
    with pytest.raises(ValidationError, match="page_count"):
        DocumentRecord(
            document_id="doc_1234567890abcdef",
            filename="sample.pdf",
            content_hash="a" * 64,
            size_bytes=1024,
            page_count=2,
            pages=[_make_page(page_number=1)],
            ocr_pages_count=0,
        )


def test_document_record_rejects_mismatched_page_document_id() -> None:
    with pytest.raises(ValidationError, match="document_id"):
        DocumentRecord(
            document_id="doc_1234567890abcdef",
            filename="sample.pdf",
            content_hash="a" * 64,
            size_bytes=1024,
            page_count=1,
            pages=[_make_page(document_id="doc_other", page_number=1)],
            ocr_pages_count=0,
        )


@pytest.mark.parametrize("page_numbers", [[2], [1, 1], [1, 3], [2, 1]])
def test_document_record_rejects_non_sequential_or_duplicate_page_numbers(
    page_numbers: list[int],
) -> None:
    pages = [_make_page(page_number=n) for n in page_numbers]
    with pytest.raises(ValidationError, match="unique and sequential"):
        DocumentRecord(
            document_id="doc_1234567890abcdef",
            filename="sample.pdf",
            content_hash="a" * 64,
            size_bytes=1024,
            page_count=len(pages),
            pages=pages,
            ocr_pages_count=0,
        )


def test_document_record_rejects_mismatched_ocr_pages_count() -> None:
    with pytest.raises(ValidationError, match="ocr_pages_count"):
        DocumentRecord(
            document_id="doc_1234567890abcdef",
            filename="sample.pdf",
            content_hash="a" * 64,
            size_bytes=1024,
            page_count=2,
            pages=[
                _make_page(page_number=1, ocr_applied=True),
                _make_page(page_number=2, ocr_applied=False),
            ],
            ocr_pages_count=0,
        )


def test_batch_result_rejects_count_mismatch() -> None:
    doc = DocumentRecord(
        document_id="doc_1234567890abcdef",
        filename="good.pdf",
        content_hash="a" * 64,
        size_bytes=1024,
        page_count=1,
        pages=[_make_page(page_number=1)],
        ocr_pages_count=0,
    )
    ok = DocumentIngestionResult(
        filename="good.pdf",
        status=IngestionStatus.PROCESSED,
        document=doc,
    )
    err = DocumentIngestionResult(
        filename="bad.pdf",
        status=IngestionStatus.FAILED,
        error_type="InvalidFileTypeError",
        error_message="Bad file",
    )

    with pytest.raises(ValidationError, match="total_files"):
        BatchIngestionResult(
            total_files=3,
            processed_count=1,
            failed_count=1,
            results=[ok, err],
        )

    with pytest.raises(ValidationError, match="len\\(results\\)"):
        BatchIngestionResult(
            total_files=2,
            processed_count=1,
            failed_count=1,
            results=[ok],
        )

    with pytest.raises(ValidationError, match="processed_count"):
        BatchIngestionResult(
            total_files=2,
            processed_count=2,
            failed_count=0,
            results=[ok, err],
        )
