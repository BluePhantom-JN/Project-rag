"""
Unit tests for BM25 Sparse Vector Provider.
"""

from __future__ import annotations

import pytest

from app.modules.embeddings.bm25_provider import BM25SparseProvider
from app.modules.embeddings.interface import SparseVector


class TestBM25SparseProvider:
    def test_tokenization_and_normalization(self) -> None:
        provider = BM25SparseProvider()
        tokens = provider.tokenize("Machine-Learning & Deep Neural Networks! 2026")
        assert "machine-learning" in tokens
        assert "deep" in tokens
        assert "neural" in tokens
        assert "networks" in tokens
        assert "2026" in tokens

    def test_deterministic_term_indices(self) -> None:
        provider = BM25SparseProvider()
        idx1 = provider._term_to_index("retrieval")
        idx2 = provider._term_to_index("retrieval")
        idx3 = provider._term_to_index("generation")

        assert idx1 == idx2
        assert idx1 != idx3
        assert 1 <= idx1 <= 2147483647
        assert 1 <= idx3 <= 2147483647

    def test_compute_sparse_vector_structure(self) -> None:
        provider = BM25SparseProvider(k1=1.2)
        vec = provider.compute_sparse_vector("Fast enterprise search with Qdrant vector database.")

        assert isinstance(vec, SparseVector)
        assert len(vec.indices) == len(vec.values)
        assert len(vec.indices) > 0
        # Check sorted ascending
        assert vec.indices == sorted(vec.indices)
        # Check all values are positive
        assert all(v > 0.0 for v in vec.values)

    def test_term_frequency_saturation(self) -> None:
        provider = BM25SparseProvider(k1=1.2)
        # Single occurrence of 'qdrant'
        vec_single = provider.compute_sparse_vector("qdrant database")
        # Multiple occurrences of 'qdrant'
        vec_multi = provider.compute_sparse_vector("qdrant qdrant qdrant database")

        qdrant_idx = provider._term_to_index("qdrant")
        pos_single = vec_single.indices.index(qdrant_idx)
        pos_multi = vec_multi.indices.index(qdrant_idx)

        val_single = vec_single.values[pos_single]
        val_multi = vec_multi.values[pos_multi]

        assert val_multi > val_single
        # BM25 term saturation should not exceed k1 + 1 (1.2 + 1 = 2.2)
        assert val_multi < 2.2

    def test_empty_text_returns_empty_vector(self) -> None:
        provider = BM25SparseProvider()
        vec = provider.compute_sparse_vector("")
        assert vec.indices == []
        assert vec.values == []

    def test_compute_sparse_vectors_batch(self) -> None:
        provider = BM25SparseProvider()
        texts = ["First document text", "Second document text", ""]
        results = provider.compute_sparse_vectors(texts)

        assert len(results) == 3
        assert len(results[0].indices) > 0
        assert len(results[1].indices) > 0
        assert len(results[2].indices) == 0
