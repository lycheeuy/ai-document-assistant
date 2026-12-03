"""Text cleaning and normalization that preserves numbers, units, dates, and symbols."""

import re

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SOFT_HYPHEN_BREAK = re.compile(r"([A-Za-z])-\n([A-Za-z])")
_HORIZONTAL_SPACE = re.compile(r"[ \t]+")
_EXCESS_NEWLINES = re.compile(r"\n{3,}")


def clean_text(text: str) -> str:
    """Normalize whitespace and extraction artifacts without stripping meaningful content.

    Preserves numeric values, decimal separators, currency symbols, units, dates,
    and line structure.
    """
    if not text:
        return ""

    # Normalize line endings
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")

    # Remove control characters while preserving tabs and newlines
    normalized = _CONTROL_CHARS.sub("", normalized)

    # Rejoin alphabetic words split across line breaks by hyphenation
    normalized = _SOFT_HYPHEN_BREAK.sub(r"\1\2", normalized)

    # Collapse repeated spaces/tabs per line and trim line edges
    lines = [
        _HORIZONTAL_SPACE.sub(" ", line).strip()
        for line in normalized.split("\n")
    ]
    normalized = "\n".join(lines)

    # Collapse 3+ consecutive newlines to a single blank line
    normalized = _EXCESS_NEWLINES.sub("\n\n", normalized)

    return normalized.strip()
