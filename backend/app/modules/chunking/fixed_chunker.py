"""
Fixed-size window chunker.
Splits text into chunks of exact size with uniform sliding overlap.
"""

from __future__ import annotations

from app.modules.chunking.interface import Chunker, RawChunk
from app.modules.parsing.interface import ParsedDocument


class FixedChunker(Chunker):
    """Fixed-size character chunking with uniform step overlap."""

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
        step = chunk_size - chunk_overlap

        for page in document.pages:
            text = page.text.strip()
            if not text:
                continue

            start = 0
            text_len = len(text)

            while start < text_len:
                end = min(start + chunk_size, text_len)
                segment = text[start:end].strip()

                if segment:
                    # Token count approximation: 1 token ~ 4 characters
                    token_count = max(1, len(segment) // 4)
                    chunks.append(
                        RawChunk(
                            content=segment,
                            chunk_index=chunk_idx,
                            token_count=token_count,
                            page_number=page.page_number,
                            section_heading=page.section_heading,
                            metadata={"start_char": start, "end_char": end},
                        )
                    )
                    chunk_idx += 1

                if end >= text_len:
                    break
                start += step

        return chunks
