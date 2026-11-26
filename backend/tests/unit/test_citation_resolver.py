"""
Unit tests for Citation Resolver.
"""

from __future__ import annotations

import pytest

from app.modules.rag.citation_resolver import CitationResolver
from app.shared.models.chat import Citation


def make_citation(index: int, chunk_id: str, doc_id: str = "d1") -> Citation:
    return Citation(
        citation_index=index,
        chunk_id=chunk_id,
        doc_id=doc_id,
        file_name="doc.pdf",
        snippet=f"Snippet for {chunk_id}",
        score=0.9,
    )


class TestCitationResolver:
    def test_extract_and_match_citations(self) -> None:
        resolver = CitationResolver()
        sources = [
            make_citation(1, "chunk-100"),
            make_citation(2, "chunk-200"),
            make_citation(3, "chunk-300"),
        ]

        text = "Employees receive 20 days off [SOURCE_1]. In exceptional cases, carry forward is permitted [SOURCE_3]."
        resolved = resolver.resolve_citations(text, sources)

        assert len(resolved) == 2
        assert resolved[0].chunk_id == "chunk-100"
        assert resolved[1].chunk_id == "chunk-300"

    def test_deduplicates_repeated_citations(self) -> None:
        resolver = CitationResolver()
        sources = [make_citation(1, "chunk-100")]

        text = "Fact A [SOURCE_1]. Fact B also from the same source [SOURCE_1]."
        resolved = resolver.resolve_citations(text, sources)

        assert len(resolved) == 1
        assert resolved[0].chunk_id == "chunk-100"

    def test_ignores_unreferenced_sources(self) -> None:
        resolver = CitationResolver()
        sources = [
            make_citation(1, "chunk-1"),
            make_citation(2, "chunk-2"),
        ]

        text = "Only the second source was cited [SOURCE_2]."
        resolved = resolver.resolve_citations(text, sources)

        assert len(resolved) == 1
        assert resolved[0].chunk_id == "chunk-2"

    def test_fallback_when_no_markers_in_text(self) -> None:
        resolver = CitationResolver()
        sources = [
            make_citation(1, "top-chunk"),
            make_citation(2, "second-chunk"),
        ]

        text = "Answer text that forgot to include citation markers."
        resolved = resolver.resolve_citations(text, sources)

        # Falls back to top source
        assert len(resolved) == 1
        assert resolved[0].chunk_id == "top-chunk"
