"""Custom exception hierarchy for document ingestion."""


class DocumentAssistantError(Exception):
    """Base exception for AI Document Assistant."""


class ValidationError(DocumentAssistantError):
    """Raised when an uploaded file fails validation or security checks."""


class EmptyFileError(ValidationError):
    """Raised when an uploaded file is empty (0 bytes)."""


class InvalidFileTypeError(ValidationError):
    """Raised when a file does not have a valid PDF extension or header."""


class FileSizeLimitError(ValidationError):
    """Raised when a file exceeds the configured maximum size."""


class PageCountLimitError(ValidationError):
    """Raised when a PDF exceeds the configured maximum page count."""


class CorruptPDFError(ValidationError):
    """Raised when a PDF cannot be opened or parsed by PyMuPDF."""


class ExtractionError(DocumentAssistantError):
    """Raised when text extraction fails unexpectedly."""


class OCRError(DocumentAssistantError):
    """Raised when OCR execution fails."""


class ChunkingError(DocumentAssistantError):
    """Raised when document chunking configuration or processing fails."""
