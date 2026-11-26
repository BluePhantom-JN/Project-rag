"""
Reranking Interfaces & Contracts.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from app.modules.retrieval.interface import ScoredChunk


class Reranker(ABC):
    """
    Abstract interface for cross-encoder / second-stage rerankers.
    Refines candidate chunk ordering by evaluating query-document relevance jointly.
    """

    @abstractmethod
    async def rerank(
        self,
        query: str,
        chunks: list[ScoredChunk],
        top_k: int | None = None,
    ) -> list[ScoredChunk]:
        """
        Rerank a list of candidate ScoredChunks for a query.

        Parameters
        ----------
        query: User search query.
        chunks: Candidate chunks retrieved from first-stage retrieval.
        top_k: Optional limit on the number of reranked candidates to return.

        Returns
        -------
        list[ScoredChunk] reordered with updated rerank_score values.
        """
        ...
