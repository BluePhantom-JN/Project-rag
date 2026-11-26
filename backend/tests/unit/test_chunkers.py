"""
Unit tests for Text Chunkers (FixedChunker, RecursiveChunker, ChunkerFactory).
"""

from __future__ import annotations

import pytest

from app.core.constants import ChunkingStrategy, FileType
from app.core.exceptions import EKIPException
from app.modules.chunking.factory import ChunkerFactory
from app.modules.chunking.fixed_chunker import FixedChunker
from app.modules.chunking.recursive_chunker import RecursiveChunker
from app.modules.parsing.interface import ParsedDocument, ParsedPage


@pytest.fixture
def sample_document() -> ParsedDocument:
    p1 = ParsedPage(
        page_number=1,
        text="FastAPI is a modern, fast web framework for building APIs with Python.\n\nIt is based on standard Python type hints.",
        section_heading="Introduction",
    )
    p2 = ParsedPage(
        page_number=2,
        text="Qdrant is a vector similarity search engine.\n\nIt provides production-ready service with a convenient API.",
        section_heading="Vector Database",
    )
    return ParsedDocument(
        filename="test.txt",
        file_type=FileType.TXT,
        total_pages=2,
        pages=[p1, p2],
    )


class TestFixedChunker:
    def test_fixed_chunking(self, sample_document):
        chunker = FixedChunker()
        chunks = chunker.chunk(sample_document, chunk_size=50, chunk_overlap=10)

        assert len(chunks) > 0
        assert all(len(c.content) <= 50 for c in chunks)
        assert chunks[0].page_number == 1
        assert chunks[0].section_heading == "Introduction"

    def test_invalid_overlap_raises(self, sample_document):
        chunker = FixedChunker()
        with pytest.raises(ValueError):
            chunker.chunk(sample_document, chunk_size=50, chunk_overlap=50)


class TestRecursiveChunker:
    def test_recursive_chunking_preserves_structure(self, sample_document):
        chunker = RecursiveChunker()
        chunks = chunker.chunk(sample_document, chunk_size=80, chunk_overlap=10)

        assert len(chunks) > 0
        # All chunks must be within size bound
        assert all(len(c.content) <= 80 for c in chunks)
        # Check indices are sequential
        assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


class TestChunkerFactory:
    def test_factory_returns_expected_chunker(self):
        assert isinstance(ChunkerFactory.get_chunker(ChunkingStrategy.FIXED), FixedChunker)
        assert isinstance(ChunkerFactory.get_chunker("recursive"), RecursiveChunker)

    def test_invalid_strategy_raises(self):
        with pytest.raises(EKIPException):
            ChunkerFactory.get_chunker("unknown_strategy")
