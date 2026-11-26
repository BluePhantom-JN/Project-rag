"""
Factory for instantiating document parsers based on FileType.
"""

from __future__ import annotations

from app.core.constants import FileType
from app.core.exceptions import EKIPException
from app.modules.parsing.csv_parser import CSVParser
from app.modules.parsing.docx_parser import DOCXParser
from app.modules.parsing.interface import DocumentParser
from app.modules.parsing.pdf_parser import PDFParser
from app.modules.parsing.txt_parser import TextParser


class ParserFactory:
    """Selects and instantiates the appropriate parser for a given file type."""

    @staticmethod
    def get_parser(file_type: FileType | str) -> DocumentParser:
        if isinstance(file_type, str):
            try:
                file_type = FileType(file_type.lower())
            except ValueError:
                raise EKIPException(f"Unsupported file type: {file_type}")

        if file_type == FileType.PDF:
            return PDFParser()
        elif file_type == FileType.DOCX:
            return DOCXParser()
        elif file_type == FileType.TXT:
            return TextParser(FileType.TXT)
        elif file_type == FileType.MD:
            return TextParser(FileType.MD)
        elif file_type == FileType.CSV:
            return CSVParser()
        else:
            raise EKIPException(f"No parser available for file type: {file_type}")
