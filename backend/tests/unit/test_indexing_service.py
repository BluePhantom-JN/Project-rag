"""
Unit tests for Qdrant Indexing Service.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
import pytest
from qdrant_client import models

from app.modules.embeddings.interface import SparseVector
from app.modules.indexing.service import QdrantIndexingService
from app.shared.models.document import Chunk


class TestQdrantIndexingService:
    @pytest.fixture
    def mock_qdrant_wrapper(self) -> MagicMock:
        wrapper = MagicMock()
        wrapper.client = MagicMock()
        wrapper.client.create_collection = AsyncMock()
        wrapper.client.create_payload_index = AsyncMock()
        wrapper.client.upsert = AsyncMock()
        wrapper.client.delete = AsyncMock()
        wrapper.client.delete_collection = AsyncMock()
        wrapper.collection_exists = AsyncMock(return_value=False)
        return wrapper

    def test_collection_naming_convention(self, mock_qdrant_wrapper: MagicMock) -> None:
        service = QdrantIndexingService(mock_qdrant_wrapper)
        name = service.get_collection_name("kb-finance-123")
        assert name == "kb_kb-finance-123"

    @pytest.mark.asyncio
    async def test_ensure_collection_creates_when_missing(
        self, mock_qdrant_wrapper: MagicMock
    ) -> None:
        mock_qdrant_wrapper.collection_exists.return_value = False
        service = QdrantIndexingService(mock_qdrant_wrapper)

        col_name = await service.ensure_collection("kb-1", dimensions=768)
        assert col_name == "kb_kb-1"

        mock_qdrant_wrapper.client.create_collection.assert_awaited_once()
        # Verify payload index creation for tenant and document filtering
        assert mock_qdrant_wrapper.client.create_payload_index.await_count == 3

    @pytest.mark.asyncio
    async def test_ensure_collection_skips_when_exists(
        self, mock_qdrant_wrapper: MagicMock
    ) -> None:
        mock_qdrant_wrapper.collection_exists.return_value = True
        service = QdrantIndexingService(mock_qdrant_wrapper)

        col_name = await service.ensure_collection("kb-1", dimensions=768)
        assert col_name == "kb_kb-1"
        mock_qdrant_wrapper.client.create_collection.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_upsert_chunks_success(self, mock_qdrant_wrapper: MagicMock) -> None:
        mock_qdrant_wrapper.collection_exists.return_value = True
        service = QdrantIndexingService(mock_qdrant_wrapper)

        chunks = [
            Chunk(
                id="chunk-uuid-1",
                org_id="org-1",
                kb_id="kb-1",
                doc_id="doc-1",
                chunk_index=0,
                content="First chunk content",
                token_count=10,
            ),
            Chunk(
                id="chunk-uuid-2",
                org_id="org-1",
                kb_id="kb-1",
                doc_id="doc-1",
                chunk_index=1,
                content="Second chunk content",
                token_count=12,
            ),
        ]
        dense_vectors = [[0.1, 0.2], [0.3, 0.4]]
        sparse_vectors = [
            SparseVector(indices=[1, 2], values=[1.0, 0.5]),
            SparseVector(indices=[3, 4], values=[0.8, 1.2]),
        ]

        count = await service.upsert_chunks("kb-1", chunks, dense_vectors, sparse_vectors)
        assert count == 2

        mock_qdrant_wrapper.client.upsert.assert_awaited_once()
        call_kwargs = mock_qdrant_wrapper.client.upsert.call_args.kwargs
        assert call_kwargs["collection_name"] == "kb_kb-1"
        points = call_kwargs["points"]
        assert len(points) == 2
        assert points[0].id == "chunk-uuid-1"
        assert points[0].vector["dense"] == [0.1, 0.2]
        assert points[0].payload["org_id"] == "org-1"
        assert points[0].payload["content"] == "First chunk content"

    @pytest.mark.asyncio
    async def test_upsert_chunks_mismatch_raises_error(
        self, mock_qdrant_wrapper: MagicMock
    ) -> None:
        service = QdrantIndexingService(mock_qdrant_wrapper)
        chunks = [
            Chunk(
                id="c1",
                org_id="o1",
                kb_id="k1",
                doc_id="d1",
                chunk_index=0,
                content="test",
                token_count=5,
            )
        ]
        with pytest.raises(ValueError, match="Count mismatch"):
            await service.upsert_chunks("k1", chunks, [[0.1]], [])

    @pytest.mark.asyncio
    async def test_delete_document_points_tenant_isolation(
        self, mock_qdrant_wrapper: MagicMock
    ) -> None:
        mock_qdrant_wrapper.collection_exists.return_value = True
        service = QdrantIndexingService(mock_qdrant_wrapper)

        await service.delete_document_points(kb_id="kb-1", doc_id="doc-99", org_id="org-88")

        mock_qdrant_wrapper.client.delete.assert_awaited_once()
        call_kwargs = mock_qdrant_wrapper.client.delete.call_args.kwargs
        selector = call_kwargs["points_selector"]
        filter_conditions = selector.filter.must
        # Must contain conditions for BOTH doc_id and org_id
        keys = [cond.key for cond in filter_conditions]
        assert "doc_id" in keys
        assert "org_id" in keys

    @pytest.mark.asyncio
    async def test_delete_kb_collection(self, mock_qdrant_wrapper: MagicMock) -> None:
        mock_qdrant_wrapper.collection_exists.return_value = True
        service = QdrantIndexingService(mock_qdrant_wrapper)

        deleted = await service.delete_kb_collection("kb-to-remove")
        assert deleted is True
        mock_qdrant_wrapper.client.delete_collection.assert_awaited_once_with(
            collection_name="kb_kb-to-remove"
        )
