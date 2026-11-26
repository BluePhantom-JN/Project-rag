"""
Recursive character chunker.
Splits text hierarchically using natural linguistic boundaries:
  Paragraphs (\\n\\n) -> Lines (\\n) -> Sentences (. ) -> Words ( ) -> Characters.
"""

from __future__ import annotations

from app.modules.chunking.interface import Chunker, RawChunk
from app.modules.parsing.interface import ParsedDocument


class RecursiveChunker(Chunker):
    """Hierarchical text splitter preserving natural document boundaries."""

    SEPARATORS = ["\n\n", "\n", ". ", "? ", "! ", " ", ""]

    def chunk(
        self,
        document: ParsedDocument,
        chunk_size: int = 512,
        chunk_overlap: int = 64,
    ) -> list[RawChunk]:
        if chunk_size <= chunk_overlap:
            raise ValueError("chunk_size must be strictly greater than chunk_overlap")

        chunks: list[RawChunk] = []
        chunk_idx = 0

        for page in document.pages:
            text = page.text.strip()
            if not text:
                continue

            page_chunks = self._split_text(text, self.SEPARATORS, chunk_size, chunk_overlap)
            for seg in page_chunks:
                seg_clean = seg.strip()
                if not seg_clean:
                    continue

                token_count = max(1, len(seg_clean) // 4)
                chunks.append(
                    RawChunk(
                        content=seg_clean,
                        chunk_index=chunk_idx,
                        token_count=token_count,
                        page_number=page.page_number,
                        section_heading=page.section_heading,
                        metadata={"length": len(seg_clean)},
                    )
                )
                chunk_idx += 1

        return chunks

    def _split_text(
        self,
        text: str,
        separators: list[str],
        chunk_size: int,
        chunk_overlap: int,
    ) -> list[str]:
        """Recursively split text using the first matching separator."""
        final_chunks: list[str] = []

        # Find best separator
        separator = separators[-1]
        new_separators: list[str] = []

        for i, sep in enumerate(separators):
            if sep == "":
                separator = ""
                break
            if sep in text:
                separator = sep
                new_separators = separators[i + 1 :]
                break

        splits = text.split(separator) if separator else list(text)

        current_doc: list[str] = []
        current_len = 0

        for s in splits:
            s_len = len(s) + len(separator)
            if current_len + s_len > chunk_size and current_doc:
                combined = separator.join(current_doc).strip()
                if combined:
                    final_chunks.append(combined)

                # Overlap logic: keep trailing parts up to chunk_overlap
                while current_doc and current_len > chunk_overlap:
                    removed = current_doc.pop(0)
                    current_len -= len(removed) + len(separator)

            current_doc.append(s)
            current_len += s_len

        if current_doc:
            combined = separator.join(current_doc).strip()
            if combined:
                final_chunks.append(combined)

        # For any chunk that still exceeds chunk_size, recursively split with next separator
        validated_chunks: list[str] = []
        for c in final_chunks:
            if len(c) > chunk_size and new_separators:
                validated_chunks.extend(
                    self._split_text(c, new_separators, chunk_size, chunk_overlap)
                )
            else:
                validated_chunks.append(c)

        return validated_chunks
