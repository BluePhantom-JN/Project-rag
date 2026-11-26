"""
Factory for creating Chunker instances.
"""

from __future__ import annotations

from app.core.constants import ChunkingStrategy
from app.core.exceptions import EKIPException
from app.modules.chunking.fixed_chunker import FixedChunker
from app.modules.chunking.interface import Chunker
from app.modules.chunking.recursive_chunker import RecursiveChunker


class ChunkerFactory:
    """Selects and instantiates the appropriate chunker strategy."""

    @staticmethod
    def get_chunker(strategy: ChunkingStrategy | str) -> Chunker:
        if isinstance(strategy, str):
            try:
                strategy = ChunkingStrategy(strategy.lower())
            except ValueError:
                raise EKIPException(f"Unsupported chunking strategy: {strategy}")

        if strategy == ChunkingStrategy.FIXED or strategy == ChunkingStrategy.OVERLAPPING:
            return FixedChunker()
        elif strategy == ChunkingStrategy.RECURSIVE:
            return RecursiveChunker()
        else:
            raise EKIPException(f"No chunker implemented for strategy: {strategy}")
