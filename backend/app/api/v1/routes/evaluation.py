"""
Evaluation API Endpoints.

Provides endpoints for running evaluation suites, querying evaluation metrics,
retrieving benchmark history, and running on-the-fly RAG evaluations.
"""

from __future__ import annotations

from typing import List, Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from app.api.v1.dependencies.auth import OrgContextHeader
from app.api.v1.schemas.common import ApiResponse
from app.api.v1.schemas.evaluation import (
    BenchmarkRequestSchema,
    CreateEvaluationRunSchema,
    EvaluationRunDetailOut,
    EvaluationRunOut,
    MetricResultOut,
    SampleResultOut,
)
from app.core.constants import Permission
from app.modules.evaluation.service import EvaluationService
from app.shared.models.evaluation import (
    BenchmarkRequest,
    CreateEvaluationRunRequest,
    EvaluationRun,
    EvaluationTestCase,
)
from app.shared.utilities.ids import generate_id

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/evaluation")


def get_evaluation_service() -> EvaluationService:
    return EvaluationService()


def _run_to_out(run: EvaluationRun) -> EvaluationRunOut:
    return EvaluationRunOut(
        run_id=run.run_id,
        org_id=run.org_id,
        kb_id=run.kb_id,
        name=run.name,
        status=run.status.value if hasattr(run.status, "value") else str(run.status),
        evaluator_type=run.evaluator_type,
        total_samples=run.total_samples,
        passed_samples=run.passed_samples,
        pass_rate=run.pass_rate,
        threshold=run.threshold,
        aggregate_scores=run.aggregate_scores,
        created_at=run.created_at,
        completed_at=run.completed_at
    )


def _run_to_detail_out(run: EvaluationRun) -> EvaluationRunDetailOut:
    samples_out = []
    for s in run.sample_results:
        metrics_dict = {}
        for m_name, m_val in s.metrics.items():
            metrics_dict[m_name] = MetricResultOut(
                metric_name=m_name,
                score=m_val.score,
                reasoning=m_val.reasoning,
                details=m_val.details or {}
            )
        samples_out.append(
            SampleResultOut(
                test_case_id=s.test_case_id,
                query=s.query,
                response=s.response,
                ground_truth=s.ground_truth,
                metrics=metrics_dict,
                passed=s.passed
            )
        )

    base = _run_to_out(run)
    return EvaluationRunDetailOut(
        **base.model_dump(),
        sample_results=samples_out,
        error_message=run.error_message
    )


@router.post(
    "/runs",
    response_model=ApiResponse[EvaluationRunDetailOut],
    status_code=status.HTTP_201_CREATED,
    summary="Launch a RAG evaluation benchmark run",
)
async def create_evaluation_run(
    payload: CreateEvaluationRunSchema,
    ctx: OrgContextHeader,
    service: EvaluationService = Depends(get_evaluation_service),
) -> ApiResponse[EvaluationRunDetailOut]:
    """Execute evaluation benchmark across provided test cases."""
    ctx.require_permission(Permission.RUN_EVALUATION)

    test_cases = [
        EvaluationTestCase(
            test_case_id=tc.test_case_id or generate_id("tc"),
            query=tc.query,
            contexts=tc.contexts,
            response=tc.response,
            ground_truth=tc.ground_truth,
            metadata=tc.metadata
        )
        for tc in payload.test_cases
    ]

    req = CreateEvaluationRunRequest(
        name=payload.name,
        kb_id=payload.kb_id,
        evaluator_type=payload.evaluator_type,
        threshold=payload.threshold,
        test_cases=test_cases,
        metrics=payload.metrics
    )

    run = await service.execute_run(org_id=ctx.org_id, request=req)
    return ApiResponse(data=_run_to_detail_out(run))


@router.get(
    "/runs",
    response_model=ApiResponse[List[EvaluationRunOut]],
    summary="List evaluation runs for organization",
)
async def list_evaluation_runs(
    ctx: OrgContextHeader,
    kb_id: Optional[str] = Query(None, description="Optional knowledge base ID filter"),
    limit: int = Query(50, ge=1, le=100),
    skip: int = Query(0, ge=0),
    service: EvaluationService = Depends(get_evaluation_service),
) -> ApiResponse[List[EvaluationRunOut]]:
    """List historical evaluation runs."""
    ctx.require_permission(Permission.VIEW_EVALUATION)
    runs = await service.list_runs(org_id=ctx.org_id, kb_id=kb_id, limit=limit, skip=skip)
    return ApiResponse(data=[_run_to_out(r) for r in runs])


@router.get(
    "/runs/{run_id}",
    response_model=ApiResponse[EvaluationRunDetailOut],
    summary="Get full diagnostic detail of an evaluation run",
)
async def get_evaluation_run(
    ctx: OrgContextHeader,
    run_id: str = Path(..., description="Evaluation Run ID"),
    service: EvaluationService = Depends(get_evaluation_service),
) -> ApiResponse[EvaluationRunDetailOut]:
    """Retrieve complete sample-level scores and reasoning explanations."""
    ctx.require_permission(Permission.VIEW_EVALUATION)
    run = await service.get_run(org_id=ctx.org_id, run_id=run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Evaluation run not found")
    return ApiResponse(data=_run_to_detail_out(run))


@router.delete(
    "/runs/{run_id}",
    response_model=ApiResponse[dict],
    summary="Delete an evaluation run record",
)
async def delete_evaluation_run(
    ctx: OrgContextHeader,
    run_id: str = Path(..., description="Evaluation Run ID"),
    service: EvaluationService = Depends(get_evaluation_service),
) -> ApiResponse[dict]:
    """Delete an evaluation run from MongoDB."""
    ctx.require_permission(Permission.RUN_EVALUATION)
    deleted = await service.delete_run(org_id=ctx.org_id, run_id=run_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Evaluation run not found")
    return ApiResponse(data={"deleted": True, "run_id": run_id})


@router.post(
    "/benchmark",
    response_model=ApiResponse[SampleResultOut],
    summary="Benchmark a single RAG sample on-the-fly",
)
async def benchmark_sample(
    payload: BenchmarkRequestSchema,
    ctx: OrgContextHeader,
    service: EvaluationService = Depends(get_evaluation_service),
) -> ApiResponse[SampleResultOut]:
    """Score a single sample on-the-fly without creating a persistent run record."""
    ctx.require_permission(Permission.RUN_EVALUATION)

    req = BenchmarkRequest(
        query=payload.query,
        contexts=payload.contexts,
        response=payload.response,
        ground_truth=payload.ground_truth,
        metrics=payload.metrics
    )

    res = await service.benchmark_sample(
        org_id=ctx.org_id,
        request=req,
        evaluator_type=payload.evaluator_type
    )

    metrics_dict = {
        m_name: MetricResultOut(
            metric_name=m_name,
            score=m_val.score,
            reasoning=m_val.reasoning,
            details=m_val.details or {}
        )
        for m_name, m_val in res.metrics.items()
    }

    sample_out = SampleResultOut(
        test_case_id=res.test_case_id,
        query=res.query,
        response=res.response,
        ground_truth=res.ground_truth,
        metrics=metrics_dict,
        passed=res.passed
    )
    return ApiResponse(data=sample_out)
