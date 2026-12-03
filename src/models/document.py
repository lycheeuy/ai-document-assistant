"""Pydantic schemas for validated documents, extracted pages, and ingestion status."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


class IngestionStatus(str, Enum):
    """Per-document ingestion outcome."""

    PROCESSED = "processed"
    FAILED = "failed"


class ExtractionMethod(str, Enum):
    """How text was obtained for a page."""

    PYMUPDF = "pymupdf"
    OCR = "ocr"
    PYMUPDF_AND_OCR = "pymupdf+ocr"
    EMPTY = "empty"


class ValidatedDocument(BaseModel):
    """Metadata produced after PDF upload validation and security checks."""

    document_id: str
    filename: str
    content_hash: str
    size_bytes: int = Field(ge=1)
    page_count: int = Field(ge=1)


class PageRecord(BaseModel):
    """Page-level extracted text and provenance metadata."""

    document_id: str
    filename: str
    page_number: int = Field(ge=1)
    text: str
    raw_char_count: int = Field(ge=0)
    cleaned_char_count: int = Field(ge=0)
    extraction_method: ExtractionMethod
    ocr_applied: bool = False
    ocr_language_used: Optional[str] = None
    warnings: list[str] = Field(default_factory=list)


class DocumentRecord(BaseModel):
    """Complete ingested document record with page-level provenance."""

    document_id: str
    filename: str
    content_hash: str
    size_bytes: int = Field(ge=1)
    page_count: int = Field(ge=1)
    pages: list[PageRecord] = Field(default_factory=list)
    ocr_pages_count: int = Field(default=0, ge=0)
    warnings: list[str] = Field(default_factory=list)
    ingested_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def _validate_document_integrity(self) -> "DocumentRecord":
        if self.page_count != len(self.pages):
            raise ValueError(
                f"page_count ({self.page_count}) must match len(pages) ({len(self.pages)})."
            )

        for page in self.pages:
            if page.document_id != self.document_id:
                raise ValueError(
                    f"Page {page.page_number} document_id '{page.document_id}' "
                    f"does not match parent document_id '{self.document_id}'."
                )

        expected_pages = list(range(1, len(self.pages) + 1))
        actual_pages = [page.page_number for page in self.pages]
        if actual_pages != expected_pages:
            raise ValueError(
                f"Page numbers must be unique and sequential {expected_pages}, got {actual_pages}."
            )

        actual_ocr_pages = sum(1 for page in self.pages if page.ocr_applied)
        if self.ocr_pages_count != actual_ocr_pages:
            raise ValueError(
                f"ocr_pages_count ({self.ocr_pages_count}) must match "
                f"number of pages with ocr_applied=True ({actual_ocr_pages})."
            )

        return self


class DocumentIngestionResult(BaseModel):
    """Outcome for a single file in an ingestion run."""

    filename: str
    status: IngestionStatus
    document: Optional[DocumentRecord] = None
    error_type: Optional[str] = None
    error_message: Optional[str] = None


class BatchIngestionResult(BaseModel):
    """Aggregated outcome for a multi-file ingestion run."""

    total_files: int = Field(ge=0)
    processed_count: int = Field(ge=0)
    failed_count: int = Field(ge=0)
    results: list[DocumentIngestionResult] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_batch_counts(self) -> "BatchIngestionResult":
        if self.processed_count + self.failed_count != self.total_files:
            raise ValueError(
                f"processed_count ({self.processed_count}) + failed_count ({self.failed_count}) "
                f"must equal total_files ({self.total_files})."
            )
        if len(self.results) != self.total_files:
            raise ValueError(
                f"len(results) ({len(self.results)}) must equal total_files ({self.total_files})."
            )
        actual_processed = sum(
            1 for result in self.results if result.status == IngestionStatus.PROCESSED
        )
        if actual_processed != self.processed_count:
            raise ValueError(
                f"processed_count ({self.processed_count}) must match "
                f"processed results count ({actual_processed})."
            )
        return self


def build_chunk_id(document_id: str, page_number: int, chunk_index: int) -> str:
    """Build a deterministic chunk identifier from document, page, and chunk position."""
    return f"{document_id}_p{page_number}_c{chunk_index}"


class DocumentChunk(BaseModel):
    """A text chunk derived from a single PDF page with traceable provenance."""

    chunk_id: str
    document_id: str
    filename: str
    page_number: int = Field(ge=1)
    chunk_index: int = Field(ge=0)
    text: str
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("chunk_id", "document_id", "filename")
    @classmethod
    def _validate_non_empty_identifier(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("Identifier fields must not be empty or whitespace-only.")
        return value.strip()

    @field_validator("text")
    @classmethod
    def _validate_non_empty_text(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("Chunk text must not be empty or whitespace-only.")
        return value
