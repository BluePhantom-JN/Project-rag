"""
Unit tests for Self-RAG Grader and Corrective RAG (CRAG) pipeline.
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from app.modules.agents.crag import CRAGPipeline
from app.modules.agents.grader import RetrievalGrader
from app.modules.agents.schemas import RelevanceGrade
from app.modules.retrieval.interface import ScoredChunk


def make_chunk(chunk_id: str, content: str, score: float = 0.85) -> ScoredChunk:
    return ScoredChunk(
        chunk_id=chunk_id,
        doc_id="doc-123",
        kb_id="kb-123",
        org_id="org-123",
        content=content,
        score=score,
        dense_score=score,
        sparse_score=score,
        metadata={"filename": "handbook.pdf"}
    )


@pytest.fixture
def grader():
    return RetrievalGrader()


@pytest.fixture
def crag_pipeline(grader):
    return CRAGPipeline(grader=grader)


@pytest.mark.asyncio
async def test_grader_llm_relevant(grader):
    mock_res = MagicMock()
    mock_res.text = json.dumps({
        "grade": "relevant",
        "relevance_score": 0.95,
        "reasoning": "Directly explains the authentication workflow."
    })

    with patch.object(grader.client.aio.models, "generate_content", new_callable=AsyncMock) as mock_gen:
        mock_gen.return_value = mock_res
        chunk = make_chunk("c1", "JWT authentication tokens are refreshed using rotating refresh tokens.")
        gc = await grader.grade_chunk("How are auth tokens refreshed?", chunk)

        assert gc.grade == RelevanceGrade.RELEVANT
        assert gc.relevance_score == 0.95
        assert "authentication" in gc.reasoning


@pytest.mark.asyncio
async def test_grader_heuristic_fallback(grader):
    with patch.object(grader.client.aio.models, "generate_content", side_effect=Exception("Timeout")):
        chunk = make_chunk("c2", "FastAPI dependency injection provides clean decoupling of services.")
        gc = await grader.grade_chunk("How does FastAPI dependency injection work?", chunk)

        assert gc.grade == RelevanceGrade.RELEVANT
        assert gc.relevance_score > 0.5


@pytest.mark.asyncio
async def test_grader_filter_relevant():
    c1 = make_chunk("c1", "relevant chunk")
    c2 = make_chunk("c2", "irrelevant chunk")

    from app.modules.agents.schemas import GradedChunk
    gc1 = GradedChunk(chunk=c1, grade=RelevanceGrade.RELEVANT, relevance_score=0.9)
    gc2 = GradedChunk(chunk=c2, grade=RelevanceGrade.IRRELEVANT, relevance_score=0.1)

    filtered = RetrievalGrader.filter_relevant([gc1, gc2])
    assert len(filtered) == 1
    assert filtered[0].chunk_id == "c1"


@pytest.mark.asyncio
async def test_crag_high_confidence_path(crag_pipeline):
    c1 = make_chunk("c1", "Database replication uses multi-primary clusters.")
    c2 = make_chunk("c2", "Cluster nodes communicate via gossip protocol.")

    with patch.object(crag_pipeline.grader, "grade_chunks") as mock_grade:
        from app.modules.agents.schemas import GradedChunk
        mock_grade.return_value = [
            GradedChunk(chunk=c1, grade=RelevanceGrade.RELEVANT, relevance_score=0.9),
            GradedChunk(chunk=c2, grade=RelevanceGrade.RELEVANT, relevance_score=0.85),
        ]

        result = await crag_pipeline.evaluate_and_correct("How does clustering work?", [c1, c2])
        assert result.relevance_ratio == 1.0
        assert not result.query_transformed
        assert len(result.filtered_chunks) == 2
        assert result.fallback_message is None


@pytest.mark.asyncio
async def test_crag_low_confidence_triggers_fallback_when_no_match(crag_pipeline):
    c1 = make_chunk("c1", "Cafeteria lunch menu for Friday.")

    with patch.object(crag_pipeline.grader, "grade_chunks") as mock_grade, \
         patch.object(crag_pipeline, "generate_alternative_queries", return_value=["kubernetes architecture"]):
        from app.modules.agents.schemas import GradedChunk
        mock_grade.return_value = [
            GradedChunk(chunk=c1, grade=RelevanceGrade.IRRELEVANT, relevance_score=0.1),
        ]

        result = await crag_pipeline.evaluate_and_correct(
            query="Kubernetes pod lifecycle",
            initial_chunks=[c1],
            retrieval_service=None
        )

        assert result.query_transformed
        assert len(result.filtered_chunks) == 0
        assert result.fallback_message is not None
        assert "verified factual information" in result.fallback_message
