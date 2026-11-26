"""
PDF document parser using PyMuPDF (fitz).
Extracts page-level text, headings, and page boundaries.
"""

from __future__ import annotations

import asyncio
import io
import fitz  # PyMuPDF

from app.core.constants import FileType
from app.core.exceptions import EKIPException
from app.modules.parsing.interface import DocumentParser, ParsedDocument, ParsedPage


class PDFParser(DocumentParser):
    """Parses PDF documents into page-level structured text."""

    async def parse(self, content: bytes, filename: str) -> ParsedDocument:
        return await asyncio.to_thread(self._parse_sync, content, filename)

    def _parse_sync(self, content: bytes, filename: str) -> ParsedDocument:
        try:
            doc = fitz.open(stream=content, filetype="pdf")
        except Exception as e:
            raise EKIPException(f"Failed to open PDF document '{filename}': {e}") from e

        pages: list[ParsedPage] = []
        try:
            for page_idx in range(len(doc)):
                page = doc[page_idx]
                text = page.get_text("text").strip()
                if not text:
                    continue

                # Simple heading detection: check first line if short and capitalized
                lines = [line.strip() for line in text.split("\n") if line.strip()]
                heading = lines[0] if lines and len(lines[0]) < 80 else None

                pages.append(
                    ParsedPage(
                        page_number=page_idx + 1,
                        text=text,
                        section_heading=heading,
                        metadata={
                            "page_rect": [page.rect.width, page.rect.height],
                            "line_count": len(lines),
                        },
                    )
                )

            total_pages = len(doc)
            metadata = {
                "format": doc.metadata.get("format", "PDF"),
                "title": doc.metadata.get("title", ""),
                "author": doc.metadata.get("author", ""),
            }
        finally:
            doc.close()

        return ParsedDocument(
            filename=filename,
            file_type=FileType.PDF,
            total_pages=total_pages if total_pages > 0 else 1,
            pages=pages,
            metadata=metadata,
        )
