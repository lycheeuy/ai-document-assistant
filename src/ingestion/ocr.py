"""Configurable Tesseract OCR integration with graceful missing-language handling."""

import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Protocol

import pytesseract
from PIL import Image

from src.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class OCRResult:
    """Result of an OCR attempt on a single page image."""

    text: str
    language_used: Optional[str] = None
    warnings: list[str] = field(default_factory=list)


class OCRProvider(Protocol):
    """Interface for OCR providers so OCR can be mocked or swapped in tests."""

    def extract_text(self, image: Image.Image) -> OCRResult:
        """Extract text from a PIL image."""
        ...


class TesseractOCR:
    """Tesseract-backed OCR provider with environment-driven language configuration."""

    def __init__(
        self,
        language: str = "eng",
        tesseract_cmd: Optional[str] = None,
        backend: Any = None,
    ) -> None:
        self.configured_language = language
        self.tesseract_cmd = tesseract_cmd
        self._backend = backend if backend is not None else pytesseract
        self._cached_language_resolution: Optional[tuple[Optional[str], list[str]]] = None
        self._configure_command()

    def _configure_command(self) -> None:
        """Point pytesseract at the configured tesseract binary if provided."""
        if self.tesseract_cmd:
            self._backend.pytesseract.tesseract_cmd = self.tesseract_cmd

    def _check_executable_available(self) -> Optional[str]:
        """Return a user-safe warning message if a configured tesseract_cmd path does not exist."""
        if self.tesseract_cmd and self._backend is pytesseract:
            if not Path(self.tesseract_cmd).exists():
                logger.warning(
                    "Configured Tesseract executable not found",
                    extra={"extra_fields": {"tesseract_cmd": self.tesseract_cmd}},
                )
                return "Configured Tesseract executable was not found. Skipping OCR."
        return None

    def get_available_languages(self) -> set[str]:
        """Query installed Tesseract OCR languages."""
        langs = self._backend.get_languages(config="")
        return {lang.strip() for lang in langs if lang and lang.strip()}

    def resolve_languages(self) -> tuple[Optional[str], list[str]]:
        """Resolve configured OCR languages against installed languages.

        Results are cached per provider instance once language discovery succeeds.
        Transient executable or query failures are not cached permanently.

        Returns (effective_language_string_or_None, warnings_list).
        """
        if self._cached_language_resolution is not None:
            cached_lang, cached_warnings = self._cached_language_resolution
            return cached_lang, list(cached_warnings)

        resolved_warnings: list[str] = []

        exe_warning = self._check_executable_available()
        if exe_warning:
            warnings.warn(exe_warning, UserWarning, stacklevel=2)
            resolved_warnings.append(exe_warning)
            return None, resolved_warnings

        requested = [
            part.strip()
            for part in self.configured_language.split("+")
            if part.strip()
        ]
        if not requested:
            msg = "No OCR language configured (OCR_LANGUAGE is empty). Skipping OCR."
            self._emit_warning(msg)
            resolved_warnings.append(msg)
            self._cached_language_resolution = (None, resolved_warnings)
            return None, list(resolved_warnings)

        try:
            available = self.get_available_languages()
        except Exception as exc:
            logger.exception(
                "Unable to query available Tesseract languages",
                extra={
                    "extra_fields": {
                        "configured_language": self.configured_language,
                        "error_type": type(exc).__name__,
                        "error_message": str(exc),
                    }
                },
            )
            safe_msg = "Unable to query available Tesseract OCR languages. Skipping OCR."
            warnings.warn(safe_msg, UserWarning, stacklevel=2)
            resolved_warnings.append(safe_msg)
            return None, resolved_warnings

        missing = [lang for lang in requested if lang not in available]
        usable = [lang for lang in requested if lang in available]

        if missing:
            missing_str = ", ".join(missing)
            avail_str = ", ".join(sorted(available)) if available else "none"
            if usable:
                fallback_str = "+".join(usable)
                msg = (
                    f"Configured OCR language(s) [{missing_str}] not installed "
                    f"(available: {avail_str}). Falling back to '{fallback_str}'."
                )
                self._emit_warning(msg)
                resolved_warnings.append(msg)
                self._cached_language_resolution = (fallback_str, resolved_warnings)
                return fallback_str, list(resolved_warnings)

            msg = (
                f"Configured OCR language(s) [{missing_str}] not installed "
                f"(available: {avail_str}). Skipping OCR gracefully."
            )
            self._emit_warning(msg)
            resolved_warnings.append(msg)
            self._cached_language_resolution = (None, resolved_warnings)
            return None, list(resolved_warnings)

        effective = "+".join(usable)
        self._cached_language_resolution = (effective, resolved_warnings)
        return effective, list(resolved_warnings)

    def extract_text(self, image: Image.Image) -> OCRResult:
        """Run Tesseract OCR on a page image, handling missing languages gracefully."""
        effective_lang, lang_warnings = self.resolve_languages()
        if not effective_lang:
            return OCRResult(text="", language_used=None, warnings=lang_warnings)

        try:
            text = self._backend.image_to_string(image, lang=effective_lang)
        except Exception as exc:
            logger.exception(
                "Tesseract OCR execution failed",
                extra={
                    "extra_fields": {
                        "language": effective_lang,
                        "error_type": type(exc).__name__,
                        "error_message": str(exc),
                    }
                },
            )
            safe_msg = (
                f"Tesseract OCR failed for language '{effective_lang}'. "
                "Skipping OCR for this page."
            )
            warnings.warn(safe_msg, UserWarning, stacklevel=2)
            return OCRResult(
                text="",
                language_used=effective_lang,
                warnings=[*lang_warnings, safe_msg],
            )

        return OCRResult(
            text=text or "",
            language_used=effective_lang,
            warnings=lang_warnings,
        )

    @staticmethod
    def _emit_warning(message: str) -> None:
        logger.warning(message)
        warnings.warn(message, UserWarning, stacklevel=2)
