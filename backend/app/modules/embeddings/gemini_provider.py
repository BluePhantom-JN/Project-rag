"""
Google Gemini Embedding Provider.
Uses the official Google GenAI SDK (google-genai) to generate dense embeddings.
"""

from __future__ import annotations

import asyncio
from typing import Any

from google import genai
from google.genai import types
import structlog

from app.core.config import settings
from app.core.exceptions import ServiceUnavailableError
from app.modules.embeddings.interface import EmbeddingProvider

logger = structlog.get_logger(__name__)


class GeminiEmbeddingProvider(EmbeddingProvider):
    """
    Dense embedding provider powered by Google Gemini (e.g. text-embedding-004).

    Features:
    - Asynchronous batch processing using google-genai SDK client.aio.models.embed_content.
    - Automatic text chunking into batches bounded by `batch_size`.
    - Concurrency-limited parallel execution using asyncio.Semaphore.
    - Exponential backoff retry logic for transient API/rate-limit errors.
    - Task-specific embedding modes: RETRIEVAL_DOCUMENT for chunks, RETRIEVAL_QUERY for search queries.
    """

    def __init__(
        self,
        api_key: str | None = None,
        model_name: str | None = None,
        dimensions: int | None = None,
        batch_size: int | None = None,
        max_concurrency: int | None = None,
    ) -> None:
        self._key = api_key or settings.gemini_api_key
        self._model = model_name or settings.default_embedding_model
        self._dim = dimensions or settings.default_embedding_dimensions
        self._batch_size = batch_size or settings.embedding_batch_size
        self._max_concurrency = max_concurrency or settings.embedding_max_concurrency
        self._client = genai.Client(api_key=self._key)

    @property
    def dimension(self) -> int:
        return self._dim

    @property
    def model_name(self) -> str:
        return self._model

    async def _embed_batch_with_retry(
        self,
        texts: list[str],
        task_type: str = "RETRIEVAL_DOCUMENT",
        max_retries: int = 3,
        base_delay: float = 1.0,
    ) -> list[list[float]]:
        """Call Gemini embed_content for a single batch with exponential backoff retry."""
        config = types.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=self._dim if self._dim != 768 else None,
        )

        for attempt in range(1, max_retries + 1):
            try:
                response = await self._client.aio.models.embed_content(
                    model=self._model,
                    contents=texts,
                    config=config,
                )
                if not response.embeddings:
                    raise ServiceUnavailableError("Gemini", "No embeddings returned from Gemini API")

                return [emb.values for emb in response.embeddings]

            except Exception as exc:
                is_last_attempt = attempt == max_retries
                logger.warning(
                    "gemini_embedding_failed",
                    attempt=attempt,
                    max_retries=max_retries,
                    error=str(exc),
                    batch_len=len(texts),
                )
                if is_last_attempt:
                    logger.error("gemini_embedding_retries_exhausted", error=str(exc))
                    raise ServiceUnavailableError(
                        service="Gemini",
                        message=f"Failed to generate embeddings after {max_retries} attempts: {exc}",
                    ) from exc
                await asyncio.sleep(base_delay * (2 ** (attempt - 1)))

        return []

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate dense embeddings for a list of document chunk texts."""
        if not texts:
            return []

        # Split into batches of self._batch_size
        batches = [
            texts[i : i + self._batch_size]
            for i in range(0, len(texts), self._batch_size)
        ]

        semaphore = asyncio.Semaphore(self._max_concurrency)

        async def _bounded_embed(batch: list[str]) -> list[list[float]]:
            async with semaphore:
                return await self._embed_batch_with_retry(
                    batch, task_type="RETRIEVAL_DOCUMENT"
                )

        results = await asyncio.gather(*[_bounded_embed(b) for b in batches])

        # Flatten list of lists
        all_embeddings: list[list[float]] = []
        for batch_embeddings in results:
            all_embeddings.extend(batch_embeddings)

        return all_embeddings

    async def embed_query(self, query: str) -> list[float]:
        """Generate dense embedding for a single user search query."""
        results = await self._embed_batch_with_retry(
            [query], task_type="RETRIEVAL_QUERY"
        )
        if not results:
            raise ServiceUnavailableError("Gemini", "Empty query embedding response")
        return results[0]
