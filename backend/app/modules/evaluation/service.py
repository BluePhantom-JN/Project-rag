"""
Evaluation Service orchestrating benchmark runs and metrics calculation.
"""

from __future__ import annotations

from typing import Dict, List, Optional

import structlog

from app.infrastructure.observability.metrics import record_eval_metric
from app.modules.evaluation.evaluators.factory import EvaluatorFactory
from app.modules.evaluation.repository import EvaluationRepository
from app.shared.models.evaluation import (
    BenchmarkRequest,
    CreateEvaluationRunRequest,
    EvaluationMetricType,
    EvaluationRun,
    EvaluationRunStatus,
    EvaluationSampleResult,
    EvaluationTestCase,
)
from app.shared.utilities.ids import generate_id

logger = structlog.get_logger(__name__)


class EvaluationService:
    """Service orchestrating RAG evaluation benchmarks and metrics aggregation."""

    def __init__(self, repository: Optional[EvaluationRepository] = None):
        self.repo = repository or EvaluationRepository()

    async def execute_run(
        self,
        org_id: str,
        request: CreateEvaluationRunRequest
    ) -> EvaluationRun:
        """Execute a full evaluation benchmark across multiple test cases."""
        run_id = generate_id("run")
        evaluator = EvaluatorFactory.create(request.evaluator_type)

        run = EvaluationRun(
            run_id=run_id,
            org_id=org_id,
            kb_id=request.kb_id,
            name=request.name,
            status=EvaluationRunStatus.RUNNING,
            evaluator_type=request.evaluator_type,
            total_samples=len(request.test_cases),
            threshold=request.threshold
        )
        await self.repo.save_run(run)

        logger.info(
            "Starting RAG evaluation benchmark run",
            run_id=run_id,
            org_id=org_id,
            total_samples=len(request.test_cases),
            evaluator=request.evaluator_type
        )

        try:
            sample_results: List[EvaluationSampleResult] = []
            for test_case in request.test_cases:
                sample_res = await evaluator.evaluate_sample(test_case, request.metrics)
                # Re-evaluate sample pass flag based on requested run threshold
                sample_passed = all(
                    m.score >= request.threshold for m in sample_res.metrics.values()
                ) if sample_res.metrics else True
                sample_res.passed = sample_passed
                sample_results.append(sample_res)

                # Record Prometheus metrics per sample
                for m_name, m_val in sample_res.metrics.items():
                    record_eval_metric(org_id, m_name, m_val.score)

            # Compute aggregate mean score per metric
            metric_sums: Dict[str, float] = {}
            metric_counts: Dict[str, int] = {}
            passed_samples = 0

            for s in sample_results:
                if s.passed:
                    passed_samples += 1
                for m_name, m_val in s.metrics.items():
                    metric_sums[m_name] = metric_sums.get(m_name, 0.0) + m_val.score
                    metric_counts[m_name] = metric_counts.get(m_name, 0) + 1

            aggregate_scores = {
                m_name: round(metric_sums[m_name] / metric_counts[m_name], 3)
                for m_name in metric_sums
            }

            total = len(sample_results)
            pass_rate = round(passed_samples / total, 3) if total > 0 else 0.0

            completed_run = await self.repo.update_run_status(
                org_id=org_id,
                run_id=run_id,
                status=EvaluationRunStatus.COMPLETED,
                aggregate_scores=aggregate_scores,
                sample_results=sample_results,
                passed_samples=passed_samples,
                pass_rate=pass_rate
            )

            logger.info(
                "RAG evaluation benchmark completed",
                run_id=run_id,
                pass_rate=pass_rate,
                aggregates=aggregate_scores
            )
            return completed_run or run

        except Exception as exc:
            logger.error("RAG evaluation run failed", run_id=run_id, error=str(exc))
            failed_run = await self.repo.update_run_status(
                org_id=org_id,
                run_id=run_id,
                status=EvaluationRunStatus.FAILED,
                error_message=str(exc)
            )
            return failed_run or run

    async def benchmark_sample(
        self,
        org_id: str,
        request: BenchmarkRequest,
        evaluator_type: str = "gemini"
    ) -> EvaluationSampleResult:
        """On-the-fly single sample benchmarking."""
        evaluator = EvaluatorFactory.create(evaluator_type)
        test_case = EvaluationTestCase(
            test_case_id=generate_id("tc"),
            query=request.query,
            contexts=request.contexts,
            response=request.response,
            ground_truth=request.ground_truth
        )

        result = await evaluator.evaluate_sample(test_case, request.metrics)
        for m_name, m_val in result.metrics.items():
            record_eval_metric(org_id, m_name, m_val.score)

        return result

    async def get_run(self, org_id: str, run_id: str) -> Optional[EvaluationRun]:
        return await self.repo.get_run(org_id, run_id)

    async def list_runs(
        self,
        org_id: str,
        kb_id: Optional[str] = None,
        limit: int = 50,
        skip: int = 0
    ) -> List[EvaluationRun]:
        return await self.repo.list_runs(org_id, kb_id, limit, skip)

    async def delete_run(self, org_id: str, run_id: str) -> bool:
        return await self.repo.delete_run(org_id, run_id)
