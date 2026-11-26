"""
Integration tests for the health check endpoint.

These tests start the FastAPI app and hit the actual /health endpoint.
They use httpx.AsyncClient — the same client used in production API calls.

WHAT WE TEST HERE:
  1. The endpoint returns a valid HTTP response
  2. The response schema matches HealthResponse
  3. The response includes all expected dependency checks

WHAT WE DON'T TEST HERE (separate integration suite with real Docker services):
  - Actual MongoDB connectivity
  - Actual Qdrant connectivity
  - etc.

For Phase 2, we test the endpoint shape with mocked infrastructure clients.
Phase 11 adds real-infrastructure integration tests using testcontainers.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, patch

from app.main import create_app


@pytest.fixture
def app():
    """Create a fresh app instance for each test."""
    return create_app()


@pytest.fixture
async def client(app):
    """Async HTTP client targeting the test app."""
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac


class TestHealthEndpoint:
    """Tests for GET /api/v1/health"""

    @pytest.mark.unit
    async def test_health_returns_response(self, client: AsyncClient):
        """Health endpoint must return a parseable JSON response."""
        # We mock all infrastructure probes so this test has no dependencies
        with (
            patch("app.api.v1.routes.health._check_mongodb", new_callable=AsyncMock),
            patch("app.api.v1.routes.health._check_qdrant", new_callable=AsyncMock),
            patch("app.api.v1.routes.health._check_redis", new_callable=AsyncMock),
            patch("app.api.v1.routes.health._check_kafka", new_callable=AsyncMock),
            patch("app.api.v1.routes.health._check_storage", new_callable=AsyncMock),
            # Mock lifespan infrastructure connects
            patch("app.main.get_mongo_client"),
            patch("app.main.get_qdrant_client"),
            patch("app.main.get_redis_client"),
            patch("app.main.get_kafka_producer"),
            patch("app.main.get_storage_provider"),
        ):
            response = await client.get("/api/v1/health")

        assert response.status_code in (200, 503)
        body = response.json()
        assert "status" in body
        assert "dependencies" in body
        assert "version" in body
        assert "environment" in body

    @pytest.mark.unit
    async def test_health_schema_has_all_dependencies(self, client: AsyncClient):
        """Response must include all 5 dependency checks."""
        with (
            patch("app.api.v1.routes.health._check_mongodb", new_callable=AsyncMock),
            patch("app.api.v1.routes.health._check_qdrant", new_callable=AsyncMock),
            patch("app.api.v1.routes.health._check_redis", new_callable=AsyncMock),
            patch("app.api.v1.routes.health._check_kafka", new_callable=AsyncMock),
            patch("app.api.v1.routes.health._check_storage", new_callable=AsyncMock),
            patch("app.main.get_mongo_client"),
            patch("app.main.get_qdrant_client"),
            patch("app.main.get_redis_client"),
            patch("app.main.get_kafka_producer"),
            patch("app.main.get_storage_provider"),
        ):
            response = await client.get("/api/v1/health")

        body = response.json()
        dependency_names = {d["name"] for d in body["dependencies"]}
        expected = {"mongodb", "qdrant", "redis", "kafka", "storage"}
        assert expected == dependency_names

    @pytest.mark.unit
    async def test_health_unhealthy_when_mongodb_down(self, client: AsyncClient):
        """When MongoDB probe fails, overall status must be 'unhealthy' (503)."""
        async def _fail():
            raise RuntimeError("Connection refused")

        with (
            patch("app.api.v1.routes.health._check_mongodb", side_effect=_fail),
            patch("app.api.v1.routes.health._check_qdrant", new_callable=AsyncMock),
            patch("app.api.v1.routes.health._check_redis", new_callable=AsyncMock),
            patch("app.api.v1.routes.health._check_kafka", new_callable=AsyncMock),
            patch("app.api.v1.routes.health._check_storage", new_callable=AsyncMock),
            patch("app.main.get_mongo_client"),
            patch("app.main.get_qdrant_client"),
            patch("app.main.get_redis_client"),
            patch("app.main.get_kafka_producer"),
            patch("app.main.get_storage_provider"),
        ):
            response = await client.get("/api/v1/health")

        assert response.status_code == 503
        body = response.json()
        assert body["status"] == "unhealthy"
        mongo_dep = next(d for d in body["dependencies"] if d["name"] == "mongodb")
        assert mongo_dep["status"] == "unhealthy"
