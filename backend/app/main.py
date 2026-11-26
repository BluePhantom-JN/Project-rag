"""
FastAPI application factory and lifespan management.

THEORY: Why a factory function?
=================================
create_app() returns a configured FastAPI instance rather than creating it
at module level.  Benefits:
  1. Testing — each test can call create_app() with test-specific settings,
     guaranteeing test isolation.
  2. Multiple environments — different configurations without modifying code.
  3. Avoids import-time side effects — no connections or I/O on import.

LIFESPAN CONTEXT MANAGER
=========================
FastAPI's lifespan (introduced in v0.93) is an async context manager that
runs startup code before the app begins serving requests and shutdown code
after the last request completes.  It replaces the older @app.on_event()
pattern.

Startup order matters:
  1. Configure logging first — all subsequent startup messages are structured.
  2. Connect infrastructure clients — if any fail, the app refuses to start.
  3. Initialize Qdrant collections and S3 bucket.
  4. Start Prometheus metrics.
  5. Register OpenTelemetry tracing.

Shutdown order (reverse of startup):
  1. Close Kafka producer — flush pending messages.
  2. Close Redis connection pool.
  3. Close MongoDB connection pool.
  4. Close Qdrant client.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette_prometheus import PrometheusMiddleware, metrics

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware, TimingMiddleware
from app.infrastructure.kafka.producer import get_kafka_producer
from app.infrastructure.mongodb.client import get_mongo_client
from app.infrastructure.object_storage.minio_provider import get_storage_provider
from app.infrastructure.qdrant.client import get_qdrant_client
from app.infrastructure.redis.client import get_redis_client

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """
    Manage the full lifecycle of infrastructure connections.

    Everything before 'yield' runs at startup.
    Everything after 'yield' runs at shutdown.
    """
    settings = get_settings()
    logger.info(
        "EKIP starting",
        version=settings.app_version,
        environment=settings.app_env,
    )

    # --- Startup -------------------------------------------------------
    try:
        # 1. Connect MongoDB
        mongo = get_mongo_client()
        await mongo.connect()
        logger.info("MongoDB connected")

        # 2. Connect Qdrant
        qdrant = get_qdrant_client()
        await qdrant.connect()
        logger.info("Qdrant connected")

        # 3. Connect Redis
        redis = get_redis_client()
        await redis.connect()
        logger.info("Redis connected")

        # 4. Connect Kafka producer
        kafka = get_kafka_producer()
        await kafka.start()
        logger.info("Kafka producer started")

        # 5. Initialize object storage bucket
        storage = get_storage_provider()
        await storage.ensure_bucket_exists(settings.s3_bucket_name)
        logger.info("Object storage ready", bucket=settings.s3_bucket_name)

        logger.info("EKIP startup complete — ready to serve requests")

    except Exception as exc:
        logger.error("Startup failed", error=str(exc))
        raise

    yield  # <--- application serves requests here

    # --- Shutdown ------------------------------------------------------
    logger.info("EKIP shutting down")

    try:
        await kafka.stop()
        logger.info("Kafka producer stopped")
    except Exception as exc:
        logger.warning("Kafka producer stop error", error=str(exc))

    try:
        await redis.disconnect()
        logger.info("Redis disconnected")
    except Exception as exc:
        logger.warning("Redis disconnect error", error=str(exc))

    try:
        await mongo.disconnect()
        logger.info("MongoDB disconnected")
    except Exception as exc:
        logger.warning("MongoDB disconnect error", error=str(exc))

    logger.info("EKIP shutdown complete")


def create_app() -> FastAPI:
    """
    Application factory.

    Call this once at process startup.  Test suites call it once per test
    module (or per test if strict isolation is needed).
    """
    # Configure logging before creating the app — first log lines are structured
    configure_logging()

    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Enterprise Knowledge Intelligence Platform — "
            "Multi-tenant RAG system powered by Google Gemini."
        ),
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        redoc_url="/api/v1/redoc",
        lifespan=lifespan,
    )

    # --- Middleware (registered in reverse execution order) ---------------
    # Outermost: request context (generates request_id)
    app.add_middleware(RequestContextMiddleware)

    # Timing middleware (innermost of our custom middleware)
    app.add_middleware(TimingMiddleware)

    # Prometheus metrics middleware
    if settings.prometheus_enabled:
        app.add_middleware(PrometheusMiddleware)
        app.add_route("/metrics", metrics)

    # CORS — allow Angular dev server in development
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Correlation-ID", "X-Process-Time-Ms"],
    )

    # --- Exception handlers -----------------------------------------------
    register_exception_handlers(app)

    # --- Routes -----------------------------------------------------------
    app.include_router(api_router, prefix=settings.api_v1_prefix)

    return app


# Module-level app instance used by uvicorn
# uvicorn app.main:app --reload
app = create_app()
