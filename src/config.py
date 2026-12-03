"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
_VALID_LOG_LEVELS = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG", "NOTSET"}


class Settings(BaseSettings):
    """Centralized application settings for Phase 1 ingestion."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_name: str = Field(default="AI Document Assistant")
    log_level: str = Field(default="INFO")

    # Upload & validation limits (supports both new and legacy env var names)
    max_upload_size_mb: int = Field(
        default=25,
        ge=1,
        validation_alias=AliasChoices(
            "MAX_UPLOAD_SIZE_MB",
            "MAX_FILE_SIZE_MB",
            "max_upload_size_mb",
            "max_file_size_mb",
        ),
    )
    max_pdf_pages: int = Field(
        default=200,
        ge=1,
        validation_alias=AliasChoices(
            "MAX_PDF_PAGES",
            "MAX_PAGE_COUNT",
            "max_pdf_pages",
            "max_page_count",
        ),
    )

    # Storage directories
    data_dir: Path = Field(default=Path("data"))
    upload_dir: Path = Field(default=Path("data/uploads"))
    processed_dir: Path = Field(default=Path("data/processed"))

    # Extraction & OCR settings
    ocr_enabled: bool = Field(default=True)
    ocr_min_text_chars: int = Field(default=50, ge=0)
    ocr_dpi: int = Field(default=200, ge=72, le=600)
    ocr_language: str = Field(default="eng")
    tesseract_cmd: Optional[str] = Field(default=DEFAULT_TESSERACT_CMD)

    # Chunking settings
    chunk_size: int = Field(default=1000, ge=1)
    chunk_overlap: int = Field(default=150, ge=0)

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized not in _VALID_LOG_LEVELS:
            raise ValueError(
                f"Invalid LOG_LEVEL '{value}'. Must be one of: {', '.join(sorted(_VALID_LOG_LEVELS))}."
            )
        return normalized

    @field_validator("ocr_language")
    @classmethod
    def _normalize_ocr_language(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def _derive_subdirectories(self) -> "Settings":
        if "upload_dir" not in self.model_fields_set:
            self.upload_dir = self.data_dir / "uploads"
        if "processed_dir" not in self.model_fields_set:
            self.processed_dir = self.data_dir / "processed"
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError(
                f"chunk_overlap ({self.chunk_overlap}) must be smaller than "
                f"chunk_size ({self.chunk_size})."
            )
        return self

    @property
    def max_file_size_mb(self) -> int:
        """Backward-compatible alias for max_upload_size_mb."""
        return self.max_upload_size_mb

    @property
    def max_page_count(self) -> int:
        """Backward-compatible alias for max_pdf_pages."""
        return self.max_pdf_pages

    @property
    def max_file_size_bytes(self) -> int:
        """Maximum allowed upload size in bytes."""
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def tesseract_path(self) -> Optional[Path]:
        """Return configured Tesseract executable path if set."""
        if not self.tesseract_cmd:
            return None
        return Path(self.tesseract_cmd)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
