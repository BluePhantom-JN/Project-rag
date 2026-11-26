"""Abstract base interface for RAG evaluators."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional

from app.shared.models.evaluation import (
    EvaluationMetricType,
    EvaluationSampleResult,
    EvaluationTestCase,
)


class BaseEvaluator(ABC):
    """Abstract interface that all RAG evaluators must implement."""

    @abstractmethod
    async def evaluate_sample(
        self,
        test_case: EvaluationTestCase,
        metrics: Optional[List[EvaluationMetricType]] = None
    ) -> EvaluationSampleResult:
        """
        Evaluate a single RAG test sample across requested metrics.

        Parameters
        ----------
        test_case : EvaluationTestCase
            The sample containing query, retrieved contexts, generated response, and optional ground truth.
        metrics : Optional[List[EvaluationMetricType]]
            Specific metrics to calculate. If None, calculates all supported metrics.
        """
        pass

    async def evaluate_batch(
        self,
        test_cases: List[EvaluationTestCase],
        metrics: Optional[List[EvaluationMetricType]] = None
    ) -> List[EvaluationSampleResult]:
        """
        Evaluate a collection of test cases.
        Default implementation evaluates sequentially or in parallel.
        """
        results: List[EvaluationSampleResult] = []
        for sample in test_cases:
            res = await self.evaluate_sample(sample, metrics)
            results.append(res)
        return results
