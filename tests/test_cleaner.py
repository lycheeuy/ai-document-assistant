"""Tests for text cleaning and numeric/unit preservation."""

from src.ingestion.cleaner import clean_text


def test_clean_text_normalizes_whitespace_and_preserves_numbers() -> None:
    raw = (
        "Revenue:   $1,234.56\t\t(+12.5%)\r\n"
        "Date: 2026-12-03\r\n\r\n\r\n"
        "Weight: 150 kg   |   Code: INV-\n1234\x00\n"
        "Hyphenated: docu-\nment"
    )
    cleaned = clean_text(raw)

    assert "$1,234.56 (+12.5%)" in cleaned
    assert "Date: 2026-12-03" in cleaned
    assert "Weight: 150 kg | Code: INV-\n1234" in cleaned
    assert "Hyphenated: document" in cleaned
    assert "\x00" not in cleaned
    assert "\n\n\n" not in cleaned
