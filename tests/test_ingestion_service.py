"""Tests for batch ingestion isolation and end-to-end Phase 1 service."""

import logging

from src.config import Settings
from src.ingestion.service import IngestionService
from src.models.document import IngestionStatus
from tests.test_extractor import StubOCRProvider


def test_batch_ingestion_isolates_individual_failures(sample_text_pdf: bytes) -> None:
    settings = Settings(_env_file=None, ocr_enabled=True)
    service = IngestionService.from_settings(
        settings=settings,
        ocr_provider=StubOCRProvider(),
    )

    batch = service.ingest_batch(
        [
            ("good1.pdf", sample_text_pdf),
            ("bad.pdf", b"not a valid pdf"),
            ("empty.pdf", b""),
            ("good2.pdf", sample_text_pdf),
        ]
    )

    assert batch.total_files == 4
    assert batch.processed_count == 2
    assert batch.failed_count == 2

    statuses = {r.filename: r.status for r in batch.results}
    assert statuses["good1.pdf"] == IngestionStatus.PROCESSED
    assert statuses["bad.pdf"] == IngestionStatus.FAILED
    assert statuses["empty.pdf"] == IngestionStatus.FAILED
    assert statuses["good2.pdf"] == IngestionStatus.PROCESSED

    failed_bad = next(r for r in batch.results if r.filename == "bad.pdf")
    assert failed_bad.error_type == "InvalidFileTypeError"
    assert failed_bad.error_message is not None


def test_unexpected_error_is_isolated_logged_and_sanitized(
    sample_text_pdf: bytes,
    caplog,
) -> None:
    settings = Settings(_env_file=None, ocr_enabled=False)
    service = IngestionService.from_settings(settings=settings)

    original_extract = service.extractor.extract

    def failing_extract(validated, file_bytes):
        if validated.filename == "boom.pdf":
            raise RuntimeError("internal secret path /var/secrets/key.pem")
        return original_extract(validated, file_bytes)

    service.extractor.extract = failing_extract  # type: ignore[method-assign]

    with caplog.at_level(logging.ERROR):
        batch = service.ingest_batch(
            [
                ("boom.pdf", sample_text_pdf),
                ("ok.pdf", sample_text_pdf),
            ]
        )

    assert batch.total_files == 2
    assert batch.processed_count == 1
    assert batch.failed_count == 1

    failed = next(r for r in batch.results if r.filename == "boom.pdf")
    assert failed.status == IngestionStatus.FAILED
    assert failed.error_type == "UnexpectedError"
    assert failed.error_message is not None
    assert "/var/secrets/key.pem" not in failed.error_message
    assert "RuntimeError" not in failed.error_message

    assert any("/var/secrets/key.pem" in rec.getMessage() or "internal secret path" in str(rec.__dict__) for rec in caplog.records)
