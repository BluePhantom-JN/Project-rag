"""
Vector indexing module: Qdrant service and embedding pipeline.
"""

from app.modules.indexing.pipeline import EmbeddingProcessor
from app.modules.indexing.service import QdrantIndexingService

__all__ = [
    "QdrantIndexingService",
    "EmbeddingProcessor",
]
