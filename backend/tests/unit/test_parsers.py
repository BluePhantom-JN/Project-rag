"""
Unit tests for Document Parsers (PDF, DOCX, TXT, MD, CSV, ParserFactory).
"""

from __future__ import annotations

import io
import docx
import fitz
import pytest

from app.core.constants import FileType
from app.core.exceptions import EKIPException
from app.modules.parsing.csv_parser import CSVParser
from app.modules.parsing.docx_parser import DOCXParser
from app.modules.parsing.factory import ParserFactory
from app.modules.parsing.pdf_parser import PDFParser
from app.modules.parsing.txt_parser import TextParser


class TestTextParser:
    @pytest.mark.asyncio
    async def test_parse_plain_text(self):
        content = b"Line 1: Hello World\nLine 2: Enterprise RAG Platform\nLine 3: Fast and accurate"
        parser = TextParser(FileType.TXT)
        doc = await parser.parse(content, "sample.txt")

        assert doc.filename == "sample.txt"
        assert doc.file_type == FileType.TXT
        assert doc.total_pages == 1
        assert "Hello World" in doc.full_text

    @pytest.mark.asyncio
    async def test_parse_markdown_extracts_heading(self):
        content = b"# Document Architecture\n\nThis is an introduction to RAG architecture.\n\n## Components\n- Ingestion\n- Retrieval"
        parser = TextParser(FileType.MD)
        doc = await parser.parse(content, "arch.md")

        assert doc.file_type == FileType.MD
        assert doc.pages[0].section_heading == "Document Architecture"
        assert "Ingestion" in doc.full_text


class TestCSVParser:
    @pytest.mark.asyncio
    async def test_parse_csv_into_semantic_rows(self):
        csv_data = b"product_id,product_name,category,price\n101,Widget Alpha,Electronics,29.99\n102,Widget Beta,Tools,49.99"
        parser = CSVParser()
        doc = await parser.parse(csv_data, "catalog.csv")

        assert doc.file_type == FileType.CSV
        assert "Row 1:" in doc.full_text
        assert "product_name: Widget Alpha" in doc.full_text
        assert "price: 29.99" in doc.full_text


class TestPDFParser:
    @pytest.mark.asyncio
    async def test_parse_valid_pdf(self):
        # Generate an in-memory PDF using fitz
        fitz_doc = fitz.open()
        page1 = fitz_doc.new_page()
        page1.insert_text((50, 72), "Chapter 1: Overview\nThis is the first page of our report.")
        page2 = fitz_doc.new_page()
        page2.insert_text((50, 72), "Chapter 2: Methods\nThis is the second page with details.")
        pdf_bytes = fitz_doc.tobytes()
        fitz_doc.close()

        parser = PDFParser()
        doc = await parser.parse(pdf_bytes, "test.pdf")

        assert doc.file_type == FileType.PDF
        assert doc.total_pages == 2
        assert len(doc.pages) == 2
        assert "Chapter 1: Overview" in doc.pages[0].text
        assert "Chapter 2: Methods" in doc.pages[1].text


class TestDOCXParser:
    @pytest.mark.asyncio
    async def test_parse_valid_docx(self):
        # Generate an in-memory DOCX using python-docx
        docx_doc = docx.Document()
        docx_doc.add_heading("System Architecture", level=1)
        docx_doc.add_paragraph("This document outlines the high-level architecture.")
        table = docx_doc.add_table(rows=2, cols=2)
        table.rows[0].cells[0].text = "Service"
        table.rows[0].cells[1].text = "Port"
        table.rows[1].cells[0].text = "Qdrant"
        table.rows[1].cells[1].text = "6333"

        docx_bytes = io.BytesIO()
        docx_doc.save(docx_bytes)
        content = docx_bytes.getvalue()

        parser = DOCXParser()
        doc = await parser.parse(content, "spec.docx")

        assert doc.file_type == FileType.DOCX
        assert "System Architecture" in doc.full_text
        assert "Qdrant | 6333" in doc.full_text


class TestParserFactory:
    def test_factory_returns_correct_parser(self):
        assert isinstance(ParserFactory.get_parser(FileType.PDF), PDFParser)
        assert isinstance(ParserFactory.get_parser("docx"), DOCXParser)
        assert isinstance(ParserFactory.get_parser("txt"), TextParser)
        assert isinstance(ParserFactory.get_parser("csv"), CSVParser)

    def test_factory_unsupported_type_raises(self):
        with pytest.raises(EKIPException):
            ParserFactory.get_parser("exe")
