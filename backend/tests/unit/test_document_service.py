"""
Unit tests for DocumentService and IngestionService.
"""

from __future__ import annotations

from unittest.mock import AsyncMock
import pytest

from app.core.constants import DocumentStatus, FileType, IngestionStage
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.modules.documents.service import DocumentService
from app.modules.ingestion.service import IngestionService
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
def mock_audit():
    return AsyncMock()


@pytest.fixture
def doc_service(mock_doc_repo, mock_chunk_repo, mock_job_repo, mock_audit):
    return DocumentService(
        doc_repo=mock_doc_repo,
        chunk_repo=mock_chunk_repo,
        job_repo=mock_job_repo,
        audit=mock_audit,
    )


@pytest.fixture
def ingestion_service(
    mock_doc_repo, mock_job_repo, mock_kb_repo, mock_storage, mock_kafka, mock_audit
):
    return IngestionService(
        doc_repo=mock_doc_repo,
        job_repo=mock_job_repo,
        kb_repo=mock_kb_repo,
        storage=mock_storage,
        kafka=mock_kafka,
        audit=mock_audit,
    )


def _make_dummy_doc(doc_id: str = "doc_123", kb_id: str = "kb_123", org_id: str = "org_123") -> Document:
    return Document(
        id=doc_id,
        org_id=org_id,
        kb_id=kb_id,
        filename="test.txt",
        file_type=FileType.TXT,
        file_size_bytes=100,
        content_checksum="abc",
        s3_storage_key="key",
        uploaded_by_user_id="usr_123",
    )


class TestDocumentService:
    @pytest.mark.asyncio
    async def test_get_document_success(self, doc_service, mock_doc_repo):
        dummy = _make_dummy_doc()
        mock_doc_repo.find_by_id_and_org.return_value = dummy

        doc = await doc_service.get_document("doc_123", "org_123")
        assert doc.id == "doc_123"

    @pytest.mark.asyncio
    async def test_get_document_not_found_raises(self, doc_service, mock_doc_repo):
        mock_doc_repo.find_by_id_and_org.return_value = None
        with pytest.raises(NotFoundError):
            await doc_service.get_document("nonexistent", "org_123")


class TestIngestionService:
    @pytest.mark.asyncio
    async def test_ingest_empty_file_raises_validation_error(self, ingestion_service):
        with pytest.raises(ValidationError):
            await ingestion_service.ingest_document(
                org_id="org_123",
                kb_id="kb_123",
                user_id="usr_123",
                filename="empty.txt",
                content=b"",
            )

    @pytest.mark.asyncio
    async def test_ingest_unsupported_file_raises_validation_error(self, ingestion_service):
        with pytest.raises(ValidationError):
            await ingestion_service.ingest_document(
                org_id="org_123",
                kb_id="kb_123",
                user_id="usr_123",
                filename="binary.exe",
                content=b"MZ123456",
            )

    @pytest.mark.asyncio
    async def test_ingest_duplicate_file_raises_conflict(
        self, ingestion_service, mock_kb_repo, mock_doc_repo
    ):
        mock_kb_repo.find_by_id_and_org.return_value = KnowledgeBase(
            id="kb_123", org_id="org_123", name="Docs"
        )
        mock_doc_repo.find_by_checksum.return_value = _make_dummy_doc()

        with pytest.raises(ConflictError):
            await ingestion_service.ingest_document(
                org_id="org_123",
                kb_id="kb_123",
                user_id="usr_123",
                filename="sample.txt",
                content=b"Sample content",
            )

    @pytest.mark.asyncio
    async def test_ingest_success_publishes_kafka_event(
        self, ingestion_service, mock_kb_repo, mock_doc_repo, mock_storage, mock_kafka, mock_job_repo
    ):
        mock_kb_repo.find_by_id_and_org.return_value = KnowledgeBase(
            id="kb_123", org_id="org_123", name="Docs"
        )
        mock_doc_repo.find_by_checksum.return_value = None
        mock_doc_repo.create_document.return_value = _make_dummy_doc()
        mock_job_repo.create_job.return_value = IngestionJob(
            id="job_123", org_id="org_123", kb_id="kb_123", doc_id="doc_123", correlation_id="c_123"
        )

        doc, job = await ingestion_service.ingest_document(
            org_id="org_123",
            kb_id="kb_123",
            user_id="usr_123",
            filename="report.txt",
            content=b"This is the report text content for RAG testing.",
        )

        assert doc.id == "doc_123"
        assert job.id == "job_123"
        mock_storage.upload.assert_awaited_once()
        mock_kafka.publish.assert_awaited_once()
