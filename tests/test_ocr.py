"""Tests for TesseractOCR using mocks (no real Tesseract binary required)."""

import logging
from types import SimpleNamespace

import pytest
from PIL import Image

from src.ingestion.ocr import TesseractOCR


class MockTesseractBackend:
    """Minimal mock of the pytesseract module interface."""

    def __init__(self, available_langs: list[str], output_text: str = "OCR text") -> None:
        self.pytesseract = SimpleNamespace(tesseract_cmd="")
        self._available_langs = available_langs
        self._output_text = output_text
        self.calls: list[str] = []
        self.get_languages_calls = 0

    def get_languages(self, config: str = "") -> list[str]:
        self.get_languages_calls += 1
        return self._available_langs

    def image_to_string(self, image: Image.Image, lang: str = "eng") -> str:
        self.calls.append(lang)
        return self._output_text


def _dummy_image() -> Image.Image:
    return Image.new("RGB", (50, 50), color="white")


def test_ocr_uses_configured_available_language() -> None:
    backend = MockTesseractBackend(available_langs=["eng", "osd"], output_text="Hello OCR")
    ocr = TesseractOCR(language="eng", backend=backend)

    result = ocr.extract_text(_dummy_image())

    assert result.text == "Hello OCR"
    assert result.language_used == "eng"
    assert result.warnings == []
    assert backend.calls == ["eng"]


def test_ocr_missing_language_warns_and_skips_gracefully() -> None:
    backend = MockTesseractBackend(available_langs=["eng", "osd"])
    ocr = TesseractOCR(language="ind", backend=backend)

    with pytest.warns(UserWarning, match="ind"):
        result = ocr.extract_text(_dummy_image())

    assert result.text == ""
    assert result.language_used is None
    assert len(result.warnings) == 1
    assert "ind" in result.warnings[0]
    assert backend.calls == []


def test_ocr_partial_missing_language_falls_back_to_available_subset() -> None:
    backend = MockTesseractBackend(available_langs=["eng", "osd"], output_text="Partial fallback")
    ocr = TesseractOCR(language="eng+ind", backend=backend)

    with pytest.warns(UserWarning, match="Falling back to 'eng'"):
        result = ocr.extract_text(_dummy_image())

    assert result.text == "Partial fallback"
    assert result.language_used == "eng"
    assert len(result.warnings) == 1
    assert backend.calls == ["eng"]


def test_ocr_runtime_failure_handled_gracefully(caplog) -> None:
    backend = MockTesseractBackend(available_langs=["eng", "osd"])
    sensitive_path = r"C:\Users\admin\.secrets\tesseract_token.key"

    def fail_ocr(image: Image.Image, lang: str = "eng") -> str:
        raise RuntimeError(f"tesseract crashed reading {sensitive_path}")

    backend.image_to_string = fail_ocr  # type: ignore[method-assign]
    ocr = TesseractOCR(language="eng", backend=backend)

    with caplog.at_level(logging.ERROR):
        with pytest.warns(UserWarning, match="Tesseract OCR failed for language 'eng'"):
            result = ocr.extract_text(_dummy_image())

    assert result.text == ""
    assert result.language_used == "eng"
    assert len(result.warnings) == 1
    assert sensitive_path not in result.warnings[0]
    assert "tesseract crashed" not in result.warnings[0]
    assert any(
        sensitive_path in str(rec.__dict__) or "Tesseract OCR execution failed" in rec.getMessage()
        for rec in caplog.records
    )


def test_ocr_get_languages_failure_sanitizes_warning_and_logs_detail(caplog) -> None:
    backend = MockTesseractBackend(available_langs=["eng", "osd"])
    sensitive_path = "/etc/internal/tessdata/secret.traineddata"

    def fail_get_languages(config: str = "") -> list[str]:
        raise OSError(f"Permission denied: {sensitive_path} --tessdata-dir /srv/private")

    backend.get_languages = fail_get_languages  # type: ignore[method-assign]
    ocr = TesseractOCR(language="eng", backend=backend)

    with caplog.at_level(logging.ERROR):
        with pytest.warns(UserWarning, match="Unable to query available Tesseract OCR languages"):
            result = ocr.extract_text(_dummy_image())

    assert result.text == ""
    assert result.language_used is None
    assert len(result.warnings) == 1
    assert sensitive_path not in result.warnings[0]
    assert "Permission denied" not in result.warnings[0]
    assert any(
        sensitive_path in str(rec.__dict__)
        or "Unable to query available Tesseract languages" in rec.getMessage()
        for rec in caplog.records
    )


def test_ocr_caches_language_resolution_across_pages() -> None:
    backend = MockTesseractBackend(available_langs=["eng", "osd"], output_text="Page text")
    ocr = TesseractOCR(language="eng", backend=backend)

    first = ocr.extract_text(_dummy_image())
    second = ocr.extract_text(_dummy_image())
    third = ocr.extract_text(_dummy_image())

    assert first.text == "Page text"
    assert second.text == "Page text"
    assert third.text == "Page text"
    assert backend.get_languages_calls == 1
    assert backend.calls == ["eng", "eng", "eng"]


def test_ocr_does_not_cache_transient_executable_failures() -> None:
    backend = MockTesseractBackend(available_langs=["eng", "osd"], output_text="Recovered")
    attempts = 0

    def flaky_get_languages(config: str = "") -> list[str]:
        nonlocal attempts
        attempts += 1
        backend.get_languages_calls += 1
        if attempts == 1:
            raise RuntimeError("transient tesseract startup failure")
        return ["eng", "osd"]

    backend.get_languages = flaky_get_languages  # type: ignore[method-assign]
    ocr = TesseractOCR(language="eng", backend=backend)

    with pytest.warns(UserWarning, match="Unable to query available Tesseract OCR languages"):
        failed_result = ocr.extract_text(_dummy_image())

    assert failed_result.text == ""
    assert failed_result.language_used is None

    recovered = ocr.extract_text(_dummy_image())
    cached = ocr.extract_text(_dummy_image())

    assert recovered.text == "Recovered"
    assert cached.text == "Recovered"
    assert backend.get_languages_calls == 2
