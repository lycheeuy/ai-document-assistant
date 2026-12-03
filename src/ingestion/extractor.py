"""Page-by-page PDF text extraction with PyMuPDF and optional OCR fallback."""

from difflib import SequenceMatcher
import re
from typing import Optional

import pymupdf
from PIL import Image

from src.exceptions import ExtractionError
from src.ingestion.cleaner import clean_text
from src.ingestion.ocr import OCRProvider
from src.logging_config import get_logger
from src.models.document import (
    DocumentRecord,
    ExtractionMethod,
    PageRecord,
    ValidatedDocument,
)

logger = get_logger(__name__)

_NON_WORD_SPACE = re.compile(r"[^\w\s]")
_MULTI_SPACE = re.compile(r"\s+")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
_SIMILARITY_THRESHOLD = 0.85


def _normalize_for_comparison(text: str) -> str:
    """Normalize text for fuzzy/exact duplicate detection."""
    stripped = _NON_WORD_SPACE.sub(" ", text.lower())
    return _MULTI_SPACE.sub(" ", stripped).strip()


def _is_covered_by_digital(
    candidate: str,
    norm_digital_full: str,
    norm_digital_lines: list[str],
) -> bool:
    """Return True if candidate is already present in digital text."""
    norm_cand = _normalize_for_comparison(candidate)
    if not norm_cand:
        return True
    if norm_cand in norm_digital_full:
        return True
    for dig_line in norm_digital_lines:
        if SequenceMatcher(None, norm_cand, dig_line).ratio() >= _SIMILARITY_THRESHOLD:
            return True
    return False


def merge_digital_and_ocr_text(digital_text: str, ocr_text: str) -> str:
    """Merge PyMuPDF digital text with OCR output while avoiding duplicated content.

    Strategy and trade-offs:
    - Digital text is treated as authoritative and preserved verbatim so OCR noise
      cannot corrupt clean digital text.
    - OCR output is compared line-by-line (and sentence-by-sentence when an OCR line
      combines digital and non-digital content) using normalized substring and
      SequenceMatcher (>= 0.85) checks to filter out duplicated content.
    - Trade-off: If OCR severely garbles a short digital line below the similarity
      threshold, it may still be appended; conversely, an identical boilerplate line
      appearing in both digital and scanned regions will be deduplicated.
    """
    if not digital_text:
        return ocr_text
    if not ocr_text:
        return digital_text

    norm_digital_full = _normalize_for_comparison(digital_text)
    norm_digital_lines = [
        _normalize_for_comparison(line)
        for line in digital_text.splitlines()
        if _normalize_for_comparison(line)
    ]

    additional_lines: list[str] = []
    for raw_line in ocr_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if _is_covered_by_digital(line, norm_digital_full, norm_digital_lines):
            continue

        # If a single OCR line merges digital and new sentences, filter at sentence level.
        norm_line = _normalize_for_comparison(line)
        contains_digital = any(
            dig_line in norm_line for dig_line in norm_digital_lines if len(dig_line) >= 8
        )
        if contains_digital:
            sentences = _SENTENCE_SPLIT.split(line)
            kept_sentences = [
                sent.strip()
                for sent in sentences
                if sent.strip()
                and not _is_covered_by_digital(sent, norm_digital_full, norm_digital_lines)
            ]
            if kept_sentences:
                additional_lines.append(" ".join(kept_sentences))
        else:
            additional_lines.append(line)

    if not additional_lines:
        return digital_text

    return f"{digital_text}\n\n" + "\n".join(additional_lines)


class PDFExtractor:
    """Extracts text page-by-page using PyMuPDF with configurable OCR fallback."""

    def __init__(
        self,
        ocr_provider: Optional[OCRProvider] = None,
        ocr_enabled: bool = True,
        ocr_min_text_chars: int = 50,
        ocr_dpi: int = 200,
    ) -> None:
        self.ocr_provider = ocr_provider
        self.ocr_enabled = ocr_enabled
        self.ocr_min_text_chars = ocr_min_text_chars
        self.ocr_dpi = ocr_dpi

    def extract(self, validated: ValidatedDocument, file_bytes: bytes) -> DocumentRecord:
        """Extract all pages from a validated PDF into a DocumentRecord."""
        pages: list[PageRecord] = []
        doc_warnings: list[str] = []
        ocr_pages_count = 0

        try:
            with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
                for page_number, page in enumerate(doc, start=1):
                    page_record = self._extract_page(
                        page=page,
                        page_number=page_number,
                        validated=validated,
                    )
                    pages.append(page_record)
                    if page_record.ocr_applied:
                        ocr_pages_count += 1
                    for warning in page_record.warnings:
                        if warning not in doc_warnings:
                            doc_warnings.append(warning)
        except ExtractionError:
            raise
        except Exception as exc:
            logger.exception(
                "Unexpected error during PDF text extraction",
                extra={
                    "extra_fields": {
                        "document_id": validated.document_id,
                        "filename": validated.filename,
                        "error_type": type(exc).__name__,
                        "error_message": str(exc),
                    }
                },
            )
            raise ExtractionError(
                f"Failed to extract text from '{validated.filename}'."
            ) from exc

        logger.info(
            "Completed PDF extraction",
            extra={
                "extra_fields": {
                    "document_id": validated.document_id,
                    "filename": validated.filename,
                    "page_count": len(pages),
                    "ocr_pages_count": ocr_pages_count,
                }
            },
        )

        return DocumentRecord(
            document_id=validated.document_id,
            filename=validated.filename,
            content_hash=validated.content_hash,
            size_bytes=validated.size_bytes,
            page_count=validated.page_count,
            pages=pages,
            ocr_pages_count=ocr_pages_count,
            warnings=doc_warnings,
        )

    def _extract_page(
        self,
        page: pymupdf.Page,
        page_number: int,
        validated: ValidatedDocument,
    ) -> PageRecord:
        raw_text = page.get_text("text") or ""
        cleaned_pymupdf = clean_text(raw_text)

        ocr_applied = False
        ocr_language_used: Optional[str] = None
        page_warnings: list[str] = []
        final_text = cleaned_pymupdf
        method = ExtractionMethod.PYMUPDF if cleaned_pymupdf else ExtractionMethod.EMPTY

        should_run_ocr = (
            self.ocr_enabled
            and self.ocr_provider is not None
            and len(cleaned_pymupdf) < self.ocr_min_text_chars
        )

        if should_run_ocr:
            pix = page.get_pixmap(dpi=self.ocr_dpi)
            image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            ocr_result = self.ocr_provider.extract_text(image)
            page_warnings.extend(ocr_result.warnings)
            cleaned_ocr = clean_text(ocr_result.text)

            if cleaned_ocr:
                ocr_applied = True
                ocr_language_used = ocr_result.language_used
                if cleaned_pymupdf:
                    final_text = merge_digital_and_ocr_text(cleaned_pymupdf, cleaned_ocr)
                    method = ExtractionMethod.PYMUPDF_AND_OCR
                else:
                    final_text = cleaned_ocr
                    method = ExtractionMethod.OCR

        return PageRecord(
            document_id=validated.document_id,
            filename=validated.filename,
            page_number=page_number,
            text=final_text,
            raw_char_count=len(raw_text),
            cleaned_char_count=len(final_text),
            extraction_method=method,
            ocr_applied=ocr_applied,
            ocr_language_used=ocr_language_used,
            warnings=page_warnings,
        )
