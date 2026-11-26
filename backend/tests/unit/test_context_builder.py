"""
Unit tests for Context Window Builder.
"""

from __future__ import annotations

import pytest

from app.modules.rag.context_builder import ContextBuilder
from app.modules.retrieval.interface import ScoredChunk


def make_chunk(
    chunk_id: str,
    content: str,
    page_number: int | None = None,
    section_heading: str | None = None,
    file_name: str = "policy.pdf",
) -> ScoredChunk:
    return ScoredChunk(
        chunk_id=chunk_id,
        doc_id="doc-1",
        kb_id="kb-1",
        org_id="org-1",
        content=content,
        score=0.9,
        page_number=page_number,
        section_heading=section_heading,
        metadata={"file_name": file_name},
    )


class TestContextBuilder:
    def test_empty_chunks_returns_fallback(self) -> None:
        builder = ContextBuilder(max_tokens=2000)
        block = builder.build_context([])
        assert "No relevant source documents found" in block.formatted_context
        assert block.sources == []
        assert block.token_estimate == 0

    def test_build_context_with_metadata_headers(self) -> None:
        builder = ContextBuilder(max_tokens=2000)
        c1 = make_chunk(
            "c1",
            "Employees are entitled to 20 vacation days annually.",
            page_number=3,
            section_heading="Annual Leave",
            file_name="handbook.pdf",
        )
        c2 = make_chunk(
            "c2",
            "Up to 10 days of unused leave may be carried forward.",
            page_number=4,
            section_heading="Carry Forward",
            file_name="handbook.pdf",
        )

        block = builder.build_context([c1, c2])

        assert len(block.sources) == 2
        assert block.sources[0].citation_index == 1
        assert block.sources[0].file_name == "handbook.pdf"
        assert block.sources[0].page_number == 3
        assert block.sources[0].section_heading == "Annual Leave"

        assert block.sources[1].citation_index == 2
        assert block.sources[1].page_number == 4

        # Verify context text has [SOURCE_1] and [SOURCE_2] markers
        assert "[SOURCE_1] (File: handbook.pdf, Page: 3, Section: Annual Leave)" in block.formatted_context
        assert "[SOURCE_2] (File: handbook.pdf, Page: 4, Section: Carry Forward)" in block.formatted_context

    def test_token_budget_truncation(self) -> None:
        # Small budget: 50 tokens (~200 characters)
        builder = ContextBuilder(max_tokens=50)
        chunks = [
            make_chunk(f"c{i}", f"This is chunk content number {i} with substantial additional text to test budgeting limits.")
            for i in range(10)
        ]

        block = builder.build_context(chunks)
        # Should contain at least 1 but not all 10
        assert 1 <= len(block.sources) < 10
