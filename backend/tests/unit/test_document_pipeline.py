"""
Unit tests for DocumentProcessor (Document Ingestion Pipeline).
"""

from __future__ import annotations

from unittest.mock import AsyncMock
import pytest

from app.core.constants import DocumentStatus, FileType, KafkaTopic
from app.modules.ingestion.pipeline import DocumentProcessor
from app.shared.models.document import Document, IngestionJob
from app.shared.models.knowledge_base import KnowledgeBase


@pytest.fixture
def mock_doc_repo():
    return AsyncMock()


@pytest.fixture
def mock_chunk_repo():
    return AsyncMock()


@pytest.fixture
def mock_job_repo():
    return AsyncMock()


@pytest.fixture
def mock_kb_repo():
    return AsyncMock()


@pytest.fixture
def mock_storage():
    return AsyncMock()


@pytest.fixture
def mock_kafka():
    return AsyncMock()


@pytest.fixture
def document_processor(
    mock_doc_repo, mock_chunk_repo, mock_job_repo, mock_kb_repo, mock_storage, mock_kafka
):
    return DocumentProcessor(
        doc_repo=mock_doc_repo,
        chunk_repo=mock_chunk_repo,
        job_repo=mock_job_repo,
        kb_repo=mock_kb_repo,
        storage=mock_storage,
        kafka=mock_kafka,
    )


class TestDocumentProcessor:
    @pytest.mark.asyncio
    async def test_idempotent_skip_when_already_chunked(
        self, document_processor, mock_doc_repo, mock_chunk_repo
    ):
        doc = Document(
            id="doc_123",
            org_id="org_123",
            kb_id="kb_123",
            filename="test.txt",
            file_type=FileType.TXT,
            file_size_bytes=100,
            content_checksum="c",
            s3_storage_key="k",
            uploaded_by_user_id="u",
            processing_status=DocumentStatus.CHUNKED,
        )
        mock_doc_repo.find_by_id_and_org.return_value = doc
        mock_chunk_repo.find_by_document.return_value = []

        chunks = await document_processor.process_document({
            "doc_id": "doc_123",
            "org_id": "org_123",
            "kb_id": "kb_123",
            "filename": "test.txt",
            "file_type": "txt",
            "s3_storage_key": "k",
        })

        assert chunks == []
        mock_chunk_repo.insert_chunks.assert_not_called()

    @pytest.mark.asyncio
    async def test_full_pipeline_parses_chunks_and_publishes_event(
        self,
        document_processor,
        mock_doc_repo,
        mock_chunk_repo,
        mock_job_repo,
        mock_kb_repo,
        mock_storage,
        mock_kafka,
    ):
        doc = Document(
            id="doc_123",
            org_id="org_123",
            kb_id="kb_123",
            filename="test.txt",
            file_type=FileType.TXT,
            file_size_bytes=100,
            content_checksum="c",
            s3_storage_key="k",
            uploaded_by_user_id="u",
            processing_status=DocumentStatus.UPLOADED,
        )
        mock_doc_repo.find_by_id_and_org.return_value = doc
        mock_job_repo.find_latest_by_doc.return_value = IngestionJob(
            id="job_123", org_id="org_123", kb_id="kb_123", doc_id="doc_123", correlation_id="c"
        )
        mock_storage.download.return_value = (
            b"Antigravity is an enterprise agentic AI platform.\n\n"
            b"It supports advanced multi-tenant RAG systems with Qdrant and Gemini."
        )
        mock_kb_repo.find_by_id_and_org.return_value = KnowledgeBase(
            id="kb_123", org_id="org_123", name="Docs"
        )

        chunks = await document_processor.process_document({
            "doc_id": "doc_123",
            "org_id": "org_123",
            "kb_id": "kb_123",
            "filename": "test.txt",
            "file_type": "txt",
            "s3_storage_key": "k",
        })

        assert len(chunks) > 0
        mock_chunk_repo.insert_chunks.assert_awaited_once()
        mock_kafka.publish.assert_awaited_once()
        call_args = mock_kafka.publish.call_args
        assert call_args.kwargs["topic"] == KafkaTopic.DOCUMENT_CHUNKED
        assert call_args.kwargs["key"] == "doc_123"
