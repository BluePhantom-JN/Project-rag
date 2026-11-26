"""
Health check endpoint — GET /api/v1/health

PURPOSE
=======
A health check endpoint serves two audiences:

1. Docker / Kubernetes — decides whether to route traffic to this container.
   If /health returns non-2xx, Kubernetes stops sending requests and
   restarts the pod (liveness probe).  A readiness probe uses the same
   endpoint but only marks the pod ready when all dependencies are healthy.

2. Operations / dashboards — humans checking if the system is up and
   diagnosing which dependency is degraded.

DESIGN: Detailed vs. shallow health checks
============================================
Shallow: just return 200.  Fast, but useless — it doesn't tell you if
         MongoDB is down and all requests are failing.

Detailed: probe each dependency.  Slower (adds ~100 ms), but actually
          informative.  We mitigate the slowness by running all probes
          concurrently with asyncio.gather() and applying a short timeout
          per probe.

Overall status rules:
  "healthy"   — all dependencies healthy
  "degraded"  — at least one non-critical dependency unhealthy
  "unhealthy" — any critical dependency (MongoDB, Qdrant) unhealthy

We return 200 for "healthy" and "degraded", 503 for "unhealthy".
Kubernetes health probes only care about the status code.
"""

from __future__ import annotations

import asyncio
import time

import structlog
from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.api.v1.schemas.common import DependencyHealth, HealthResponse
from app.core.config import get_settings
from app.infrastructure.kafka.producer import get_kafka_producer
from app.infrastructure.mongodb.client import get_mongo_client
from app.infrastructure.object_storage.minio_provider import get_storage_provider
from app.infrastructure.qdrant.client import get_qdrant_client
from app.infrastructure.redis.client import get_redis_client

logger = structlog.get_logger(__name__)
router = APIRouter()

_PROBE_TIMEOUT = 3.0  # seconds per dependency probe


async def _probe(name: str, coro) -> DependencyHealth:
    """Run a single dependency probe with timeout, return DependencyHealth."""
    start = time.perf_counter()
    try:
        await asyncio.wait_for(coro, timeout=_PROBE_TIMEOUT)
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return DependencyHealth(name=name, status="healthy", latency_ms=latency_ms)
    except TimeoutError:
        return DependencyHealth(
            name=name, status="unhealthy", detail=f"Probe timed out after {_PROBE_TIMEOUT}s"
        )
    except Exception as exc:
        return DependencyHealth(
            name=name, status="unhealthy", detail=str(exc)
        )


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Application health check",
    description=(
        "Returns the health status of the application and all its dependencies. "
        "Returns 200 when healthy or degraded, 503 when unhealthy."
    ),
)
async def health_check() -> JSONResponse:
    settings = get_settings()

    # Run all dependency probes concurrently — do not await sequentially
    results = await asyncio.gather(
        _probe("mongodb",   _check_mongodb()),
        _probe("qdrant",    _check_qdrant()),
        _probe("redis",     _check_redis()),
        _probe("kafka",     _check_kafka()),
        _probe("storage",   _check_storage()),
    )

    # Determine overall status
    # Critical: mongodb, qdrant — without these the app cannot serve requests
    critical = {"mongodb", "qdrant"}
    statuses = {d.name: d.status for d in results}

    if any(statuses[name] == "unhealthy" for name in critical):
        overall = "unhealthy"
        http_status = status.HTTP_503_SERVICE_UNAVAILABLE
    elif any(d.status == "unhealthy" for d in results):
        overall = "degraded"
        http_status = status.HTTP_200_OK
    else:
        overall = "healthy"
        http_status = status.HTTP_200_OK

    response = HealthResponse(
        status=overall,
        version=settings.app_version,
        environment=settings.app_env,
        dependencies=list(results),
    )

    logger.info("Health check", status=overall)
    return JSONResponse(status_code=http_status, content=response.model_dump(mode="json"))


# ---------------------------------------------------------------------------
# Individual probe coroutines
# ---------------------------------------------------------------------------

async def _check_mongodb() -> None:
    client = get_mongo_client()
    await client.ping()


async def _check_qdrant() -> None:
    client = get_qdrant_client()
    await client.health_check()


async def _check_redis() -> None:
    client = get_redis_client()
    await client.ping()


async def _check_kafka() -> None:
    producer = get_kafka_producer()
    await producer.health_check()


async def _check_storage() -> None:
    provider = get_storage_provider()
    await provider.health_check()
