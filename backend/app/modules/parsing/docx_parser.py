"""
DOCX document parser using python-docx.
Extracts paragraphs, headings, and table contents.
"""

from __future__ import annotations

import asyncio
import io
import docx

from app.core.constants import FileType
from app.core.exceptions import EKIPException
from app.modules.parsing.interface import DocumentParser, ParsedDocument, ParsedPage


class DOCXParser(DocumentParser):
    """Parses DOCX files with heading and table support."""

    async def parse(self, content: bytes, filename: str) -> ParsedDocument:
        return await asyncio.to_thread(self._parse_sync, content, filename)

    def _parse_sync(self, content: bytes, filename: str) -> ParsedDocument:
        try:
            doc = docx.Document(io.BytesIO(content))
        except Exception as e:
            raise EKIPException(f"Failed to open DOCX document '{filename}': {e}") from e

        text_blocks: list[str] = []
        current_heading: str | None = None

        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue

            style_name = para.style.name if para.style else ""
            if "Heading" in style_name:
                current_heading = text
                text_blocks.append(f"\n## {text}\n")
            else:
                text_blocks.append(text)

        # Extract table rows as formatted text
        for table in doc.tables:
            table_rows: list[str] = []
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    table_rows.append(row_text)
            if table_rows:
                text_blocks.append("\n[Table Data]:\n" + "\n".join(table_rows) + "\n")

        full_doc_text = "\n\n".join(text_blocks).strip()

        pages = [
            ParsedPage(
                page_number=1,
                text=full_doc_text,
                section_heading=current_heading,
                metadata={"paragraph_count": len(doc.paragraphs), "table_count": len(doc.tables)},
            )
        ]

        return ParsedDocument(
            filename=filename,
            file_type=FileType.DOCX,
            total_pages=1,
            pages=pages,
            metadata={"source": "docx"},
        )
