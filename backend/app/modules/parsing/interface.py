"""
Document Parser Interface.
All format-specific parsers implement DocumentParser.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field

from app.core.constants import FileType


class ParsedPage(BaseModel):
    """Represents text and metadata extracted from a single document page or section."""
    page_number: int = 1
    text: str
    section_heading: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ParsedDocument(BaseModel):
    """Complete structured output from parsing a document."""
    filename: str
    file_type: FileType
    total_pages: int
    pages: list[ParsedPage]
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def full_text(self) -> str:
        """Concatenate all pages with double newline separation."""
        return "\n\n".join(p.text for p in self.pages if p.text.strip())


class DocumentParser(ABC):
    """Abstract Base Class for file format parsers."""

    @abstractmethod
    async def parse(self, content: bytes, filename: str) -> ParsedDocument:
        """Parse raw document bytes into a structured ParsedDocument."""
        ...
