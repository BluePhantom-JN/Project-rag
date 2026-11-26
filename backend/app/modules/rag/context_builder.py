"""
Context Window Builder & Source Formatter.
Assembles retrieved candidate chunks into budgeted prompt context with [SOURCE_N] markers.
"""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field

from app.modules.retrieval.interface import ScoredChunk
from app.shared.models.chat import Citation


class ContextBlock(BaseModel):
    """Assembled context payload ready for prompt injection."""
    formatted_context: str
    sources: list[Citation]
    token_estimate: int


class ContextBuilder:
    """
    Constructs an evidence-backed context window from retrieved candidate chunks:
      1. Assigns sequential source identifiers [SOURCE_1], [SOURCE_2], ...
      2. Injects file name, page numbers, and section headings into source headers.
      3. Enforces token budgets to prevent LLM context overflow.
      4. Compiles Citation metadata objects linked to source markers.
    """

    def __init__(self, max_tokens: int = 4000) -> None:
        self.max_tokens = max_tokens

    def build_context(self, chunks: list[ScoredChunk]) -> ContextBlock:
        if not chunks:
            return ContextBlock(
                formatted_context="No relevant source documents found.",
                sources=[],
                token_estimate=0,
            )

        context_parts: list[str] = []
        citations: list[Citation] = []
        accumulated_chars = 0
        max_chars = self.max_tokens * 4  # ~4 characters per token heuristic

        for idx, chunk in enumerate(chunks, start=1):
            file_name = chunk.metadata.get("file_name", "") or "document"
            header_items = [f"File: {file_name}"]
            if chunk.page_number is not None:
                header_items.append(f"Page: {chunk.page_number}")
            if chunk.section_heading:
                header_items.append(f"Section: {chunk.section_heading}")

            header_str = ", ".join(header_items)
            part_str = f"[SOURCE_{idx}] ({header_str})\n{chunk.content}\n"

            if accumulated_chars + len(part_str) > max_chars and context_parts:
                # Token budget reached, stop packing additional chunks
                break

            context_parts.append(part_str)
            accumulated_chars += len(part_str)

            citations.append(
                Citation(
                    citation_index=idx,
                    chunk_id=chunk.chunk_id,
                    doc_id=chunk.doc_id,
                    file_name=file_name,
                    page_number=chunk.page_number,
                    section_heading=chunk.section_heading,
                    snippet=chunk.content[:200] + ("..." if len(chunk.content) > 200 else ""),
                    score=chunk.score,
                )
            )

        formatted_context = "\n---\n".join(context_parts)
        token_estimate = len(formatted_context) // 4

        return ContextBlock(
            formatted_context=formatted_context,
            sources=citations,
            token_estimate=token_estimate,
        )
