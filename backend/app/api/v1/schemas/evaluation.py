"""
Pydantic Schemas for Evaluation API Endpoints.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.shared.models.evaluation import EvaluationMetricType


class TestCaseIn(BaseModel):
    test_case_id: Optional[str] = None
    query: str = Field(..., min_length=1)
    contexts: List[str] = Field(default_factory=list)
    response: str = Field(..., min_length=1)
    ground_truth: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class CreateEvaluationRunSchema(BaseModel):
    name: str = Field(default="RAG Benchmark Run", max_length=150)
    kb_id: Optional[str] = None
    evaluator_type: str = Field(default="gemini", description="'gemini', 'rule_based', or 'mock'")
    threshold: float = Field(default=0.7, ge=0.0, le=1.0)
    test_cases: List[TestCaseIn]
    metrics: Optional[List[EvaluationMetricType]] = None


class BenchmarkRequestSchema(BaseModel):
    query: str = Field(..., min_length=1)
    contexts: List[str] = Field(default_factory=list)
    response: str = Field(..., min_length=1)
    ground_truth: Optional[str] = None
    metrics: Optional[List[EvaluationMetricType]] = None
    evaluator_type: str = Field(default="gemini")


class MetricResultOut(BaseModel):
    metric_name: str
    score: float
    reasoning: str
    details: Dict[str, Any] = Field(default_factory=dict)


class SampleResultOut(BaseModel):
    test_case_id: str
    query: str
    response: str
    ground_truth: Optional[str] = None
    metrics: Dict[str, MetricResultOut]
    passed: bool


class EvaluationRunOut(BaseModel):
    run_id: str
    org_id: str
    kb_id: Optional[str] = None
    name: str
    status: str
    evaluator_type: str
    total_samples: int
    passed_samples: int
    pass_rate: float
    threshold: float
    aggregate_scores: Dict[str, float]
    created_at: datetime
    completed_at: Optional[datetime] = None


class EvaluationRunDetailOut(EvaluationRunOut):
    sample_results: List[SampleResultOut] = Field(default_factory=list)
    error_message: Optional[str] = None
