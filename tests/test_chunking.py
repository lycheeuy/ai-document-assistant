"""Comprehensive unit tests for Phase 2A document chunking."""

import pytest
from pydantic import ValidationError

from src.chunking import ChunkingService, RecursiveCharacterSplitter
from src.config import Settings
from src.exceptions import ChunkingError
from src.ingestion.service import IngestionService
from src.models.document import (
    DocumentChunk,
    DocumentRecord,
    ExtractionMethod,
    PageRecord,
    build_chunk_id,
)
from tests.conftest import make_text_pdf


def _make_document(pages_text: list[str], doc_id: str = "doc_abcdef1234567890") -> DocumentRecord:
    pages = [
        PageRecord(
            document_id=doc_id,
            filename="report.pdf",
            page_number=idx,
            text=text,
            raw_char_count=len(text),
            cleaned_char_count=len(text),
            extraction_method=ExtractionMethod.PYMUPDF if text.strip() else ExtractionMethod.EMPTY,
            ocr_applied=False,
        )
        for idx, text in enumerate(pages_text, start=1)
    ]
    return DocumentRecord(
        document_id=doc_id,
        filename="report.pdf",
        content_hash="f" * 64,
        size_bytes=2048,
        page_count=len(pages),
        pages=pages,
        ocr_pages_count=0,
    )


def test_short_text_returns_single_chunk() -> None:
    splitter = RecursiveCharacterSplitter(chunk_size=1000, chunk_overlap=150)
    chunks = splitter.split_text("Short financial summary: revenue $1,250.00.")

    assert chunks == ["Short financial summary: revenue $1,250.00."]


@pytest.mark.parametrize("text", ["", "   ", "\n\t\n  "])
def test_empty_and_whitespace_text_returns_no_chunks(text: str) -> None:
    splitter = RecursiveCharacterSplitter(chunk_size=100, chunk_overlap=20)
    assert splitter.split_text(text) == []


def test_long_paragraph_text_splits_into_multiple_chunks_without_text_loss() -> None:
    paragraphs = [
        f"Paragraph {i}: Revenue for region {i} reached ${1000 + i}.50 in Q4."
        for i in range(1, 16)
    ]
    full_text = "\n\n".join(paragraphs)

    splitter = RecursiveCharacterSplitter(chunk_size=220, chunk_overlap=40)
    chunks = splitter.split_text(full_text)

    assert len(chunks) > 2
    assert all(len(c) <= 220 for c in chunks)
    assert all(c.strip() for c in chunks)

    # Every original paragraph must appear intact in at least one chunk.
    for para in paragraphs:
        assert any(para in chunk for chunk in chunks)


def test_overlap_correctness_on_long_unbroken_text() -> None:
    # 250 chars with no spaces forces character-level splitting with exact overlap.
    text = "".join(chr(ord("A") + (i % 26)) for i in range(250))
    splitter = RecursiveCharacterSplitter(chunk_size=100, chunk_overlap=20)
    chunks = splitter.split_text(text)

    assert len(chunks) == 3
    assert len(chunks[0]) == 100
    assert chunks[0][-20:] == chunks[1][:20]
    assert chunks[1][-20:] == chunks[2][:20]

    # Reconstruct full text from chunks by removing the 20-char overlap.
    reconstructed = chunks[0] + chunks[1][20:] + chunks[2][20:]
    assert reconstructed == text


def test_sentence_and_word_overlap_preserved_across_chunks() -> None:
    sentences = [
        f"Sentence {i} confirms compliance with audit rule {i}."
        for i in range(1, 10)
    ]
    text = " ".join(sentences)
    splitter = RecursiveCharacterSplitter(chunk_size=150, chunk_overlap=45)
    chunks = splitter.split_text(text)

    assert len(chunks) >= 3
    assert all(len(c) <= 150 for c in chunks)
    # Consecutive chunks should share overlapping trailing/leading words.
    for prev_chunk, next_chunk in zip(chunks, chunks[1:]):
        prev_words = set(prev_chunk.split())
        next_words = set(next_chunk.split())
        assert prev_words & next_words


@pytest.mark.parametrize(
    ("chunk_size", "chunk_overlap"),
    [
        (0, 0),
        (-10, 0),
        (100, -1),
        (100, 100),
        (100, 150),
    ],
)
def test_invalid_splitter_configuration_raises_chunking_error(
    chunk_size: int,
    chunk_overlap: int,
) -> None:
    with pytest.raises(ChunkingError):
        RecursiveCharacterSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)


def test_settings_validates_chunk_configuration(monkeypatch) -> None:
    monkeypatch.setenv("CHUNK_SIZE", "800")
    monkeypatch.setenv("CHUNK_OVERLAP", "100")
    settings = Settings(_env_file=None)
    assert settings.chunk_size == 800
    assert settings.chunk_overlap == 100

    monkeypatch.setenv("CHUNK_SIZE", "100")
    monkeypatch.setenv("CHUNK_OVERLAP", "100")
    with pytest.raises(ValidationError, match="chunk_overlap"):
        Settings(_env_file=None)


