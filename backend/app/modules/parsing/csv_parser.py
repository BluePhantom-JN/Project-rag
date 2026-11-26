"""
CSV document parser using pandas.
Converts tabular structured data into semantically dense text representations.
"""

from __future__ import annotations

import asyncio
import io
import pandas as pd

from app.core.constants import FileType
from app.core.exceptions import EKIPException
from app.modules.parsing.interface import DocumentParser, ParsedDocument, ParsedPage


class CSVParser(DocumentParser):
    """Parses CSV documents into structured, semantically contextual rows."""

    async def parse(self, content: bytes, filename: str) -> ParsedDocument:
        return await asyncio.to_thread(self._parse_sync, content, filename)

    def _parse_sync(self, content: bytes, filename: str) -> ParsedDocument:
        try:
            df = pd.read_csv(io.BytesIO(content))
        except Exception as e:
            raise EKIPException(f"Failed to parse CSV '{filename}': {e}") from e

        rows_as_text: list[str] = []
        columns = [str(c).strip() for c in df.columns]

        for idx, row in df.iterrows():
            row_parts = [f"{col}: {row[col]}" for col in columns if pd.notna(row[col])]
            if row_parts:
                rows_as_text.append(f"Row {idx + 1}: " + ", ".join(row_parts))

        combined_text = "\n".join(rows_as_text).strip()

        page = ParsedPage(
            page_number=1,
            text=combined_text,
            section_heading=f"Table with columns: {', '.join(columns)}",
            metadata={"row_count": len(df), "column_count": len(columns)},
        )

        return ParsedDocument(
            filename=filename,
            file_type=FileType.CSV,
            total_pages=1,
            pages=[page],
            metadata={"columns": columns},
        )
