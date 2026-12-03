"""PDF upload validation and security checks."""

import hashlib
import re
from pathlib import PurePath

import pymupdf

from src.exceptions import (
    CorruptPDFError,
    EmptyFileError,
    FileSizeLimitError,
    InvalidFileTypeError,
    PageCountLimitError,
)
from src.logging_config import get_logger
from src.models.document import ValidatedDocument

logger = get_logger(__name__)

PDF_MAGIC_HEADER = b"%PDF-"
_UNSAFE_FILENAME_CHARS = re.compile(r"[^\w\-. ()]+")


def sanitize_filename(filename: str) -> str:
    """Strip directory paths and unsafe characters from an uploaded filename."""
    base = PurePath(filename).name.strip()
    cleaned = _UNSAFE_FILENAME_CHARS.sub("_", base).strip(" .")
    return cleaned or "unnamed.pdf"


def compute_sha256(data: bytes) -> str:
    """Compute SHA-256 hex digest for raw document bytes."""
    return hashlib.sha256(data).hexdigest()


def build_document_id(content_hash: str) -> str:
    """Derive a stable document ID from the content SHA-256 hash."""
    return f"doc_{content_hash[:16]}"


class PDFValidator:
    """Validates uploaded PDF bytes against type, size, page-count, and structural rules."""

    def __init__(self, max_file_size_bytes: int, max_page_count: int) -> None:
        self.max_file_size_bytes = max_file_size_bytes
        self.max_page_count = max_page_count

    def validate(self, filename: str, file_bytes: bytes) -> ValidatedDocument:
        """Validate filename and raw PDF bytes, returning a ValidatedDocument."""
        safe_name = sanitize_filename(filename)

        if not file_bytes:
            raise EmptyFileError(f"File '{safe_name}' is empty (0 bytes).")

        if PurePath(safe_name).suffix.lower() != ".pdf":
            raise InvalidFileTypeError(
                f"File '{safe_name}' is not a PDF. Only '.pdf' files are supported."
            )

        size_bytes = len(file_bytes)
        if size_bytes > self.max_file_size_bytes:
            max_mb = self.max_file_size_bytes / (1024 * 1024)
            raise FileSizeLimitError(
                f"File '{safe_name}' ({size_bytes} bytes) exceeds the {max_mb:.1f} MB limit."
            )

        if PDF_MAGIC_HEADER not in file_bytes[:1024]:
            raise InvalidFileTypeError(
                f"File '{safe_name}' does not contain a valid PDF header."
            )

        try:
            with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
                if doc.needs_pass:
                    raise CorruptPDFError(
                        f"File '{safe_name}' is password-protected and cannot be read."
                    )
                page_count = doc.page_count
        except CorruptPDFError:
            raise
        except Exception as exc:
            logger.warning(
                "Failed to parse PDF with PyMuPDF",
                extra={
                    "extra_fields": {
                        "filename": safe_name,
                        "error_type": type(exc).__name__,
                        "error_message": str(exc),
                    }
                },
            )
            raise CorruptPDFError(
                f"File '{safe_name}' could not be parsed as a valid PDF."
            ) from exc

        if page_count < 1:
            raise CorruptPDFError(f"File '{safe_name}' contains no readable pages.")

        if page_count > self.max_page_count:
            raise PageCountLimitError(
                f"File '{safe_name}' has {page_count} pages, exceeding the limit of "
                f"{self.max_page_count} pages."
            )

        content_hash = compute_sha256(file_bytes)
        document_id = build_document_id(content_hash)

        logger.info(
            "Validated PDF upload",
            extra={
                "extra_fields": {
                    "document_id": document_id,
                    "filename": safe_name,
                    "size_bytes": size_bytes,
                    "page_count": page_count,
                }
            },
        )

        return ValidatedDocument(
            document_id=document_id,
            filename=safe_name,
            content_hash=content_hash,
            size_bytes=size_bytes,
            page_count=page_count,
        )
