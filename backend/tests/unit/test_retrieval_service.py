"""
Unit tests for RetrievalService orchestration.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
import pytest

from app.core.constants import RetrievalStrategy as RetrievalStrategyEnum
from app.core.exceptions import NotFoundError
from app.modules.retrieval.interface import ScoredChunk
from app.modules.retrieval.service import RetrievalService
from app.shared.models.knowledge_base import KnowledgeBase, RetrievalConfig


class TestRetrievalService:
    @pytest.fixture
    def mock_kb_repo(self) -> MagicMock:
        repo = MagicMock()
        repo.find_by_id_and_org = AsyncMock()
        return repo

    @pytest.fixture
    def mock_dense(self) -> MagicMock:
        strategy = MagicMock()
        strategy.retrieve = AsyncMock(return_value=[])
        return strategy

    @pytest.fixture
    def mock_sparse(self) -> MagicMock:
        strategy = MagicMock()
        strategy.retrieve = AsyncMock(return_value=[])
        return strategy

    @pytest.fixture
    def mock_hybrid(self) -> MagicMock:
        strategy = MagicMock()
        strategy.retrieve = AsyncMock(return_value=[])
        return strategy

    @pytest.fixture
    def service(
        self,
        mock_kb_repo: MagicMock,
        mock_dense: MagicMock,
        mock_sparse: MagicMock,
        mock_hybrid: MagicMock,
    ) -> RetrievalService:
        return RetrievalService(
            kb_repo=mock_kb_repo,
            dense_strategy=mock_dense,
            sparse_strategy=mock_sparse,
            hybrid_strategy=mock_hybrid,
        )

    @pytest.mark.asyncio
    async def test_kb_not_found_raises_error(
        self, service: RetrievalService, mock_kb_repo: MagicMock
    ) -> None:
        mock_kb_repo.find_by_id_and_org.return_value = None
        with pytest.raises(NotFoundError, match="Knowledge Base"):
            await service.retrieve(org_id="org-1", kb_id="missing-kb", query="query")

    @pytest.mark.asyncio
    async def test_uses_kb_config_defaults_and_dispatches_hybrid(
        self,
        service: RetrievalService,
        mock_kb_repo: MagicMock,
        mock_hybrid: MagicMock,
    ) -> None:
        kb = KnowledgeBase(
            id="kb-1",
            org_id="org-1",
            name="Test KB",
            retrieval_config=RetrievalConfig(
                strategy=RetrievalStrategyEnum.HYBRID,
                top_k=7,
                score_threshold=0.65,
                hybrid_dense_weight=0.8,
                hybrid_sparse_weight=0.2,
                rerank_enabled=False,
            ),
        )
        mock_kb_repo.find_by_id_and_org.return_value = kb

        expected_chunk = ScoredChunk(
            chunk_id="c1",
            doc_id="d1",
            kb_id="kb-1",
            org_id="org-1",
            content="Text",
            score=0.9,
            chunk_index=0,
        )
        mock_hybrid.retrieve.return_value = [expected_chunk]

        results = await service.retrieve(org_id="org-1", kb_id="kb-1", query="hello")

        assert len(results) == 1
        assert results[0].chunk_id == "c1"

        # Verify dispatched request used KB defaults
        mock_hybrid.retrieve.assert_awaited_once()
        req = mock_hybrid.retrieve.call_args[0][0]
        assert req.top_k == 7
        assert req.similarity_threshold == 0.65
        assert req.dense_weight == 0.8
        assert req.sparse_weight == 0.2

    @pytest.mark.asyncio
    async def test_explicit_strategy_override(
        self,
        service: RetrievalService,
        mock_kb_repo: MagicMock,
        mock_dense: MagicMock,
        mock_hybrid: MagicMock,
    ) -> None:
        kb = KnowledgeBase(
            id="kb-1",
            org_id="org-1",
            name="Test KB",
            retrieval_config=RetrievalConfig(strategy=RetrievalStrategyEnum.HYBRID),
        )
        mock_kb_repo.find_by_id_and_org.return_value = kb

        await service.retrieve(
            org_id="org-1",
            kb_id="kb-1",
            query="test",
            strategy="dense",
        )

        mock_dense.retrieve.assert_awaited_once()
        mock_hybrid.retrieve.assert_not_awaited()
