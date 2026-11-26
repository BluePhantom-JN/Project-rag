"""
Evaluation data models and schemas for EKIP.

Defines schemas for evaluation test cases, metric results, evaluation runs,
and benchmarking datasets.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class EvaluationMetricType(StrEnum):
    FAITHFULNESS = "faithfulness"
    ANSWER_RELEVANCE = "answer_relevance"
    CONTEXT_PRECISION = "context_precision"
    CONTEXT_RECALL = "context_recall"
    CITATION_FIDELITY = "citation_fidelity"
    SEMANTIC_SIMILARITY = "semantic_similarity"


class EvaluationRunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class EvaluationTestCase(BaseModel):
    """A single evaluation sample representing a RAG interaction."""
    test_case_id: str = Field(description="Unique sample identifier")
    query: str = Field(description="User question")
    contexts: List[str] = Field(default_factory=list, description="Retrieved context chunks")
    response: str = Field(description="Generated answer from RAG pipeline")
    ground_truth: Optional[str] = Field(default=None, description="Reference ground truth answer")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Arbitrary metadata (e.g. kb_id, doc_ids)")


class EvaluationMetricResult(BaseModel):
    """Result for a single metric on a single test sample."""
    metric_name: EvaluationMetricType
    score: float = Field(ge=0.0, le=1.0, description="Normalized score between 0.0 and 1.0")
    reasoning: str = Field(default="", description="Explanatory rationale from judge")
    details: Dict[str, Any] = Field(default_factory=dict, description="Auxiliary diagnostic data")


class EvaluationSampleResult(BaseModel):
    """Comprehensive evaluation results for a single test case."""
    test_case_id: str
    query: str
    response: str
    ground_truth: Optional[str] = None
    metrics: Dict[str, EvaluationMetricResult] = Field(default_factory=dict)
    passed: bool = Field(default=True, description="Whether sample met minimum threshold across all metrics")


class EvaluationRun(BaseModel):
    """Stored record of an evaluation execution run across a benchmark dataset."""
    run_id: str = Field(description="Unique evaluation run identifier")
    org_id: str = Field(description="Tenant organization ID")
    kb_id: Optional[str] = Field(default=None, description="Associated knowledge base ID if applicable")
    name: str = Field(default="RAG Benchmark Run", description="Descriptive name of the run")
    status: EvaluationRunStatus = Field(default=EvaluationRunStatus.PENDING)
    evaluator_type: str = Field(default="gemini", description="Evaluator engine used (gemini, rule_based, mock)")
    total_samples: int = Field(default=0)
    passed_samples: int = Field(default=0)
    pass_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    threshold: float = Field(default=0.7, description="Passing threshold for scores")
    aggregate_scores: Dict[str, float] = Field(
        default_factory=dict,
        description="Mean score per metric across all samples"
    )
    sample_results: List[EvaluationSampleResult] = Field(default_factory=list)
    error_message: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None


class BenchmarkRequest(BaseModel):
    """Request to benchmark a single RAG sample on-the-fly."""
    query: str
    contexts: List[str]
    response: str
    ground_truth: Optional[str] = None
    metrics: Optional[List[EvaluationMetricType]] = None


class CreateEvaluationRunRequest(BaseModel):
    """Request to launch a full evaluation run across multiple test cases."""
    name: str = Field(default="RAG Quality Benchmark")
    kb_id: Optional[str] = None
    evaluator_type: str = Field(default="gemini", description="'gemini', 'rule_based', or 'mock'")
    threshold: float = Field(default=0.7, ge=0.0, le=1.0)
    test_cases: List[EvaluationTestCase]
    metrics: Optional[List[EvaluationMetricType]] = None
