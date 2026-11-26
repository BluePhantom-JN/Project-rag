"""
Document Chunker Interface and Data Models.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field

from app.modules.parsing.interface import ParsedDocument


class RawChunk(BaseModel):
    """A segment of text produced by a chunker with its lineage metadata."""
    content: str
    chunk_index: int
    token_count: int
    page_number: int | None = None
    section_heading: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class Chunker(ABC):
    """Abstract Base Class for text chunking strategies."""

    @abstractmethod
    def chunk(
        self,
        document: ParsedDocument,
        chunk_size: int = 512,
        chunk_overlap: int = 64,
    ) -> list[RawChunk]:
        """Split a ParsedDocument into chunks respecting size and overlap constraints."""
        ...
