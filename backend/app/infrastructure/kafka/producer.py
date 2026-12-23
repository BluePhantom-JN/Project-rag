"""
Async Kafka producer wrapper using aiokafka.

THEORY: Why Kafka for Document Ingestion?
==========================================
When a user uploads a document, we have a choice:
  A. Process it synchronously — parse, chunk, embed, index — then return 200.
  B. Store it, publish an event, return 202 Accepted immediately.

Choice A means the user waits 10–60 seconds for a large PDF to process.
Worse: if the API server crashes mid-processing, the document is lost in
an indeterminate state.

Choice B (Kafka) gives us:
  - Fast uploads (< 1 second user wait)
  - Durable event log — if a worker crashes, Kafka retains the event and
    another worker picks it up after restart
  - Independent scaling of upload servers vs. processing workers
  - Replay — we can reprocess all documents by replaying Kafka events
  - Backpressure — workers pull at their own rate; spikes don't overwhelm them

AT-LEAST-ONCE DELIVERY
=======================
Kafka guarantees that a message is delivered at least once to consumers.
This means a message CAN be delivered more than once (e.g., if the consumer
crashes after processing but before committing its offset).

We handle this with IDEMPOTENT CONSUMERS: before processing, the worker
checks "have I already processed this event?" in MongoDB.  If yes, it
commits the offset and skips.  This is cheaper and safer than exactly-once
Kafka transactions.

IDEMPOTENT PRODUCER
====================
On the producer side, `enable_idempotence=True` ensures that if the producer
retries after a network failure, Kafka deduplicates the retry on the broker
side using sequence numbers.  Without this, a retry could produce a duplicate
message.

TRANSACTIONAL OUTBOX PATTERN
==============================
The API uses the Outbox pattern (Phase 4+):
  1. MongoDB write + outbox_event in one atomic operation
  2. OutboxRelay reads outbox_events, publishes to Kafka, marks published

In Phase 2, the producer is used directly for simplicity.  The outbox relay
is scaffolded here and completed in Phase 4.
"""

from __future__ import annotations

import json
from typing import Any

import structlog
from aiokafka import AIOKafkaProducer
from aiokafka.errors import KafkaConnectionError

from app.core.config import get_settings
from app.core.constants import KafkaTopic

logger = structlog.get_logger(__name__)


class KafkaProducerWrapper:
    """
    Idempotent Kafka producer with JSON serialization and health checks.

    Design decisions:
      - JSON encoding for all messages (readable, debuggable, schema-evolvable)
      - enable_idempotence=True to prevent duplicate messages on retry
      - acks="all" to prevent data loss on broker failure
      - Manual flush on shutdown to drain pending messages
    """

    def __init__(self) -> None:
        self._producer: AIOKafkaProducer | None = None

    async def start(self) -> None:
        """Create and start the Kafka producer.  Call once at startup."""
        settings = get_settings()
        self._producer = AIOKafkaProducer(
            bootstrap_servers=settings.kafka_bootstrap_servers,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            key_serializer=lambda k: k.encode("utf-8") if k else None,
            # Idempotent producer: retries won't create duplicate messages
            enable_idempotence=True,
            # Wait for all in-sync replicas to confirm write
            acks="all",
            # Retry backoff (aiokafka has no `retries` arg; it retries until
            # request_timeout_ms elapses)
            retry_backoff_ms=200,
            # Request timeout
            request_timeout_ms=30_000,
        )
        await self._producer.start()
        logger.info(
            "Kafka producer started",
            brokers=settings.kafka_bootstrap_servers,
        )

    async def stop(self) -> None:
        """
        Flush all pending messages and close the producer.

        IMPORTANT: await stop() at shutdown to prevent message loss.
        Unflushed messages in the internal buffer are lost if the process
        is killed without calling stop().
        """
        if self._producer:
            await self._producer.stop()
            self._producer = None
            logger.info("Kafka producer stopped")

    async def health_check(self) -> None:
        """Verify the producer can reach the Kafka broker."""
        if not self._producer:
            raise RuntimeError("Kafka producer is not started")
        # Sending a list of topics triggers broker metadata fetch
        # This verifies connectivity without publishing a test message
        try:
            await self._producer.client.fetch_all_metadata()
        except KafkaConnectionError as exc:
            raise RuntimeError(f"Kafka unreachable: {exc}") from exc

    async def publish(
        self,
        topic: KafkaTopic,
        message: dict[str, Any] | None = None,
        *,
        partition_key: str | None = None,
        key: str | None = None,
        value: dict[str, Any] | None = None,
    ) -> None:
        """
        Publish a single message to a Kafka topic.

        Parameters
        ----------
        topic:         Target KafkaTopic enum value.
        message:       Message payload (must be JSON-serializable).
        partition_key: Used to route messages to a specific partition.
                       Use document_id as the key to guarantee ordering
                       of events for the same document.

        WHY use partition_key=document_id?
        All events for a document (uploaded → chunked → indexed) land in the
        same partition.  Kafka guarantees ordering within a partition, so the
        document worker always sees events in the correct sequence.
        """
        # Callers in ingestion/indexing use the aiokafka-style key=/value= names.
        message = message if message is not None else value
        partition_key = partition_key or key
        if message is None:
            raise ValueError("publish() requires a message (or value=)")
        if not self._producer:
            raise RuntimeError(
                "Kafka producer is not started. "
                "Ensure start() was called at application startup."
            )

        await self._producer.send_and_wait(
            topic=topic.value,
            value=message,
            key=partition_key,
        )
        logger.debug(
            "Kafka message published",
            topic=topic.value,
            partition_key=partition_key,
            event_type=message.get("event_type"),
        )

    async def publish_batch(
        self,
        topic: KafkaTopic,
        messages: list[tuple[str | None, dict[str, Any]]],
    ) -> None:
        """
        Publish multiple messages in a batch.

        Each item in messages is a (partition_key, payload) tuple.
        Uses aiokafka's batch API for higher throughput than sequential sends.
        """
        if not self._producer:
            raise RuntimeError("Kafka producer is not started")

        async with self._producer.transaction():
            for partition_key, message in messages:
                await self._producer.send(
                    topic=topic.value,
                    value=message,
                    key=partition_key,
                )

        logger.debug(
            "Kafka batch published",
            topic=topic.value,
            count=len(messages),
        )


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------
_kafka_producer: KafkaProducerWrapper | None = None


def get_kafka_producer() -> KafkaProducerWrapper:
    """Return the application-wide KafkaProducerWrapper singleton."""
    global _kafka_producer
    if _kafka_producer is None:
        _kafka_producer = KafkaProducerWrapper()
    return _kafka_producer
