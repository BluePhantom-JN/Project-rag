"""
Unit tests for Reciprocal Rank Fusion (RRF) algorithm.
"""

from __future__ import annotations

import pytest

from app.modules.retrieval.interface import ScoredChunk
from app.modules.retrieval.rrf import reciprocal_rank_fusion


def make_chunk(chunk_id: str, score: float = 1.0, dense: float | None = None, sparse: float | None = None) -> ScoredChunk:
    return ScoredChunk(
        chunk_id=chunk_id,
        doc_id="doc-1",
        kb_id="kb-1",
        org_id="org-1",
        content=f"Content for {chunk_id}",
        score=score,
        dense_score=dense,
        sparse_score=sparse,
        chunk_index=0,
    )


class TestReciprocalRankFusion:
    def test_empty_lists_return_empty(self) -> None:
        result = reciprocal_rank_fusion([])
        assert result == []

    def test_single_list_preserves_ordering(self) -> None:
        c1 = make_chunk("c1", dense=0.95)
        c2 = make_chunk("c2", dense=0.85)
        c3 = make_chunk("c3", dense=0.75)

        ranked = [( [c1, c2, c3], 1.0 )]
        result = reciprocal_rank_fusion(ranked, k=60, top_k=10)

        assert len(result) == 3
        assert [r.chunk_id for r in result] == ["c1", "c2", "c3"]
        # Rank 1 RRF score: 1.0 / (60 + 1) = 1/61
        assert pytest.approx(result[0].score, 0.0001) == 1.0 / 61.0
        assert pytest.approx(result[1].score, 0.0001) == 1.0 / 62.0

    def test_intersection_boosts_shared_chunk(self) -> None:
        # Dense ranks: c1, c2, c3
        dense = [make_chunk("c1", dense=0.9), make_chunk("c2", dense=0.8), make_chunk("c3", dense=0.7)]
        # Sparse ranks: c3, c4, c1 (c3 is #1 in sparse, #3 in dense; c1 is #1 in dense, #3 in sparse)
        sparse = [make_chunk("c3", sparse=15.0), make_chunk("c4", sparse=12.0), make_chunk("c1", sparse=10.0)]

        result = reciprocal_rank_fusion([(dense, 1.0), (sparse, 1.0)], k=60, top_k=10)

        # Both c1 and c3 appear in both lists (ranks 1 and 3): score = (1/61) + (1/63) ~ 0.01639 + 0.01587 = 0.03226
        # c2 appears only in dense rank 2: 1/62 ~ 0.01613
        # c4 appears only in sparse rank 2: 1/62 ~ 0.01613
        top_ids = [r.chunk_id for r in result[:2]]
        assert "c1" in top_ids
        assert "c3" in top_ids
        # c1 and c3 must be ahead of c2 and c4
        assert result[2].chunk_id in ["c2", "c4"]

    def test_differential_weights(self) -> None:
        dense = [make_chunk("c1", dense=0.9)]
        sparse = [make_chunk("c2", sparse=10.0)]

        # Dense heavily weighted (2.0 vs 0.5)
        result = reciprocal_rank_fusion([(dense, 2.0), (sparse, 0.5)], k=60)
        assert result[0].chunk_id == "c1"
        assert result[1].chunk_id == "c2"

    def test_respects_top_k(self) -> None:
        chunks = [make_chunk(f"c{i}") for i in range(20)]
        result = reciprocal_rank_fusion([(chunks, 1.0)], top_k=5)
        assert len(result) == 5
