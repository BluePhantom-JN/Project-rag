"""
Plain text and Markdown document parser.
"""

from __future__ import annotations

import asyncio
from app.core.constants import FileType
from app.modules.parsing.interface import DocumentParser, ParsedDocument, ParsedPage


class TextParser(DocumentParser):
    """Parses plain text (.txt) and Markdown (.md) documents."""

    def __init__(self, file_type: FileType = FileType.TXT) -> None:
        self._file_type = file_type

    async def parse(self, content: bytes, filename: str) -> ParsedDocument:
        return await asyncio.to_thread(self._parse_sync, content, filename)

    def _parse_sync(self, content: bytes, filename: str) -> ParsedDocument:
        # Try UTF-8 first, fallback to Latin-1
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            text = content.decode("latin-1", errors="replace")

        text = text.strip()
        lines = text.split("\n")

        # Detect primary heading if markdown
        heading: str | None = None
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("#"):
                heading = stripped.lstrip("#").strip()
                break

        page = ParsedPage(
            page_number=1,
            text=text,
            section_heading=heading,
            metadata={"line_count": len(lines), "char_count": len(text)},
        )

        return ParsedDocument(
            filename=filename,
            file_type=self._file_type,
            total_pages=1,
            pages=[page],
            metadata={},
        )
