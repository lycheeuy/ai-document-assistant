"""Recursive character text splitter with boundary-aware overlap."""

from src.exceptions import ChunkingError

DEFAULT_SEPARATORS: tuple[str, ...] = ("\n\n", "\n", ". ", "? ", "! ", " ", "")


def _tail_overlap(text: str, max_chars: int) -> str:
    """Return a trailing snippet of up to max_chars, aligned to a word boundary when possible."""
    if max_chars <= 0 or not text:
        return ""
    if len(text) <= max_chars:
        return text.strip()
    snippet = text[-max_chars:]
    # Snap forward past the first whitespace so we don't start mid-word.
    first_space = snippet.find(" ")
    if 0 < first_space < len(snippet) - 1:
        snippet = snippet[first_space + 1 :]
    return snippet.strip()


def _split_preserving_separator(text: str, sep: str) -> tuple[list[str], str]:
    """Split text on sep while preserving non-whitespace punctuation on preceding parts."""
    if not sep.strip():
        parts = [part for part in text.split(sep) if part and part.strip()]
        return parts, sep

    punct = sep.rstrip()
    joiner = sep[len(punct) :]
    raw_parts = text.split(sep)
    parts: list[str] = []
    last_idx = len(raw_parts) - 1
    for idx, raw in enumerate(raw_parts):
        piece = f"{raw}{punct}" if idx < last_idx and raw.strip() else raw
        if piece and piece.strip():
            parts.append(piece)
    return parts, joiner


class RecursiveCharacterSplitter:
    """Split text recursively by paragraph, sentence, whitespace, and character boundaries."""

    def __init__(
        self,
        chunk_size: int = 1000,
        chunk_overlap: int = 150,
        separators: tuple[str, ...] = DEFAULT_SEPARATORS,
    ) -> None:
        if chunk_size <= 0:
            raise ChunkingError(f"chunk_size must be positive, got {chunk_size}.")
        if chunk_overlap < 0:
            raise ChunkingError(f"chunk_overlap must be non-negative, got {chunk_overlap}.")
        if chunk_overlap >= chunk_size:
            raise ChunkingError(
                f"chunk_overlap ({chunk_overlap}) must be smaller than chunk_size ({chunk_size})."
            )
        if not separators:
            raise ChunkingError("separators must not be empty.")

        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = separators

    def split_text(self, text: str) -> list[str]:
        """Split text into non-empty chunks respecting chunk_size and chunk_overlap."""
        if not text or not text.strip():
            return []

        stripped = text.strip()
        if len(stripped) <= self.chunk_size:
            return [stripped]

        return [
            chunk
            for chunk in self._split_recursive(stripped, self.separators)
            if chunk and chunk.strip()
        ]

    def _split_recursive(self, text: str, separators: tuple[str, ...]) -> list[str]:
        if len(text) <= self.chunk_size:
            return [text.strip()] if text.strip() else []

        chosen_idx = len(separators) - 1
        chosen_sep = ""
        for idx, sep in enumerate(separators):
            if sep == "" or sep in text:
                chosen_idx = idx
                chosen_sep = sep
                break

        if chosen_sep == "":
            return self._split_by_characters(text)

        parts, joiner = _split_preserving_separator(text, chosen_sep)
        remaining_separators = separators[chosen_idx + 1 :]
        if not remaining_separators:
            remaining_separators = ("",)

        chunks: list[str] = []
        current_parts: list[str] = []

        for part in parts:
            if len(part) > self.chunk_size:
                if current_parts:
                    emitted = joiner.join(current_parts).strip()
                    if emitted:
                        chunks.append(emitted)
                    current_parts = []

                sub_chunks = self._split_recursive(part, remaining_separators)
                if self.chunk_overlap > 0 and chunks and sub_chunks:
                    room = self.chunk_size - len(sub_chunks[0]) - len(joiner)
                    if room > 0:
                        tail = _tail_overlap(chunks[-1], min(self.chunk_overlap, room))
                        if tail:
                            sub_chunks[0] = f"{tail}{joiner}{sub_chunks[0]}"
                chunks.extend(sub_chunks)
                continue

            if not current_parts and self.chunk_overlap > 0 and chunks:
                max_tail = min(
                    self.chunk_overlap,
                    self.chunk_size - len(part) - len(joiner),
                )
                tail = _tail_overlap(chunks[-1], max_tail)
                current_parts = [tail, part] if tail else [part]
                continue

            candidate = joiner.join([*current_parts, part]) if current_parts else part
            if len(candidate) <= self.chunk_size:
                current_parts.append(part)
                continue

            emitted = joiner.join(current_parts).strip()
            if emitted:
                chunks.append(emitted)

            overlap_parts = self._select_overlap_parts(
                current_parts=current_parts,
                next_part=part,
                sep=joiner,
            )
            if overlap_parts:
                current_parts = [*overlap_parts, part]
            else:
                max_tail = min(
                    self.chunk_overlap,
                    self.chunk_size - len(part) - len(joiner),
                )
                tail = _tail_overlap(emitted, max_tail) if emitted else ""
                current_parts = [tail, part] if tail else [part]

        if current_parts:
            emitted = joiner.join(current_parts).strip()
            if emitted:
                chunks.append(emitted)

        return chunks

    def _select_overlap_parts(
        self,
        current_parts: list[str],
        next_part: str,
        sep: str,
    ) -> list[str]:
        if self.chunk_overlap <= 0 or len(current_parts) <= 1:
            return []

        selected: list[str] = []
        # Never keep all of current_parts, ensuring forward progress.
        for part in reversed(current_parts[1:]):
            trial = [part, *selected]
            overlap_str = sep.join(trial)
            if len(overlap_str) > self.chunk_overlap:
                break
            if len(sep.join([*trial, next_part])) > self.chunk_size:
                break
            selected = trial
        return selected

    def _split_by_characters(self, text: str) -> list[str]:
        step = self.chunk_size - self.chunk_overlap
        chunks: list[str] = []
        start = 0
        length = len(text)
        while start < length:
            end = min(start + self.chunk_size, length)
            piece = text[start:end].strip()
            if piece:
                chunks.append(piece)
            if end >= length:
                break
            start += step
        return chunks
