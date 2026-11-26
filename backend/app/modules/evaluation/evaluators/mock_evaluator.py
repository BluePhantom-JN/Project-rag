"""
Deterministic Mock Evaluator for test suites.
"""

from __future__ import annotations

from typing import List, Optional

from app.modules.evaluation.evaluators.interface import BaseEvaluator
from app.shared.models.evaluation import (
    EvaluationMetricResult,
    EvaluationMetricType,
    EvaluationSampleResult,
    EvaluationTestCase,
)


class MockEvaluator(BaseEvaluator):
    """Predictable evaluator for unit and integration testing."""

    def __init__(self, fixed_score: float = 0.85):
        self.fixed_score = fixed_score

    async def evaluate_sample(
        self,
        test_case: EvaluationTestCase,
        metrics: Optional[List[EvaluationMetricType]] = None
    ) -> EvaluationSampleResult:
        metrics_to_run = metrics or [
            EvaluationMetricType.FAITHFULNESS,
            EvaluationMetricType.ANSWER_RELEVANCE,
            EvaluationMetricType.CONTEXT_PRECISION,
            EvaluationMetricType.CONTEXT_RECALL,
            EvaluationMetricType.CITATION_FIDELITY,
        ]

        metric_results = {}
        for m in metrics_to_run:
            metric_results[m.value] = EvaluationMetricResult(
                metric_name=m,
                score=self.fixed_score,
                reasoning=f"Mock evaluation passed with calibrated score {self.fixed_score}."
            )

        return EvaluationSampleResult(
            test_case_id=test_case.test_case_id,
            query=test_case.query,
            response=test_case.response,
            ground_truth=test_case.ground_truth,
            metrics=metric_results,
            passed=self.fixed_score >= 0.7
        )