def test_document_chunk_model_validation() -> None:
    chunk = DocumentChunk(
        chunk_id=build_chunk_id("doc_123", 1, 0),
        document_id="doc_123",
        filename="invoice.pdf",
        page_number=1,
        chunk_index=0,
        text="Valid chunk text",
    )
    assert chunk.chunk_id == "doc_123_p1_c0"

    with pytest.raises(ValidationError):
        DocumentChunk(
            chunk_id="doc_123_p0_c0",
            document_id="doc_123",
            filename="invoice.pdf",
            page_number=0,
            chunk_index=0,
            text="Valid text",
        )

    with pytest.raises(ValidationError, match="empty or whitespace-only"):
        DocumentChunk(
            chunk_id="doc_123_p1_c0",
            document_id="doc_123",
            filename="invoice.pdf",
            page_number=1,
            chunk_index=0,
            text="   \n\t ",
        )


def test_chunk_document_handles_empty_and_multiple_pages_without_mixing() -> None:
    doc = _make_document(
        [
            "Page one alpha content. " * 6,
            "   \n\t  ",
            "Page three omega content. " * 6,
        ]
    )
    service = ChunkingService(
        splitter=RecursiveCharacterSplitter(chunk_size=90, chunk_overlap=15)
    )

    chunks = service.chunk_document(doc)

    assert len(chunks) >= 4
    # Page 2 (whitespace-only) produces zero chunks.
    assert all(c.page_number != 2 for c in chunks)

    page1_chunks = [c for c in chunks if c.page_number == 1]
    page3_chunks = [c for c in chunks if c.page_number == 3]
    assert page1_chunks and page3_chunks

    # No cross-page mixing.
    assert all("omega" not in c.text for c in page1_chunks)
    assert all("alpha" not in c.text for c in page3_chunks)

    # Sequential document-wide chunk indexes and preserved metadata.
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    for chunk in chunks:
        assert chunk.document_id == doc.document_id
        assert chunk.filename == doc.filename
        assert chunk.metadata["extraction_method"] == ExtractionMethod.PYMUPDF.value
        assert chunk.metadata["content_hash"] == doc.content_hash
        assert chunk.metadata["char_count"] == len(chunk.text)


def test_chunk_ids_are_deterministic() -> None:
    doc = _make_document(["First page text.", "Second page text."])
    service = ChunkingService.from_settings(Settings(_env_file=None))

    first_run = service.chunk_document(doc)
    second_run = service.chunk_document(doc)

    assert [c.chunk_id for c in first_run] == [c.chunk_id for c in second_run]
    assert [c.text for c in first_run] == [c.text for c in second_run]


def test_end_to_end_ingestion_to_chunking_pipeline() -> None:
    pdf_bytes = make_text_pdf(
        [
            "Page 1 Invoice #1001 for Acme Corp. Total: $500.00.",
            "Page 2 Terms and Conditions apply to all deliveries.",
        ]
    )
    ingestion_service = IngestionService.from_settings(
        Settings(_env_file=None, ocr_enabled=False)
    )
    result = ingestion_service.ingest_file("invoice.pdf", pdf_bytes)
    assert result.document is not None

    chunking_service = ChunkingService.from_settings(Settings(_env_file=None))
    chunks = chunking_service.chunk_document(result.document)

    assert len(chunks) == 2
    assert chunks[0].page_number == 1
    assert "Invoice #1001" in chunks[0].text
    assert chunks[1].page_number == 2
    assert "Terms and Conditions" in chunks[1].text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "First sentence. Second sentence. Third sentence.",
            ["First sentence.", "Second sentence.", "Third sentence."],
        ),
        (
            "Is revenue up? Did costs drop? Are margins healthy?",
            ["Is revenue up? Did costs drop?", "Are margins healthy?"],
        ),
        (
            "Alert! System overloaded! Immediate action required!",
            ["Alert! System overloaded!", "Immediate action required!"],
        ),
    ],
)
def test_zero_overlap_preserves_sentence_punctuation(text: str, expected: list[str]) -> None:
    splitter = RecursiveCharacterSplitter(chunk_size=30, chunk_overlap=0)
    chunks = splitter.split_text(text)

    assert chunks == expected
    assert all(len(c) <= 30 for c in chunks)
    assert " ".join(chunks) == text


def test_mixed_sentence_punctuation_preserved_with_overlap() -> None:
    text = "Hello world? How are you! I am fine. Thanks."
    splitter = RecursiveCharacterSplitter(chunk_size=35, chunk_overlap=10)
    chunks = splitter.split_text(text)

    assert len(chunks) == 3
    assert all(len(c) <= 35 for c in chunks)
    assert chunks[0] == "Hello world?"
    assert "How are you! I am fine." in chunks[1]
    assert chunks[2].endswith("Thanks.")


