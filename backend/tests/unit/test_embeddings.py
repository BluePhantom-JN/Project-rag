"""
Unit tests for Dense Embedding Providers and Factory.
"""

from __future__ import annotations

import math
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from app.core.exceptions import ServiceUnavailableError
from app.modules.embeddings.factory import EmbeddingProviderFactory
from app.modules.embeddings.gemini_provider import GeminiEmbeddingProvider
from app.modules.embeddings.mock_provider import MockEmbeddingProvider


class TestMockEmbeddingProvider:
    def test_properties(self) -> None:
        provider = MockEmbeddingProvider(dimension=768, model_name="mock-test")
        assert provider.dimension == 768
        assert provider.model_name == "mock-test"

    @pytest.mark.asyncio
    async def test_deterministic_vectors(self) -> None:
        provider = MockEmbeddingProvider(dimension=128)
        vec1 = await provider.embed_query("Hello world")
        vec2 = await provider.embed_query("Hello world")
        vec3 = await provider.embed_query("Different text")

        assert len(vec1) == 128
        assert vec1 == vec2
        assert vec1 != vec3

    @pytest.mark.asyncio
    async def test_l2_normalization(self) -> None:
        provider = MockEmbeddingProvider(dimension=768)
        vec = await provider.embed_query("Enterprise Knowledge Intelligence Platform")
        norm = math.sqrt(sum(x * x for x in vec))
        assert pytest.approx(norm, 0.01) == 1.0

    @pytest.mark.asyncio
    async def test_embed_texts_batch(self) -> None:
        provider = MockEmbeddingProvider(dimension=64)
        texts = ["Text 1", "Text 2", "Text 3"]
        embeddings = await provider.embed_texts(texts)

        assert len(embeddings) == 3
        for emb in embeddings:
            assert len(emb) == 64


class TestGeminiEmbeddingProvider:
    @pytest.mark.asyncio
    async def test_embed_empty_texts(self) -> None:
        provider = GeminiEmbeddingProvider(api_key="test-key")
        result = await provider.embed_texts([])
        assert result == []

    @pytest.mark.asyncio
    async def test_embed_query_success(self) -> None:
        provider = GeminiEmbeddingProvider(api_key="test-key", model_name="text-embedding-004")

        mock_embedding = MagicMock(values=[0.1, 0.2, 0.3])
        mock_response = MagicMock(embeddings=[mock_embedding])

        with patch.object(
            provider._client.aio.models,
            "embed_content",
            new_callable=AsyncMock,
            return_value=mock_response,
        ) as mock_embed:
            vector = await provider.embed_query("search query")
            assert vector == [0.1, 0.2, 0.3]
            mock_embed.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_embed_texts_batching(self) -> None:
        provider = GeminiEmbeddingProvider(
            api_key="test-key",
            model_name="text-embedding-004",
            batch_size=2,
            max_concurrency=2,
        )

        # Batch 1 response
        resp1 = MagicMock(embeddings=[MagicMock(values=[0.1, 0.1]), MagicMock(values=[0.2, 0.2])])
        # Batch 2 response
        resp2 = MagicMock(embeddings=[MagicMock(values=[0.3, 0.3])])

        with patch.object(
            provider._client.aio.models,
            "embed_content",
            new_callable=AsyncMock,
            side_effect=[resp1, resp2],
        ) as mock_embed:
            texts = ["chunk1", "chunk2", "chunk3"]
            result = await provider.embed_texts(texts)

            assert len(result) == 3
            assert result[0] == [0.1, 0.1]
            assert result[1] == [0.2, 0.2]
            assert result[2] == [0.3, 0.3]
            assert mock_embed.await_count == 2

    @pytest.mark.asyncio
    async def test_retry_on_api_error_exhausted(self) -> None:
        provider = GeminiEmbeddingProvider(api_key="test-key")

        with patch.object(
            provider._client.aio.models,
            "embed_content",
            new_callable=AsyncMock,
            side_effect=RuntimeError("Rate limit 429"),
        ):
            with patch("asyncio.sleep", new_callable=AsyncMock):
                with pytest.raises(ServiceUnavailableError):
                    await provider.embed_query("failing query")


class TestEmbeddingProviderFactory:
    def test_get_mock_provider(self) -> None:
        provider = EmbeddingProviderFactory.get_dense_provider(provider_name="mock", dimensions=512)
        assert isinstance(provider, MockEmbeddingProvider)
        assert provider.dimension == 512

    def test_get_gemini_provider(self) -> None:
        provider = EmbeddingProviderFactory.get_dense_provider(provider_name="gemini")
        assert isinstance(provider, GeminiEmbeddingProvider)

    def test_get_sparse_provider(self) -> None:
        sparse = EmbeddingProviderFactory.get_sparse_provider(k1=1.5)
        assert sparse.k1 == 1.5
