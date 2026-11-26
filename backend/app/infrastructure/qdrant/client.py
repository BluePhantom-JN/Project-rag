"""
Async Qdrant client wrapper.

THEORY: Why Qdrant?
====================
Qdrant is a purpose-built vector database written in Rust.  It stores:
  - Dense vectors (floating-point arrays from embedding models)
  - Sparse vectors (term-frequency style, for BM25/SPLADE lexical retrieval)
  - Payload (arbitrary JSON metadata attached to each vector point)

Qdrant's key advantages for EKIP:
  1. Native hybrid search — dense + sparse in a single query call
  2. Rich payload filtering — combine vector similarity with metadata conditions
  3. Payload indexes — optimized for the org_id/kb_id filters we apply on EVERY query
  4. HNSW indexing — Hierarchical Navigable Small World graph for sub-millisecond ANN search
  5. Official Python async client

HNSW (Approximate Nearest Neighbor Search)
============================================
Finding the exact nearest neighbors to a query vector in a collection of
1M+ 768-dimensional vectors would require comparing the query to every
single point — O(n) complexity, too slow for real-time queries.

HNSW builds a multi-layer graph where:
  - Layer 0: contains all points
  - Higher layers: contain progressively fewer "shortcut" connections
  
Search starts at the top layer, navigates to the nearest node at that layer,
descends to the next layer, and so on.  This gives approximate nearest
neighbor results in O(log n) time with configurable accuracy/speed tradeoff.

"Approximate" means we might miss the true nearest neighbor with some small
probability.  For RAG, this is acceptable — returning the 2nd or 3rd most
similar chunk instead of the absolute closest is rarely perceptible in
answer quality, and the speed gain is orders of magnitude.
"""

from __future__ import annotations

import structlog
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, SparseVectorParams, VectorParams, VectorsConfig

from app.core.config import get_settings

logger = structlog.get_logger(__name__)


class QdrantClientWrapper:
    """
    Thin wrapper around the official Qdrant async client.

    Responsibilities:
      - Lifecycle management (connect / disconnect)
      - Health check
      - Collection management helpers
      - Centralized configuration
    """

    def __init__(self) -> None:
        self._client: AsyncQdrantClient | None = None

    async def connect(self) -> None:
        """Initialize the Qdrant async client.  Call once at startup."""
        settings = get_settings()
        kwargs: dict = {
            "host": settings.qdrant_host,
            "port": settings.qdrant_port,
            # grpc_port is 6334 by default; prefer HTTP for simplicity in Phase 2
            "prefer_grpc": False,
            "timeout": 10.0,
        }
        if settings.qdrant_api_key:
            kwargs["api_key"] = settings.qdrant_api_key

        self._client = AsyncQdrantClient(**kwargs)
        logger.info(
            "Qdrant client created",
            host=settings.qdrant_host,
            port=settings.qdrant_port,
        )

    async def disconnect(self) -> None:
        """Close the HTTP session.  Call at shutdown."""
        if self._client:
            await self._client.close()
            self._client = None
            logger.info("Qdrant client closed")

    async def health_check(self) -> None:
        """
        Verify Qdrant is reachable.
        Raises an exception if unreachable.
        """
        if not self._client:
            raise RuntimeError("Qdrant client is not connected")
        # list_collections is a lightweight call that verifies the connection
        await self._client.get_collections()

    @property
    def client(self) -> AsyncQdrantClient:
        """Return the raw Qdrant async client for direct use in repositories."""
        if self._client is None:
            raise RuntimeError(
                "Qdrant is not connected. Ensure connect() was called at startup."
            )
        return self._client

    def build_dense_vectors_config(self, dimensions: int) -> dict[str, VectorParams]:
        """Build the dense vector configuration for a collection."""
        return {
            "dense": VectorParams(
                size=dimensions,
                distance=Distance.COSINE,
            )
        }

    def build_sparse_vectors_config(self) -> dict[str, SparseVectorParams]:
        """Build the sparse vector configuration for lexical search."""
        return {
            "sparse": SparseVectorParams()
        }

    def build_vectors_config(self, dimensions: int) -> dict[str, VectorParams]:
        """Backward-compatible helper returning dense vector configuration."""
        return self.build_dense_vectors_config(dimensions)

    async def collection_exists(self, collection_name: str) -> bool:
        """Return True if the collection exists."""
        collections = await self.client.get_collections()
        return any(c.name == collection_name for c in collections.collections)

    async def create_collection_if_not_exists(
        self, collection_name: str, dimensions: int
    ) -> bool:
        """
        Create a collection with EKIP's standard vector config (dense + sparse).

        Returns True if created, False if it already existed.

        WHY idempotent?
        Workers and multiple API instances may race to create the same collection.
        An idempotent create prevents failures on restart or concurrent startup.
        """
        if await self.collection_exists(collection_name):
            logger.debug("Collection already exists", collection=collection_name)
            return False

        await self.client.create_collection(
            collection_name=collection_name,
            vectors_config=self.build_dense_vectors_config(dimensions),
            sparse_vectors_config=self.build_sparse_vectors_config(),
        )
        logger.info(
            "Qdrant collection created",
            collection=collection_name,
            dimensions=dimensions,
        )
        return True


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------
_qdrant_client: QdrantClientWrapper | None = None


def get_qdrant_client() -> QdrantClientWrapper:
    """Return the application-wide QdrantClientWrapper singleton."""
    global _qdrant_client
    if _qdrant_client is None:
        _qdrant_client = QdrantClientWrapper()
    return _qdrant_client