def test_oversized_paragraph_preceded_by_normal_paragraph() -> None:
    intro = "Short intro."
    line_a = "Line A is 25 chars long!!"
    line_b = "Line B is 25 chars long!!"
    line_c = "Line C is 25 chars long!!"
    text = f"{intro}\n\n{line_a}\n{line_b}\n{line_c}"

    splitter = RecursiveCharacterSplitter(chunk_size=40, chunk_overlap=12)
    chunks = splitter.split_text(text)

    assert all(len(c) <= 40 for c in chunks)
    assert chunks[0] == intro
    # Sub-chunk 0 has room (25 chars <= 40), so intro overlap is prepended.
    assert "intro." in chunks[1]
    assert line_a in chunks[1]
    for line in [line_a, line_b, line_c]:
        assert any(line in c for c in chunks)


def test_oversized_paragraph_followed_by_normal_paragraph() -> None:
    long_para = " ".join(["Word"] * 15)
    outro = "Short outro."
    text = f"{long_para}\n\n{outro}"

    splitter = RecursiveCharacterSplitter(chunk_size=40, chunk_overlap=10)
    chunks = splitter.split_text(text)

    assert all(len(c) <= 40 for c in chunks)
    assert chunks[-1].endswith(outro)
    # Overlap from the end of the oversized paragraph is carried into the outro chunk.
    assert "Word" in chunks[-1]
    assert "\n\n" in chunks[-1]


def test_oversized_paragraph_between_normal_paragraphs_preserves_all_text() -> None:
    intro = "Section 1 summary."
    long_para = " ".join(f"Token{i}" for i in range(1, 20))
    outro = "Section 2 conclusion."
    text = f"{intro}\n\n{long_para}\n\n{outro}"

    splitter = RecursiveCharacterSplitter(chunk_size=45, chunk_overlap=12)
    chunks = splitter.split_text(text)

    assert all(0 < len(c) <= 45 for c in chunks)
    assert chunks[0] == intro
    assert chunks[-1].endswith(outro)
    assert len(chunks[-1]) > len(outro)  # Includes overlap from oversized paragraph
    for i in range(1, 20):
        assert any(f"Token{i}" in c for c in chunks)


def test_multipart_overlap_selection_keeps_multiple_small_parts() -> None:
    parts = ["AA", "BB", "CC", "DD", "EE", "FF"]
    text = "\n\n".join(parts)
    # Each part is 2 chars, sep is 2 chars -> "AA\n\nBB\n\nCC\n\nDD" is 14 chars (fits <= 15).
    splitter = RecursiveCharacterSplitter(chunk_size=15, chunk_overlap=8)
    chunks = splitter.split_text(text)

    assert all(len(c) <= 15 for c in chunks)
    assert len(chunks) >= 2
    # Multiple trailing parts ("CC\n\nDD", len 6 <= 8) should be carried into chunk 1.
    assert "CC" in chunks[1] and "DD" in chunks[1]
    for p in parts:
        assert any(p in c for c in chunks)


def test_unicode_emoji_and_cjk_text_splitting() -> None:
    splitter = RecursiveCharacterSplitter(chunk_size=20, chunk_overlap=5)

    emoji_text = "Café résumé naïve 🚀🎉✨ test string."
    emoji_chunks = splitter.split_text(emoji_text)
    assert emoji_chunks
    assert all(0 < len(c) <= 20 for c in emoji_chunks)
    assert "🚀🎉✨" in "".join(emoji_chunks)

    cjk_text = "日本語テスト。これは長い文章です。確認します。"
    cjk_chunks = splitter.split_text(cjk_text)
    assert len(cjk_chunks) == 2
    assert all(0 < len(c) <= 20 for c in cjk_chunks)
    assert cjk_chunks[0][-5:] == cjk_chunks[1][:5]
    assert cjk_chunks[0] + cjk_chunks[1][5:] == cjk_text


def test_multiple_documents_with_same_filename_have_disjoint_chunk_ids() -> None:
    doc1 = _make_document(["Alpha content. " * 6], doc_id="doc_1111111111111111")
    doc2 = _make_document(["Alpha content. " * 6], doc_id="doc_2222222222222222")

    service = ChunkingService(
        splitter=RecursiveCharacterSplitter(chunk_size=50, chunk_overlap=10)
    )
    chunks1 = service.chunk_document(doc1)
    chunks2 = service.chunk_document(doc2)

    assert chunks1 and chunks2
    assert {c.filename for c in chunks1} == {c.filename for c in chunks2}
    assert {c.chunk_id for c in chunks1}.isdisjoint({c.chunk_id for c in chunks2})
