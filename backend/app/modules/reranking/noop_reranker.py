"""
No-Op Reranker.
Passes through retrieval candidate chunks without modifying scores or ordering.
"""

from __future__ import annotations

from app.modules.reranking.interface import Reranker
from app.modules.retrieval.interface import ScoredChunk


class NoOpReranker(Reranker):
    """Pass-through reranker used when reranking is disabled in knowledge base config."""

    async def rerank(
        self,
        query: str,
        chunks: list[ScoredChunk],
        top_k: int | None = None,
    ) -> list[ScoredChunk]:
        limit = top_k if top_k is not None else len(chunks)
        return chunks[:limit]
