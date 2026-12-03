"""Ingestion service orchestrating PDF validation, extraction, and batch error isolation."""

from typing import Iterable, Optional

from src.config import Settings, get_settings
from src.exceptions import DocumentAssistantError
from src.ingestion.extractor import PDFExtractor
from src.ingestion.ocr import OCRProvider, TesseractOCR
from src.ingestion.validator import PDFValidator
from src.logging_config import get_logger
from src.models.document import (
    BatchIngestionResult,
    DocumentIngestionResult,
    IngestionStatus,
)

logger = get_logger(__name__)


class IngestionService:
    """Coordinates PDF validation and extraction with per-file failure isolation."""

    def __init__(
        self,
        validator: PDFValidator,
        extractor: PDFExtractor,
    ) -> None:
        self.validator = validator
        self.extractor = extractor

    @classmethod
    def from_settings(
        cls,
        settings: Optional[Settings] = None,
        ocr_provider: Optional[OCRProvider] = None,
    ) -> "IngestionService":
        """Build an IngestionService configured from application Settings."""
        cfg = settings or get_settings()
        validator = PDFValidator(
            max_file_size_bytes=cfg.max_file_size_bytes,
            max_page_count=cfg.max_page_count,
        )
        provider = ocr_provider
        if provider is None and cfg.ocr_enabled:
            provider = TesseractOCR(
                language=cfg.ocr_language,
                tesseract_cmd=cfg.tesseract_cmd,
            )
        extractor = PDFExtractor(
            ocr_provider=provider,
            ocr_enabled=cfg.ocr_enabled,
            ocr_min_text_chars=cfg.ocr_min_text_chars,
            ocr_dpi=cfg.ocr_dpi,
        )
        return cls(validator=validator, extractor=extractor)

    def ingest_file(self, filename: str, file_bytes: bytes) -> DocumentIngestionResult:
        """Validate and extract a single PDF without raising on expected document errors."""
        try:
            validated = self.validator.validate(filename=filename, file_bytes=file_bytes)
            document = self.extractor.extract(validated=validated, file_bytes=file_bytes)
            return DocumentIngestionResult(
                filename=validated.filename,
                status=IngestionStatus.PROCESSED,
                document=document,
            )
        except DocumentAssistantError as exc:
            logger.warning(
                "Document ingestion failed",
                extra={
                    "extra_fields": {
                        "filename": filename,
                        "error_type": type(exc).__name__,
                        "error_message": str(exc),
                    }
                },
            )
            return DocumentIngestionResult(
                filename=filename,
                status=IngestionStatus.FAILED,
                error_type=type(exc).__name__,
                error_message=str(exc),
            )
        except Exception as exc:
            logger.exception(
                "Unexpected error during document ingestion",
                extra={
                    "extra_fields": {
                        "filename": filename,
                        "error_type": type(exc).__name__,
                        "error_message": str(exc),
                    }
                },
            )
            return DocumentIngestionResult(
                filename=filename,
                status=IngestionStatus.FAILED,
                error_type="UnexpectedError",
                error_message=(
                    "An unexpected internal error occurred while processing this file. "
                    "Please check the application logs for details."
                ),
            )

    def ingest_batch(
        self,
        files: Iterable[tuple[str, bytes]],
    ) -> BatchIngestionResult:
        """Ingest multiple PDFs; individual failures do not abort remaining files."""
        results: list[DocumentIngestionResult] = []
        processed_count = 0
        failed_count = 0

        for filename, file_bytes in files:
            result = self.ingest_file(filename=filename, file_bytes=file_bytes)
            results.append(result)
            if result.status == IngestionStatus.PROCESSED:
                processed_count += 1
            else:
                failed_count += 1

        return BatchIngestionResult(
            total_files=len(results),
            processed_count=processed_count,
            failed_count=failed_count,
            results=results,
        )
