"""
Unit tests for Dense, Sparse, and Hybrid Retrieval Strategies.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
import pytest
from qdrant_client import models

from app.modules.embeddings.interface import SparseVector
from app.modules.retrieval.dense_retrieval import DenseRetrievalStrategy
from app.modules.retrieval.hybrid_retrieval import HybridRetrievalStrategy
from app.modules.retrieval.interface import RetrievalRequest, ScoredChunk
from app.modules.retrieval.sparse_retrieval import SparseRetrievalStrategy


class TestDenseRetrievalStrategy:
    @pytest.fixture
    def mock_embeddings(self) -> MagicMock:
        provider = MagicMock()
        provider.embed_query = AsyncMock(return_value=[0.1, 0.2, 0.3])
        return provider

    @pytest.fixture
    def mock_qdrant_wrapper(self) -> MagicMock:
        wrapper = MagicMock()
        wrapper.client = MagicMock()
        wrapper.client.search = AsyncMock()
        wrapper.collection_exists = AsyncMock(return_value=True)
        return wrapper

    @pytest.mark.asyncio
    async def test_retrieve_missing_collection_returns_empty(
        self, mock_embeddings: MagicMock, mock_qdrant_wrapper: MagicMock
    ) -> None:
        mock_qdrant_wrapper.collection_exists.return_value = False
        strategy = DenseRetrievalStrategy(mock_embeddings, mock_qdrant_wrapper)

        req = RetrievalRequest(query="test", kb_id="missing", org_id="org-1")
        results = await strategy.retrieve(req)
        assert results == []

    @pytest.mark.asyncio
    async def test_retrieve_dense_success(
        self, mock_embeddings: MagicMock, mock_qdrant_wrapper: MagicMock
    ) -> None:
        mock_point = MagicMock()
        mock_point.id = "p-1"
        mock_point.score = 0.88
        mock_point.payload = {
            "doc_id": "doc-1",
            "kb_id": "kb-1",
            "org_id": "org-1",
            "content": "Dense passage content",
            "chunk_index": 0,
            "page_number": 2,
            "token_count": 50,
            "metadata": {},
        }
        mock_qdrant_wrapper.client.search.return_value = [mock_point]

        strategy = DenseRetrievalStrategy(mock_embeddings, mock_qdrant_wrapper)
        req = RetrievalRequest(
            query="machine learning",
            kb_id="kb-1",
            org_id="org-1",
            top_k=5,
            similarity_threshold=0.7,
            doc_ids=["doc-1"],
        )

        results = await strategy.retrieve(req)
        assert len(results) == 1
        assert results[0].chunk_id == "p-1"
        assert results[0].score == 0.88
        assert results[0].dense_score == 0.88
        assert results[0].content == "Dense passage content"

        # Verify Qdrant search arguments
        call_kwargs = mock_qdrant_wrapper.client.search.call_args.kwargs
        assert call_kwargs["collection_name"] == "kb_kb-1"
        assert call_kwargs["limit"] == 5
        assert call_kwargs["score_threshold"] == 0.7

        # Verify filter includes org_id, kb_id, and doc_id
        must_filters = call_kwargs["query_filter"].must
        filter_keys = [f.key for f in must_filters]
        assert "org_id" in filter_keys
        assert "kb_id" in filter_keys
        assert "doc_id" in filter_keys


class TestSparseRetrievalStrategy:
    @pytest.fixture
    def mock_sparse_provider(self) -> MagicMock:
        provider = MagicMock()
        provider.compute_sparse_vector = MagicMock(
            return_value=SparseVector(indices=[10, 20], values=[1.5, 2.0])
        )
        return provider

    @pytest.fixture
    def mock_qdrant_wrapper(self) -> MagicMock:
        wrapper = MagicMock()
        wrapper.client = MagicMock()
        wrapper.client.search = AsyncMock()
        wrapper.collection_exists = AsyncMock(return_value=True)
        return wrapper

    @pytest.mark.asyncio
    async def test_sparse_empty_vector_returns_empty(
        self, mock_sparse_provider: MagicMock, mock_qdrant_wrapper: MagicMock
    ) -> None:
        mock_sparse_provider.compute_sparse_vector.return_value = SparseVector(indices=[], values=[])
        strategy = SparseRetrievalStrategy(mock_sparse_provider, mock_qdrant_wrapper)

        req = RetrievalRequest(query="", kb_id="kb-1", org_id="org-1")
        results = await strategy.retrieve(req)
        assert results == []

    @pytest.mark.asyncio
    async def test_sparse_retrieve_success(
        self, mock_sparse_provider: MagicMock, mock_qdrant_wrapper: MagicMock
    ) -> None:
        mock_point = MagicMock()
        mock_point.id = "sparse-1"
        mock_point.score = 14.5
        mock_point.payload = {
            "doc_id": "doc-2",
            "kb_id": "kb-1",
            "org_id": "org-1",
            "content": "Lexical BM25 passage",
            "chunk_index": 1,
            "page_number": None,
            "token_count": 30,
            "metadata": {},
        }
        mock_qdrant_wrapper.client.search.return_value = [mock_point]

        strategy = SparseRetrievalStrategy(mock_sparse_provider, mock_qdrant_wrapper)
        req = RetrievalRequest(query="lexical keyword", kb_id="kb-1", org_id="org-1", top_k=5)

        results = await strategy.retrieve(req)
        assert len(results) == 1
        assert results[0].chunk_id == "sparse-1"
        assert results[0].sparse_score == 14.5
        assert results[0].dense_score is None


class TestHybridRetrievalStrategy:
    @pytest.mark.asyncio
    async def test_hybrid_merges_dense_and_sparse(self) -> None:
        mock_dense = MagicMock()
        c1 = ScoredChunk(
            chunk_id="c1",
            doc_id="d1",
            kb_id="k1",
            org_id="o1",
            content="Dense text",
            score=0.9,
            dense_score=0.9,
            chunk_index=0,
        )
        mock_dense.retrieve = AsyncMock(return_value=[c1])

        mock_sparse = MagicMock()
        c2 = ScoredChunk(
            chunk_id="c2",
            doc_id="d2",
            kb_id="k1",
            org_id="o1",
            content="Sparse text",
            score=12.0,
            sparse_score=12.0,
            chunk_index=1,
        )
        mock_sparse.retrieve = AsyncMock(return_value=[c2])

        strategy = HybridRetrievalStrategy(mock_dense, mock_sparse, rrf_k=60)
        req = RetrievalRequest(query="hybrid query", kb_id="k1", org_id="o1", top_k=5)

        fused = await strategy.retrieve(req)
        assert len(fused) == 2
        fused_ids = [c.chunk_id for c in fused]
        assert "c1" in fused_ids
        assert "c2" in fused_ids
