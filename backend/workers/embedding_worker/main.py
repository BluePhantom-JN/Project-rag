"""
Embedding Worker — consumes document.chunked events, runs dense/sparse embedding + Qdrant indexing.

THEORY: Why Separate Embedding Worker?
========================================
Embedding generation is I/O-bound (network calls to Gemini API) but has
its own specific scaling requirements:
  - API rate limits: Gemini has per-minute token and request limits
  - Batching: embedding 100 chunks in one API call is more efficient than
    100 individual calls
  - Concurrency control: we limit concurrent Gemini requests via Semaphore

A dedicated worker allows us to:
  1. Scale embedding capacity independently of parsing capacity
  2. Implement batch accumulation (collect N chunks, embed together)
  3. Apply a semaphore to limit concurrent Gemini calls
  4. Monitor embedding throughput and latency separately in Grafana
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import sys

# Add the backend directory to Python path so imports work
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import structlog
from aiokafka import AIOKafkaConsumer

from app.core.config import get_settings
from app.core.constants import KafkaTopic
from app.core.logging import configure_logging
from app.infrastructure.kafka.producer import get_kafka_producer
from app.infrastructure.mongodb.client import get_mongo_client
from app.infrastructure.qdrant.client import get_qdrant_client
from app.modules.documents.repository import ChunkRepository, DocumentRepository, IngestionJobRepository
from app.modules.embeddings.factory import EmbeddingProviderFactory
from app.modules.indexing.pipeline import EmbeddingProcessor
from app.modules.indexing.service import QdrantIndexingService

logger = structlog.get_logger(__name__)

_shutdown_requested = False


def _handle_shutdown(signum: int, frame) -> None:  # noqa: ANN001
    global _shutdown_requested
    logger.info("Shutdown signal received", signal=signum)
    _shutdown_requested = True


async def run_consumer() -> None:
    """Main embedding consumer loop."""
    settings = get_settings()

    mongo = get_mongo_client()
    await mongo.connect()
    qdrant = get_qdrant_client()
    await qdrant.connect()
    kafka_producer = get_kafka_producer()
    await kafka_producer.start()

    # Repositories & Services
    doc_repo = DocumentRepository()
    chunk_repo = ChunkRepository()
    job_repo = IngestionJobRepository()
    indexing_service = QdrantIndexingService(qdrant)
    dense_provider = EmbeddingProviderFactory.get_dense_provider()
    sparse_provider = EmbeddingProviderFactory.get_sparse_provider()

    processor = EmbeddingProcessor(
        doc_repo=doc_repo,
        chunk_repo=chunk_repo,
        job_repo=job_repo,
        indexing_service=indexing_service,
        dense_provider=dense_provider,
        sparse_provider=sparse_provider,
        kafka=kafka_producer,
    )

    consumer = AIOKafkaConsumer(
        KafkaTopic.DOCUMENT_CHUNKED.value,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=settings.kafka_consumer_group_embedding_worker,
        auto_offset_reset=settings.kafka_auto_offset_reset,
        enable_auto_commit=False,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )

    await consumer.start()
    logger.info(
        "Embedding worker started",
        topic=KafkaTopic.DOCUMENT_CHUNKED.value,
        group_id=settings.kafka_consumer_group_embedding_worker,
    )

    try:
        async for message in consumer:
            if _shutdown_requested:
                break

            structlog.contextvars.clear_contextvars()
            logger.info(
                "Message received",
                topic=message.topic,
                partition=message.partition,
                offset=message.offset,
            )

            try:
                await processor.process_chunks(message.value)
                await consumer.commit()
            except Exception as exc:
                logger.error("Failed to process chunked event", error=str(exc), offset=message.offset)
    finally:
        await consumer.stop()
        await kafka_producer.stop()
        await qdrant.disconnect()
        await mongo.disconnect()
        logger.info("Embedding worker stopped cleanly")


def main() -> None:
    configure_logging()
    signal.signal(signal.SIGTERM, _handle_shutdown)
    signal.signal(signal.SIGINT, _handle_shutdown)
    logger.info("Embedding worker initializing")
    asyncio.run(run_consumer())


if __name__ == "__main__":
    main()
