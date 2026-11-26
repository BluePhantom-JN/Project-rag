"""
Unit tests for Cross-Encoder Rerankers (NoOp, Mock, Gemini, Factory).
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from app.modules.reranking.factory import RerankerFactory
from app.modules.reranking.gemini_reranker import GeminiReranker
from app.modules.reranking.mock_reranker import MockReranker
from app.modules.reranking.noop_reranker import NoOpReranker
from app.modules.retrieval.interface import ScoredChunk


def make_chunk(chunk_id: str, content: str, score: float = 0.5) -> ScoredChunk:
    return ScoredChunk(
        chunk_id=chunk_id,
        doc_id="d1",
        kb_id="k1",
        org_id="o1",
        content=content,
        score=score,
        chunk_index=0,
    )


class TestRerankers:
    @pytest.mark.asyncio
    async def test_noop_reranker_preserves_order_and_scores(self) -> None:
        reranker = NoOpReranker()
        chunks = [
            make_chunk("c1", "First", score=0.9),
            make_chunk("c2", "Second", score=0.8),
            make_chunk("c3", "Third", score=0.7),
        ]
        results = await reranker.rerank("any query", chunks, top_k=2)
        assert len(results) == 2
        assert results[0].chunk_id == "c1"
        assert results[1].chunk_id == "c2"

    @pytest.mark.asyncio
    async def test_mock_reranker_reorders_by_query_overlap(self) -> None:
        reranker = MockReranker()
        chunks = [
            make_chunk("c1", "The company's revenue grew by twenty percent in 2024", score=0.5),
            make_chunk("c2", "Employee annual leave and medical sick policy", score=0.6),
            make_chunk("c3", "Financial report on revenue, profit margin, and EBITDA", score=0.4),
        ]
        # Query matching financial content in c3 and c1
        results = await reranker.rerank("revenue profit margin", chunks)
        # c3 has highest keyword overlap ("revenue", "profit", "margin")
        assert results[0].chunk_id == "c3"
        assert results[0].rerank_score is not None
        assert results[0].rerank_score > results[1].rerank_score

    @pytest.mark.asyncio
    async def test_gemini_reranker_success(self) -> None:
        reranker = GeminiReranker(api_key="test-key", model_name="gemini-2.0-flash")

        mock_response = MagicMock()
        mock_response.text = '[{"index": 0, "score": 0.4}, {"index": 1, "score": 0.95}]'

        with patch.object(
            reranker._client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            return_value=mock_response,
        ):
            chunks = [
                make_chunk("c1", "Low relevance content"),
                make_chunk("c2", "High relevance content"),
            ]
            results = await reranker.rerank("test query", chunks)
            assert len(results) == 2
            # c2 should now be first because score was 0.95 vs 0.4
            assert results[0].chunk_id == "c2"
            assert results[0].rerank_score == 0.95
            assert results[1].chunk_id == "c1"
            assert results[1].rerank_score == 0.4

    @pytest.mark.asyncio
    async def test_gemini_reranker_fallback_on_error(self) -> None:
        reranker = GeminiReranker(api_key="test-key")

        with patch.object(
            reranker._client.aio.models,
            "generate_content",
            new_callable=AsyncMock,
            side_effect=RuntimeError("API quota exceeded"),
        ):
            chunks = [
                make_chunk("c1", "Content 1", score=0.9),
                make_chunk("c2", "Content 2", score=0.8),
            ]
            # Should not raise; degrades to returning original list
            results = await reranker.rerank("query", chunks)
            assert len(results) == 2
            assert results[0].chunk_id == "c1"
            assert results[1].chunk_id == "c2"

    def test_factory_returns_expected_types(self) -> None:
        assert isinstance(RerankerFactory.get_reranker(enabled=False), NoOpReranker)
        assert isinstance(RerankerFactory.get_reranker("noop"), NoOpReranker)
        assert isinstance(RerankerFactory.get_reranker("mock"), MockReranker)
        assert isinstance(RerankerFactory.get_reranker("gemini"), GeminiReranker)
