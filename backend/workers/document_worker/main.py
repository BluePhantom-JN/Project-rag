"""
Document Worker — consumes document.uploaded events, runs parse + chunk.

THEORY: Why a Separate Worker Process?
========================================
Document parsing is CPU-bound (PDF text extraction) and can take 1–60 seconds
for large files.  Running this inside the FastAPI process would:
  1. Block async event loop threads (even with run_in_executor, the GIL limits
     true parallelism for CPU-bound Python code)
  2. Couple the API's availability to processing availability — a parsing
     failure could affect API latency

A separate OS process:
  - Has its own GIL — CPU-bound parsing doesn't affect API responsiveness
  - Can be scaled independently (more upload traffic → more API pods;
    more documents → more worker pods)
  - Can crash and restart without affecting the API
  - Consumes Kafka events at its own rate — natural backpressure

CONSUMER GROUP
==============
Multiple worker instances can run simultaneously if they share the same
consumer group ID.  Kafka distributes partitions across consumers in the
group — each partition is consumed by exactly one consumer at a time.
This provides automatic parallelism without coordination logic in our code.

GRACEFUL SHUTDOWN
=================
When the container receives SIGTERM (from `docker stop` or Kubernetes pod
eviction), we:
  1. Stop accepting new messages (stop polling)
  2. Finish processing the current message
  3. Commit its offset to Kafka
  4. Close all connections
  5. Exit cleanly

Without graceful shutdown, the in-flight message would be re-delivered to
another worker on restart — which is fine (at-least-once delivery) but
causes duplicate processing that our idempotency checks handle.
"""

from __future__ import annotations

import asyncio
import json
import signal
import sys
import os

# Add the backend directory to Python path so imports work
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import structlog
from aiokafka import AIOKafkaConsumer
from aiokafka.errors import KafkaError

from app.core.config import get_settings
from app.core.constants import KafkaTopic
from app.core.logging import configure_logging
from app.infrastructure.kafka.producer import get_kafka_producer
from app.infrastructure.mongodb.client import get_mongo_client
from app.infrastructure.object_storage.minio_provider import get_storage_provider
from app.modules.documents.repository import ChunkRepository, DocumentRepository, IngestionJobRepository
from app.modules.ingestion.pipeline import DocumentProcessor
from app.modules.knowledge_bases.repository import KBRepository

logger = structlog.get_logger(__name__)

# Graceful shutdown flag — set by signal handler
_shutdown_requested = False


def _handle_shutdown(signum: int, frame) -> None:  # noqa: ANN001
    """Signal handler: request graceful shutdown."""
    global _shutdown_requested
    logger.info("Shutdown signal received", signal=signum)
    _shutdown_requested = True


async def process_document_uploaded(processor: DocumentProcessor, message_value: dict) -> None:
    """
    Handle a document.uploaded event.
    Delegates to DocumentProcessor which manages parse -> chunk -> save -> emit chunked event.
    """
    event_id = message_value.get("event_id", "unknown")
    doc_id = message_value.get("doc_id") or message_value.get("document_id")
    org_id = message_value.get("org_id") or message_value.get("tenant_id")

    structlog.contextvars.bind_contextvars(
        event_id=event_id,
        doc_id=doc_id,
        org_id=org_id,
    )

    logger.info("Processing document.uploaded event")
    payload = dict(message_value)
    if "doc_id" not in payload and "document_id" in payload:
        payload["doc_id"] = payload["document_id"]
    if "org_id" not in payload and "tenant_id" in payload:
        payload["org_id"] = payload["tenant_id"]

    await processor.process_document(payload)


async def run_consumer() -> None:
    """Main consumer loop."""
    settings = get_settings()

    # Connect infrastructure
    mongo = get_mongo_client()
    await mongo.connect()

    storage = get_storage_provider()
    kafka = get_kafka_producer()
    await kafka.start()

    processor = DocumentProcessor(
        doc_repo=DocumentRepository(),
        chunk_repo=ChunkRepository(),
        job_repo=IngestionJobRepository(),
        kb_repo=KBRepository(),
        storage=storage,
        kafka=kafka,
    )

    consumer = AIOKafkaConsumer(
        KafkaTopic.DOCUMENT_UPLOADED.value,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=settings.kafka_consumer_group_document_worker,
        auto_offset_reset=settings.kafka_auto_offset_reset,
        # Manual commit — we commit ONLY after successful processing
        # This is the key mechanism for at-least-once + idempotency
        enable_auto_commit=False,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )

    await consumer.start()
    logger.info(
        "Document worker started",
        topic=KafkaTopic.DOCUMENT_UPLOADED.value,
        group_id=settings.kafka_consumer_group_document_worker,
    )

    try:
        async for message in consumer:
            if _shutdown_requested:
                logger.info("Shutdown requested — stopping message consumption")
                break

            structlog.contextvars.clear_contextvars()
            logger.info(
                "Message received",
                topic=message.topic,
                partition=message.partition,
                offset=message.offset,
            )

            try:
                await process_document_uploaded(processor, message.value)
                # Commit offset AFTER successful processing
                await consumer.commit()
            except Exception as exc:
                logger.error(
                    "Failed to process message",
                    error=str(exc),
                    offset=message.offset,
                )

    finally:
        await consumer.stop()
        await kafka.stop()
        await mongo.disconnect()
        logger.info("Document worker stopped cleanly")


def main() -> None:
    configure_logging()

    # Register signal handlers for graceful shutdown
    signal.signal(signal.SIGTERM, _handle_shutdown)
    signal.signal(signal.SIGINT, _handle_shutdown)

    logger.info("Document worker initializing")
    asyncio.run(run_consumer())


if __name__ == "__main__":
    main()
