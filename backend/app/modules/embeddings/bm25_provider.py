"""
BM25 Sparse Vector Provider.
Produces lexical sparse representations suitable for Qdrant SparseVector indexing.
"""

from __future__ import annotations

import collections
import hashlib
import re
from typing import Counter

from app.modules.embeddings.interface import SparseEmbeddingProvider, SparseVector


class BM25SparseProvider(SparseEmbeddingProvider):
    """
    Computes sparse lexical vectors using token frequencies and BM25 term saturation.

    Tokens are hashed to deterministic integer indices in range [1, 2^31 - 1].
    Values represent non-linear term weights with standard BM25 saturation (k1 = 1.2).
    """

    def __init__(self, k1: float = 1.2) -> None:
        self.k1 = k1
        # Regex for tokenization (alphanumeric words, lowercase)
        self._tokenizer = re.compile(r"\b[a-zA-Z0-9_\-]{2,}\b")

    def tokenize(self, text: str) -> list[str]:
        """Normalize and tokenize text into lowercase terms."""
        return [t.lower() for t in self._tokenizer.findall(text)]

    def _term_to_index(self, term: str) -> int:
        """Deterministic 31-bit positive integer index for Qdrant sparse vector."""
        digest = hashlib.md5(term.encode("utf-8")).hexdigest()
        return (int(digest[:8], 16) % 2147483647) + 1

    def compute_sparse_vector(self, text: str) -> SparseVector:
        """Compute sparse vector for a single text."""
        tokens = self.tokenize(text)
        if not tokens:
            return SparseVector(indices=[], values=[])

        tf_counts: Counter[str] = collections.Counter(tokens)
        term_indices_map: dict[int, float] = {}

        for term, tf in tf_counts.items():
            idx = self._term_to_index(term)
            # BM25 term saturation weight formula
            weight = float((tf * (self.k1 + 1.0)) / (tf + self.k1))

            if idx in term_indices_map:
                term_indices_map[idx] += weight
            else:
                term_indices_map[idx] = weight

        # Sort indices ascending as required by Qdrant
        sorted_items = sorted(term_indices_map.items(), key=lambda x: x[0])
        indices = [item[0] for item in sorted_items]
        values = [round(item[1], 4) for item in sorted_items]

        return SparseVector(indices=indices, values=values)

    def compute_sparse_vectors(self, texts: list[str]) -> list[SparseVector]:
        """Compute sparse vectors for a batch of texts."""
        return [self.compute_sparse_vector(t) for t in texts]
