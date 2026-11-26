"""
Unit tests for the Embedding and Vector Indexing Pipeline.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
import pytest

from app.core.constants import DocumentStatus, FileType, IngestionStage, KafkaTopic
from app.core.exceptions import EKIPException
from app.modules.embeddings.mock_provider import MockEmbeddingProvider
from app.modules.embeddings.bm25_provider import BM25SparseProvider
from app.modules.indexing.pipeline import EmbeddingProcessor
from app.shared.models.document import Chunk, Document, IngestionJob


class TestEmbeddingProcessor:
    @pytest.fixture
    def mock_doc_repo(self) -> MagicMock:
        repo = MagicMock()
        repo.find_by_id_and_org = AsyncMock()
        repo.update_status = AsyncMock()
        return repo

    @pytest.fixture
    def mock_chunk_repo(self) -> MagicMock:
        repo = MagicMock()
        repo.find_by_document = AsyncMock()
        return repo

    @pytest.fixture
    def mock_job_repo(self) -> MagicMock:
        repo = MagicMock()
        repo.find_by_id = AsyncMock()
        repo.find_latest_by_doc = AsyncMock()
        repo.update_job = AsyncMock()
        return repo

    @pytest.fixture
    def mock_indexing_service(self) -> MagicMock:
        service = MagicMock()
        service.get_collection_name = MagicMock(return_value="kb_kb-1")
        service.ensure_collection = AsyncMock()
        service.upsert_chunks = AsyncMock(return_value=2)
        return service

    @pytest.fixture
    def mock_kafka(self) -> MagicMock:
        kafka = MagicMock()
        kafka.publish = AsyncMock()
        return kafka

    @pytest.fixture
    def processor(
        self,
        mock_doc_repo: MagicMock,
        mock_chunk_repo: MagicMock,
        mock_job_repo: MagicMock,
        mock_indexing_service: MagicMock,
        mock_kafka: MagicMock,
    ) -> EmbeddingProcessor:
        dense_provider = MockEmbeddingProvider(dimension=64)
        sparse_provider = BM25SparseProvider()
        return EmbeddingProcessor(
            doc_repo=mock_doc_repo,
            chunk_repo=mock_chunk_repo,
            job_repo=mock_job_repo,
            indexing_service=mock_indexing_service,
            dense_provider=dense_provider,
            sparse_provider=sparse_provider,
            kafka=mock_kafka,
        )

    @pytest.mark.asyncio
    async def test_process_chunks_success(
        self,
        processor: EmbeddingProcessor,
        mock_doc_repo: MagicMock,
        mock_chunk_repo: MagicMock,
        mock_job_repo: MagicMock,
        mock_indexing_service: MagicMock,
        mock_kafka: MagicMock,
    ) -> None:
        doc = Document(
            id="doc-123",
            org_id="org-456",
            kb_id="kb-1",
            filename="test.pdf",
            file_type=FileType.PDF,
            file_size_bytes=1000,
            content_checksum="chk123",
            s3_storage_key="s3/key",
            uploaded_by_user_id="user-1",
            processing_status=DocumentStatus.CHUNKED,
            total_chunks=2,
        )
        mock_doc_repo.find_by_id_and_org.return_value = doc

        job = IngestionJob(
            id="job-1",
            org_id="org-456",
            kb_id="kb-1",
            doc_id="doc-123",
            correlation_id="corr-1",
            stage=IngestionStage.CHUNK,
            status=DocumentStatus.CHUNKED,
        )
        mock_job_repo.find_by_id.return_value = job

        chunks = [
            Chunk(
                id="c-1",
                org_id="org-456",
                kb_id="kb-1",
                doc_id="doc-123",
                chunk_index=0,
                content="First chunk text for indexing",
                token_count=6,
            ),
            Chunk(
                id="c-2",
                org_id="org-456",
                kb_id="kb-1",
                doc_id="doc-123",
                chunk_index=1,
                content="Second chunk text for indexing",
                token_count=6,
            ),
        ]
        mock_chunk_repo.find_by_document.return_value = chunks

        event_data = {
            "document_id": "doc-123",
            "tenant_id": "org-456",
            "knowledge_base_id": "kb-1",
            "job_id": "job-1",
            "correlation_id": "corr-1",
        }

        indexed_count = await processor.process_chunks(event_data)
        assert indexed_count == 2

        # Verify status transitions
        mock_doc_repo.update_status.assert_any_await(
            "doc-123", "org-456", DocumentStatus.EMBEDDING
        )
        mock_doc_repo.update_status.assert_any_await(
            doc_id="doc-123",
            org_id="org-456",
            status=DocumentStatus.INDEXED,
            total_chunks=2,
        )

        # Verify Qdrant indexing called
        mock_indexing_service.ensure_collection.assert_awaited_once_with("kb-1", dimensions=64)
        mock_indexing_service.upsert_chunks.assert_awaited_once()

        # Verify Kafka completion event published
        mock_kafka.publish.assert_awaited_once()
        call_args = mock_kafka.publish.call_args.kwargs
        assert call_args["topic"] == KafkaTopic.DOCUMENT_INDEXING_COMPLETED
        assert call_args["key"] == "doc-123"
        assert call_args["value"]["payload"]["indexed_chunk_count"] == 2

    @pytest.mark.asyncio
    async def test_idempotent_skip_when_already_indexed(
        self,
        processor: EmbeddingProcessor,
        mock_doc_repo: MagicMock,
        mock_indexing_service: MagicMock,
        mock_kafka: MagicMock,
    ) -> None:
        doc = Document(
            id="doc-123",
            org_id="org-456",
            kb_id="kb-1",
            filename="test.pdf",
            file_type=FileType.PDF,
            file_size_bytes=1000,
            content_checksum="chk123",
            s3_storage_key="s3/key",
            uploaded_by_user_id="user-1",
            processing_status=DocumentStatus.INDEXED,
            total_chunks=5,
        )
        mock_doc_repo.find_by_id_and_org.return_value = doc

        event_data = {
            "document_id": "doc-123",
            "tenant_id": "org-456",
            "knowledge_base_id": "kb-1",
        }

        result = await processor.process_chunks(event_data)
        assert result == 5
        mock_indexing_service.upsert_chunks.assert_not_awaited()
        mock_kafka.publish.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_missing_document_raises_error(
        self,
        processor: EmbeddingProcessor,
        mock_doc_repo: MagicMock,
    ) -> None:
        mock_doc_repo.find_by_id_and_org.return_value = None

        event_data = {
            "document_id": "doc-missing",
            "tenant_id": "org-1",
            "knowledge_base_id": "kb-1",
        }

        with pytest.raises(EKIPException, match="Document 'doc-missing' not found"):
            await processor.process_chunks(event_data)

    @pytest.mark.asyncio
    async def test_pipeline_failure_publishes_failure_event(
        self,
        processor: EmbeddingProcessor,
        mock_doc_repo: MagicMock,
        mock_job_repo: MagicMock,
        mock_chunk_repo: MagicMock,
        mock_indexing_service: MagicMock,
        mock_kafka: MagicMock,
    ) -> None:
        doc = Document(
            id="doc-err",
            org_id="org-1",
            kb_id="kb-1",
            filename="err.pdf",
            file_type=FileType.PDF,
            file_size_bytes=100,
            content_checksum="chk",
            s3_storage_key="s3/key",
            uploaded_by_user_id="user-1",
            processing_status=DocumentStatus.CHUNKED,
        )
        mock_doc_repo.find_by_id_and_org.return_value = doc
        mock_job_repo.find_by_id.return_value = None
        mock_job_repo.find_latest_by_doc.return_value = None
        mock_chunk_repo.find_by_document.return_value = [
            Chunk(
                id="c-1",
                org_id="org-1",
                kb_id="kb-1",
                doc_id="doc-err",
                chunk_index=0,
                content="test",
                token_count=1,
            )
        ]
        mock_indexing_service.upsert_chunks.side_effect = RuntimeError("Qdrant connection refused")

        event_data = {
            "document_id": "doc-err",
            "tenant_id": "org-1",
            "knowledge_base_id": "kb-1",
        }

        with pytest.raises(RuntimeError, match="Qdrant connection refused"):
            await processor.process_chunks(event_data)

        # Verify document status updated to FAILED
        mock_doc_repo.update_status.assert_any_await(
            doc_id="doc-err",
            org_id="org-1",
            status=DocumentStatus.FAILED,
            error_message="Qdrant connection refused",
        )

        # Verify failure event published to Kafka
        mock_kafka.publish.assert_awaited_once()
        call_args = mock_kafka.publish.call_args.kwargs
        assert call_args["topic"] == KafkaTopic.DOCUMENT_PROCESSING_FAILED
        assert call_args["key"] == "doc-err"
