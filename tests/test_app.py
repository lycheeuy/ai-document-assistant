"""Streamlit AppTest suite for the Phase 1 document ingestion UI."""

from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from tests.conftest import make_text_pdf

APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


class _FakeUploadedFile:
    """Minimal UploadedFile-compatible object for AppTest."""

    def __init__(self, name: str, data: bytes) -> None:
        self.name = name
        self._data = data

    def getvalue(self) -> bytes:
        return self._data


def test_app_starts_and_displays_empty_upload_state() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=15).run()

    assert not at.exception
    assert at.title[0].value == "AI Document Assistant"
    assert len(at.info) == 1
    assert "Upload PDF files" in at.info[0].value
    assert len(at.get("file_uploader")) == 1


def test_app_displays_valid_and_failed_document_results() -> None:
    valid_pdf = make_text_pdf(["Quarterly Revenue: $1,234.56"])
    uploaded = [
        _FakeUploadedFile("valid.pdf", valid_pdf),
        _FakeUploadedFile("bad.pdf", b"not a pdf"),
    ]

    with patch("streamlit.file_uploader", return_value=uploaded):
        at = AppTest.from_file(APP_PATH, default_timeout=15).run()
        assert not at.exception
        assert len(at.button) == 1

        at.button[0].click().run()

    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Total Files"] == "2"
    assert metrics["Processed"] == "1"
    assert metrics["Failed"] == "1"

    assert len(at.error) == 1
    assert "bad.pdf" in at.error[0].value

    assert len(at.text_area) == 1
    assert "$1,234.56" in at.text_area[0].value
