"""Tests for environment-variable configuration."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from src.config import DEFAULT_TESSERACT_CMD, Settings, get_settings


def test_default_settings(monkeypatch) -> None:
    for var in (
        "OCR_LANGUAGE",
        "TESSERACT_CMD",
        "MAX_UPLOAD_SIZE_MB",
        "MAX_FILE_SIZE_MB",
        "MAX_PDF_PAGES",
        "MAX_PAGE_COUNT",
        "DATA_DIR",
        "UPLOAD_DIR",
        "PROCESSED_DIR",
    ):
        monkeypatch.delenv(var, raising=False)

    settings = Settings(_env_file=None)

    assert settings.ocr_language == "eng"
    assert settings.tesseract_cmd == DEFAULT_TESSERACT_CMD
    assert settings.ocr_enabled is True
    assert settings.max_upload_size_mb == 25
    assert settings.max_file_size_mb == 25
    assert settings.max_file_size_bytes == 25 * 1024 * 1024
    assert settings.max_pdf_pages == 200
    assert settings.max_page_count == 200
    assert isinstance(settings.data_dir, Path)
    assert isinstance(settings.upload_dir, Path)
    assert isinstance(settings.processed_dir, Path)
    assert settings.data_dir == Path("data")
    assert settings.upload_dir == Path("data/uploads")
    assert settings.processed_dir == Path("data/processed")


def test_env_overrides_new_and_directory_settings(monkeypatch) -> None:
    monkeypatch.setenv("OCR_LANGUAGE", "eng+ind")
    monkeypatch.setenv("OCR_ENABLED", "false")
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "10")
    monkeypatch.setenv("MAX_PDF_PAGES", "75")
    monkeypatch.setenv("OCR_MIN_TEXT_CHARS", "80")
    monkeypatch.setenv("OCR_DPI", "300")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("DATA_DIR", "custom_data")

    get_settings.cache_clear()
    try:
        settings = Settings(_env_file=None)
        assert settings.ocr_language == "eng+ind"
        assert settings.ocr_enabled is False
        assert settings.max_upload_size_mb == 10
        assert settings.max_file_size_bytes == 10 * 1024 * 1024
        assert settings.max_pdf_pages == 75
        assert settings.ocr_min_text_chars == 80
        assert settings.ocr_dpi == 300
        assert settings.log_level == "DEBUG"
        assert settings.data_dir == Path("custom_data")
        assert settings.upload_dir == Path("custom_data/uploads")
        assert settings.processed_dir == Path("custom_data/processed")
    finally:
        get_settings.cache_clear()


def test_env_explicit_upload_and_processed_dirs(monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", "custom_data")
    monkeypatch.setenv("UPLOAD_DIR", "custom_uploads")
    monkeypatch.setenv("PROCESSED_DIR", "custom_processed")

    settings = Settings(_env_file=None)
    assert settings.data_dir == Path("custom_data")
    assert settings.upload_dir == Path("custom_uploads")
    assert settings.processed_dir == Path("custom_processed")


def test_backward_compatible_legacy_env_vars(monkeypatch) -> None:
    monkeypatch.delenv("MAX_UPLOAD_SIZE_MB", raising=False)
    monkeypatch.delenv("MAX_PDF_PAGES", raising=False)
    monkeypatch.setenv("MAX_FILE_SIZE_MB", "15")
    monkeypatch.setenv("MAX_PAGE_COUNT", "120")

    settings = Settings(_env_file=None)
    assert settings.max_upload_size_mb == 15
    assert settings.max_file_size_mb == 15
    assert settings.max_pdf_pages == 120
    assert settings.max_page_count == 120


def test_invalid_log_level_rejected(monkeypatch) -> None:
    monkeypatch.setenv("LOG_LEVEL", "VERBOSE")
    with pytest.raises(ValidationError, match="LOG_LEVEL"):
        Settings(_env_file=None)
