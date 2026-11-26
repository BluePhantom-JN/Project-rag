"""
Integration tests for Evaluation API endpoints.
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock
import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.dependencies.auth import TenantContext, get_tenant_context_from_header
from app.api.v1.routes.evaluation import get_evaluation_service
from app.core.constants import UserRole
from app.main import create_app
from app.shared.models.evaluation import (
    EvaluationMetricResult,
    EvaluationMetricType,
    EvaluationRun,
    EvaluationRunStatus,
    EvaluationSampleResult,
)


@pytest.fixture
def mock_eval_service():
    svc = AsyncMock()

    sample_metric = EvaluationMetricResult(
        metric_name=EvaluationMetricType.FAITHFULNESS,
        score=0.92,
        reasoning="All claims grounded in document context."
    )
    sample_result = EvaluationSampleResult(
        test_case_id="tc-1",
        query="What is the architecture?",
        response="The architecture uses FastAPI and Qdrant.",
        metrics={"faithfulness": sample_metric},
        passed=True
    )

    mock_run = EvaluationRun(
        run_id="run-test-123",
        org_id="org_test123",
        kb_id="kb-test",
        name="Test Evaluation Suite",
        status=EvaluationRunStatus.COMPLETED,
        evaluator_type="mock",
        total_samples=1,
        passed_samples=1,
        pass_rate=1.0,
        threshold=0.7,
        aggregate_scores={"faithfulness": 0.92},
        sample_results=[sample_result],
        created_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc)
    )

    svc.execute_run = AsyncMock(return_value=mock_run)
    svc.get_run = AsyncMock(return_value=mock_run)
    svc.list_runs = AsyncMock(return_value=[mock_run])
    svc.delete_run = AsyncMock(return_value=True)
    svc.benchmark_sample = AsyncMock(return_value=sample_result)

    return svc


@pytest.fixture
def app(mock_eval_service):
    app_instance = create_app()
    app_instance.dependency_overrides[get_evaluation_service] = lambda: mock_eval_service
    app_instance.dependency_overrides[get_tenant_context_from_header] = lambda: TenantContext(
        user_id="usr_test",
        email="test@example.com",
        org_id="org_test123",
        role=UserRole.KB_ADMIN,
    )
    return app_instance


class TestEvaluationRoutes:

    @pytest.mark.asyncio
    async def test_create_evaluation_run(self, app, mock_eval_service):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test"
        ) as client:
            payload = {
                "name": "Integration Benchmark",
                "kb_id": "kb-test",
                "evaluator_type": "mock",
                "threshold": 0.7,
                "test_cases": [
                    {
                        "query": "What is the architecture?",
                        "contexts": ["FastAPI and Qdrant architecture."],
                        "response": "The architecture uses FastAPI and Qdrant."
                    }
                ]
            }

            resp = await client.post(
                "/api/v1/evaluation/runs",
                json=payload,
                headers={"X-Organization-ID": "org_test123"}
            )
            assert resp.status_code == 201
            body = resp.json()
            assert body["success"] is True
            assert body["data"]["run_id"] == "run-test-123"
            assert body["data"]["pass_rate"] == 1.0

    @pytest.mark.asyncio
    async def test_list_evaluation_runs(self, app, mock_eval_service):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test"
        ) as client:
            resp = await client.get(
                "/api/v1/evaluation/runs",
                headers={"X-Organization-ID": "org_test123"}
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["success"] is True
            assert len(body["data"]) == 1
            assert body["data"][0]["run_id"] == "run-test-123"

    @pytest.mark.asyncio
    async def test_get_evaluation_run_detail(self, app, mock_eval_service):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test"
        ) as client:
            resp = await client.get(
                "/api/v1/evaluation/runs/run-test-123",
                headers={"X-Organization-ID": "org_test123"}
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["success"] is True
            assert body["data"]["run_id"] == "run-test-123"
            assert len(body["data"]["sample_results"]) == 1

    @pytest.mark.asyncio
    async def test_delete_evaluation_run(self, app, mock_eval_service):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test"
        ) as client:
            resp = await client.delete(
                "/api/v1/evaluation/runs/run-test-123",
                headers={"X-Organization-ID": "org_test123"}
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["success"] is True
            assert body["data"]["deleted"] is True

    @pytest.mark.asyncio
    async def test_benchmark_sample(self, app, mock_eval_service):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test"
        ) as client:
            payload = {
                "query": "What is EKIP?",
                "contexts": ["EKIP is an enterprise RAG platform."],
                "response": "EKIP is an enterprise RAG platform.",
                "evaluator_type": "mock"
            }
            resp = await client.post(
                "/api/v1/evaluation/benchmark",
                json=payload,
                headers={"X-Organization-ID": "org_test123"}
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["success"] is True
            assert "faithfulness" in body["data"]["metrics"]
