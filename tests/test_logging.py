"""Tests for JsonFormatter and idempotent configure_logging."""

import json
import logging
from io import StringIO

from src.logging_config import JsonFormatter, configure_logging, get_logger


def _cleanup_our_handlers() -> None:
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, "name", None) == "ai_document_assistant_json":
            root.removeHandler(handler)
            handler.close()


def test_json_formatter_outputs_predictable_single_line_json() -> None:
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="src.test",
        level=logging.WARNING,
        pathname=__file__,
        lineno=10,
        msg="Processed %s",
        args=("doc.pdf",),
        exc_info=None,
    )
    record.extra_fields = {"document_id": "doc_123", "message": "should_not_override"}

    formatted = formatter.format(record)
    assert "\n" not in formatted

    parsed = json.loads(formatted)
    assert parsed["level"] == "WARNING"
    assert parsed["logger"] == "src.test"
    assert parsed["message"] == "Processed doc.pdf"
    assert parsed["document_id"] == "doc_123"
    assert "timestamp" in parsed


def test_json_formatter_includes_exception_traceback() -> None:
    formatter = JsonFormatter()
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        exc_info = sys.exc_info()

    record = logging.LogRecord(
        name="src.test",
        level=logging.ERROR,
        pathname=__file__,
        lineno=20,
        msg="Failed",
        args=(),
        exc_info=exc_info,
    )
    parsed = json.loads(formatter.format(record))
    assert "exception" in parsed
    assert "ValueError: boom" in parsed["exception"]


def test_configure_logging_is_idempotent_and_preserves_framework_handlers() -> None:
    root = logging.getLogger()
    _cleanup_our_handlers()
    unrelated_handler = logging.StreamHandler(StringIO())
    unrelated_handler.set_name("framework_handler")
    root.addHandler(unrelated_handler)

    try:
        configure_logging("INFO")
        configure_logging("DEBUG")

        our_handlers = [
            h for h in root.handlers if getattr(h, "name", None) == "ai_document_assistant_json"
        ]
        framework_handlers = [
            h for h in root.handlers if getattr(h, "name", None) == "framework_handler"
        ]

        assert len(our_handlers) == 1
        assert our_handlers[0].level == logging.DEBUG
        assert isinstance(our_handlers[0].formatter, JsonFormatter)
        assert len(framework_handlers) == 1
        assert get_logger("src.test").name == "src.test"
    finally:
        root.removeHandler(unrelated_handler)
        unrelated_handler.close()
        _cleanup_our_handlers()
