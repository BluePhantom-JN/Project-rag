"""
Reranker Factory.
Resolves cross-encoder rerankers based on strategy and environment.
"""

from __future__ import annotations

from app.core.config import get_settings
from app.modules.reranking.gemini_reranker import GeminiReranker
from app.modules.reranking.interface import Reranker
from app.modules.reranking.mock_reranker import MockReranker
from app.modules.reranking.noop_reranker import NoOpReranker


class RerankerFactory:
    """Factory to instantiate the appropriate reranker."""

    @staticmethod
    def get_reranker(
        reranker_name: str | None = None,
        enabled: bool = True,
    ) -> Reranker:
        if not enabled:
            return NoOpReranker()

        settings = get_settings()
        name = (reranker_name or "").lower()

        if name == "mock" or (settings.is_test and name == "mock"):
            return MockReranker()

        if name == "gemini":
            return GeminiReranker()

        if name == "noop" or name == "none":
            return NoOpReranker()

        # Default for production when enabled is GeminiReranker
        if settings.is_test:
            return MockReranker()

        return GeminiReranker()
