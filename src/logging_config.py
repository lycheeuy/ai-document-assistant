"""Structured logging configuration."""

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any

_HANDLER_NAME = "ai_document_assistant_json"


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON for observability."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra_fields = getattr(record, "extra_fields", None)
        if isinstance(extra_fields, dict):
            for key, value in extra_fields.items():
                if key not in payload:
                    payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def _resolve_log_level(level: str) -> int:
    """Resolve a log level name to its numeric logging constant, defaulting to INFO."""
    candidate = getattr(logging, str(level).strip().upper(), None)
    return candidate if isinstance(candidate, int) else logging.INFO


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger with structured JSON output idempotently.

    Preserves unrelated framework handlers (e.g., Streamlit or pytest) while ensuring
    a single JSON stream handler managed by this application.
    """
    numeric_level = _resolve_log_level(level)
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    for existing in root_logger.handlers:
        if getattr(existing, "name", None) == _HANDLER_NAME:
            existing.setLevel(numeric_level)
            if not isinstance(existing.formatter, JsonFormatter):
                existing.setFormatter(JsonFormatter())
            return

    handler = logging.StreamHandler(sys.stdout)
    handler.set_name(_HANDLER_NAME)
    handler.setLevel(numeric_level)
    handler.setFormatter(JsonFormatter())
    root_logger.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    """Return a module logger."""
    return logging.getLogger(name)
