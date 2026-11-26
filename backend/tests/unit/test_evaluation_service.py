"""
Unit tests for EvaluationService and benchmark execution.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
import pytest

from app.modules.evaluation.service import EvaluationService
from app.shared.models.evaluation import (
    BenchmarkRequest,
    CreateEvaluationRunRequest,
    EvaluationMetricType,
    EvaluationRun,
    EvaluationRunStatus,
    EvaluationTestCase,
)


@pytest.fixture
def mock_repo() -> MagicMock:
    repo = MagicMock()
    repo.save_run = AsyncMock(side_effect=lambda run: run)
    repo.get_run = AsyncMock(return_value=None)
    repo.list_runs = AsyncMock(return_value=[])
    repo.delete_run = AsyncMock(return_value=True)

    async def mock_update_status(org_id, run_id, status, **kwargs):
        run = EvaluationRun(
            run_id=run_id,
            org_id=org_id,
            status=status,
            total_samples=kwargs.get("passed_samples", 1),
            passed_samples=kwargs.get("passed_samples", 1),
            pass_rate=kwargs.get("pass_rate", 1.0),
            aggregate_scores=kwargs.get("aggregate_scores", {}),
            sample_results=kwargs.get("sample_results", []),
            error_message=kwargs.get("error_message")
        )
        return run

    repo.update_run_status = AsyncMock(side_effect=mock_update_status)
    return repo


@pytest.fixture
def service(mock_repo: MagicMock) -> EvaluationService:
    return EvaluationService(repository=mock_repo)


@pytest.mark.asyncio
async def test_execute_run_with_mock_evaluator(service: EvaluationService, mock_repo: MagicMock):
    test_cases = [
        EvaluationTestCase(
            test_case_id="tc-1",
            query="Test query 1",
            contexts=["Context 1"],
            response="Answer 1"
        ),
        EvaluationTestCase(
            test_case_id="tc-2",
            query="Test query 2",
            contexts=["Context 2"],
            response="Answer 2"
        ),
    ]

    req = CreateEvaluationRunRequest(
        name="Quality Test Benchmark",
        evaluator_type="mock",
        threshold=0.7,
        test_cases=test_cases,
        metrics=[EvaluationMetricType.FAITHFULNESS, EvaluationMetricType.ANSWER_RELEVANCE]
    )

    run = await service.execute_run(org_id="org-123", request=req)

    assert run.status == EvaluationRunStatus.COMPLETED
    assert run.total_samples == 2
    assert run.passed_samples == 2
    assert run.pass_rate == 1.0
    assert "faithfulness" in run.aggregate_scores
    assert mock_repo.save_run.called
    assert mock_repo.update_run_status.called


@pytest.mark.asyncio
async def test_execute_run_with_rule_based_evaluator(service: EvaluationService):
    test_cases = [
        EvaluationTestCase(
            test_case_id="tc-1",
            query="What is EKIP?",
            contexts=["EKIP is an Enterprise Knowledge Intelligence Platform."],
            response="EKIP is an Enterprise Knowledge Intelligence Platform."
        )
    ]

    req = CreateEvaluationRunRequest(
        name="Rule Based Test",
        evaluator_type="rule_based",
        threshold=0.6,
        test_cases=test_cases,
        metrics=[EvaluationMetricType.FAITHFULNESS]
    )

    run = await service.execute_run(org_id="org-test", request=req)
    assert run.status == EvaluationRunStatus.COMPLETED
    assert run.pass_rate == 1.0
    assert run.aggregate_scores["faithfulness"] >= 0.7


@pytest.mark.asyncio
async def test_benchmark_sample_on_the_fly(service: EvaluationService):
    req = BenchmarkRequest(
        query="What is the architecture?",
        contexts=["The architecture uses FastAPI, Qdrant, MongoDB, Kafka, and Angular."],
        response="The architecture uses FastAPI, Qdrant, and Angular.",
        metrics=[EvaluationMetricType.FAITHFULNESS, EvaluationMetricType.ANSWER_RELEVANCE]
    )

    res = await service.benchmark_sample(org_id="org-1", request=req, evaluator_type="rule_based")
    assert res.query == req.query
    assert "faithfulness" in res.metrics
    assert "answer_relevance" in res.metrics
    assert res.metrics["faithfulness"].score > 0.5
