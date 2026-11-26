"""
Mock Reranker for deterministic testing.
Computes relevance score based on query term overlap and length.
"""

from __future__ import annotations

import re
from app.modules.reranking.interface import Reranker
from app.modules.retrieval.interface import ScoredChunk


class MockReranker(Reranker):
    """Deterministic reranker that computes overlap scores without external API calls."""

    async def rerank(
        self,
        query: str,
        chunks: list[ScoredChunk],
        top_k: int | None = None,
    ) -> list[ScoredChunk]:
        if not chunks:
            return []

        query_tokens = set(re.findall(r"\b\w{2,}\b", query.lower()))
        reranked: list[ScoredChunk] = []

        for chunk in chunks:
            chunk_tokens = set(re.findall(r"\b\w{2,}\b", chunk.content.lower()))
            overlap = len(query_tokens & chunk_tokens)
            base_score = chunk.score
            # Synthetic relevance score: normalized overlap blended with base score
            overlap_score = min(overlap / max(len(query_tokens), 1), 1.0)
            calibrated_score = round(0.5 * base_score + 0.5 * overlap_score, 4)

            updated = chunk.model_copy(update={"rerank_score": calibrated_score, "score": calibrated_score})
            reranked.append(updated)

        # Sort descending by rerank_score
        reranked.sort(key=lambda c: c.rerank_score or 0.0, reverse=True)

        limit = top_k if top_k is not None else len(reranked)
        return reranked[:limit]
