"""
Reciprocal Rank Fusion (RRF) implementation for Hybrid Search.

THEORY: Why Reciprocal Rank Fusion?
===================================
In hybrid retrieval, we retrieve candidates from two fundamentally different
scoring distributions:
  1. Dense semantic search: Cosine similarity in range [-1.0, 1.0]
  2. Sparse lexical search: BM25 scores in unbounded range [0.0, +inf)

Directly combining these raw scores (e.g., score = 0.7 * dense + 0.3 * sparse)
leads to severe score distribution distortion — a high BM25 score of 25.0 would
completely overwhelm a dense cosine score of 0.85, even when the dense match is
semantically superior.

RRF solves this by operating solely on ordinal ranks:
    RRF_score(d) = sum_{m in Models} [ weight_m * (1.0 / (k + rank_m(d))) ]

Where:
  - rank_m(d) is the 1-based rank position of chunk d in list m (1, 2, 3...)
  - k is the rank-smoothing parameter (standard Cormack default: 60)
  - weight_m is the importance multiplier for system m (default: 1.0)

Benefits:
  - Scale-invariant: no normalization or calibrating required.
  - Outlier-resistant: an extreme raw score does not skew results.
  - Intersection reward: chunks appearing high in both lists receive additive scores.
"""

from __future__ import annotations

from typing import Sequence
from app.modules.retrieval.interface import ScoredChunk


def reciprocal_rank_fusion(
    ranked_lists: Sequence[tuple[list[ScoredChunk], float]],
    k: int = 60,
    top_k: int = 10,
) -> list[ScoredChunk]:
    """
    Merge multiple ranked lists of ScoredChunks using weighted Reciprocal Rank Fusion.

    Parameters
    ----------
    ranked_lists: Sequence of (chunks, weight) tuples.
                  e.g. [(dense_chunks, 1.0), (sparse_chunks, 0.8)]
    k: Smoothing constant to penalize low-ranked documents (default 60).
    top_k: Maximum number of merged results to return.

    Returns
    -------
    list[ScoredChunk] sorted by descending fused RRF score.
    """
    # Map chunk_id -> { "chunk": ScoredChunk, "rrf_score": float, "dense_score": float | None, "sparse_score": float | None }
    fused_map: dict[str, dict] = {}

    for chunks, weight in ranked_lists:
        if weight <= 0.0:
            continue

        for rank_zero_based, chunk in enumerate(chunks):
            rank = rank_zero_based + 1  # 1-based rank
            rrf_contribution = weight * (1.0 / (k + rank))

            if chunk.chunk_id not in fused_map:
                fused_map[chunk.chunk_id] = {
                    "chunk": chunk,
                    "rrf_score": 0.0,
                    "dense_score": chunk.dense_score,
                    "sparse_score": chunk.sparse_score,
                }

            entry = fused_map[chunk.chunk_id]
            entry["rrf_score"] += rrf_contribution

            if chunk.dense_score is not None:
                entry["dense_score"] = chunk.dense_score
            if chunk.sparse_score is not None:
                entry["sparse_score"] = chunk.sparse_score

    # Sort items by descending RRF score
    sorted_entries = sorted(
        fused_map.values(),
        key=lambda item: item["rrf_score"],
        reverse=True,
    )

    # Reconstruct ScoredChunk instances with fused scores
    results: list[ScoredChunk] = []
    for entry in sorted_entries[:top_k]:
        original: ScoredChunk = entry["chunk"]
        fused_chunk = ScoredChunk(
            chunk_id=original.chunk_id,
            doc_id=original.doc_id,
            kb_id=original.kb_id,
            org_id=original.org_id,
            content=original.content,
            score=round(entry["rrf_score"], 6),
            dense_score=entry["dense_score"],
            sparse_score=entry["sparse_score"],
            chunk_index=original.chunk_index,
            page_number=original.page_number,
            section_heading=original.section_heading,
            token_count=original.token_count,
            metadata=original.metadata,
        )
        results.append(fused_chunk)

    return results
