"""Document chunking package (Phase 2A)."""

from src.chunking.service import ChunkingService
from src.chunking.splitter import RecursiveCharacterSplitter

__all__ = [
    "ChunkingService",
    "RecursiveCharacterSplitter",
]
