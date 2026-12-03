"""Document chunking service preserving page-level provenance."""

from typing import Optional

from src.chunking.splitter import RecursiveCharacterSplitter
from src.config import Settings, get_settings
from src.exceptions import ChunkingError
from src.logging_config import get_logger
from src.models.document import DocumentChunk, DocumentRecord, PageRecord, build_chunk_id

logger = get_logger(__name__)


class ChunkingService:
    """Splits extracted DocumentRecord pages into traceable DocumentChunk objects."""

    def __init__(self, splitter: RecursiveCharacterSplitter) -> None:
        self.splitter = splitter

    @classmethod
    def from_settings(cls, settings: Optional[Settings] = None) -> "ChunkingService":
        """Build a ChunkingService configured from application Settings."""
        cfg = settings or get_settings()
        splitter = RecursiveCharacterSplitter(
            chunk_size=cfg.chunk_size,
            chunk_overlap=cfg.chunk_overlap,
        )
        return cls(splitter=splitter)

    def chunk_page(
        self,
        page: PageRecord,
        content_hash: Optional[str] = None,
        start_chunk_index: int = 0,
    ) -> list[DocumentChunk]:
        """Split a single PageRecord into DocumentChunk objects without cross-page mixing."""
        if not isinstance(page, PageRecord):
            raise ChunkingError("Expected a PageRecord instance for page chunking.")
        if start_chunk_index < 0:
            raise ChunkingError(f"start_chunk_index must be non-negative, got {start_chunk_index}.")

        if not page.text or not page.text.strip():
            return []

        raw_chunks = self.splitter.split_text(page.text)
        chunks: list[DocumentChunk] = []

        for offset, chunk_text in enumerate(raw_chunks):
            chunk_index = start_chunk_index + offset
            chunk_id = build_chunk_id(
                document_id=page.document_id,
                page_number=page.page_number,
                chunk_index=chunk_index,
            )
            metadata = {
                "extraction_method": page.extraction_method.value,
                "ocr_applied": page.ocr_applied,
                "ocr_language_used": page.ocr_language_used,
                "char_count": len(chunk_text),
            }
            if content_hash:
                metadata["content_hash"] = content_hash

            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    document_id=page.document_id,
                    filename=page.filename,
                    page_number=page.page_number,
                    chunk_index=chunk_index,
                    text=chunk_text,
                    metadata=metadata,
                )
            )

        return chunks

    def chunk_document(self, document: DocumentRecord) -> list[DocumentChunk]:
        """Chunk all pages of a DocumentRecord independently in page order."""
        if not isinstance(document, DocumentRecord):
            raise ChunkingError("Expected a DocumentRecord instance for document chunking.")

        all_chunks: list[DocumentChunk] = []
        for page in document.pages:
            page_chunks = self.chunk_page(
                page=page,
                content_hash=document.content_hash,
                start_chunk_index=len(all_chunks),
            )
            all_chunks.extend(page_chunks)

        logger.info(
            "Completed document chunking",
            extra={
                "extra_fields": {
                    "document_id": document.document_id,
                    "filename": document.filename,
                    "page_count": document.page_count,
                    "chunk_count": len(all_chunks),
                }
            },
        )
        return all_chunks
