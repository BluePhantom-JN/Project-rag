"""
Unit tests for deterministic RAG evaluation metrics.
"""

from __future__ import annotations

import pytest

from app.modules.evaluation.evaluators.rule_based_evaluator import RuleBasedEvaluator
from app.shared.models.evaluation import (
    EvaluationMetricType,
    EvaluationTestCase,
)


@pytest.fixture
def evaluator() -> RuleBasedEvaluator:
    return RuleBasedEvaluator()


@pytest.mark.asyncio
async def test_faithfulness_grounded_answer(evaluator: RuleBasedEvaluator):
    sample = EvaluationTestCase(
        test_case_id="tc-1",
        query="What is the data retention policy?",
        contexts=[
            "Enterprise data retention policy requires deleting inactive customer records after 90 days."
        ],
        response="Inactive customer records must be deleted after 90 days according to policy."
    )
    result = await evaluator.evaluate_sample(sample, [EvaluationMetricType.FAITHFULNESS])
    res = result.metrics[EvaluationMetricType.FAITHFULNESS.value]
    assert res.score >= 0.7
    assert "grounded in context" in res.reasoning


@pytest.mark.asyncio
async def test_faithfulness_ungrounded_hallucination(evaluator: RuleBasedEvaluator):
    sample = EvaluationTestCase(
        test_case_id="tc-2",
        query="What is the data retention policy?",
        contexts=[
            "Enterprise data retention policy requires deleting inactive customer records after 90 days."
        ],
        response="All financial transactions are stored indefinitely in cold quantum storage on Mars."
    )
    result = await evaluator.evaluate_sample(sample, [EvaluationMetricType.FAITHFULNESS])
    res = result.metrics[EvaluationMetricType.FAITHFULNESS.value]
    assert res.score < 0.3


@pytest.mark.asyncio
async def test_answer_relevance_on_topic(evaluator: RuleBasedEvaluator):
    sample = EvaluationTestCase(
        test_case_id="tc-3",
        query="How does multi-tenant data isolation work?",
        contexts=["Tenant context is derived from JWT and scoped at database query boundaries."],
        response="Multi-tenant data isolation works by enforcing tenant context from authenticated JWTs at repository boundaries."
    )
    result = await evaluator.evaluate_sample(sample, [EvaluationMetricType.ANSWER_RELEVANCE])
    res = result.metrics[EvaluationMetricType.ANSWER_RELEVANCE.value]
    assert res.score >= 0.6


@pytest.mark.asyncio
async def test_answer_relevance_off_topic(evaluator: RuleBasedEvaluator):
    sample = EvaluationTestCase(
        test_case_id="tc-4",
        query="How does multi-tenant data isolation work?",
        contexts=["Some document text here."],
        response="The weather in Hawaii is sunny and pleasant throughout the spring season."
    )
    result = await evaluator.evaluate_sample(sample, [EvaluationMetricType.ANSWER_RELEVANCE])
    res = result.metrics[EvaluationMetricType.ANSWER_RELEVANCE.value]
    assert res.score < 0.2


@pytest.mark.asyncio
async def test_context_precision_ranking_order(evaluator: RuleBasedEvaluator):
    # Sample A: Relevant chunk is at index 0 (rank 1)
    sample_top = EvaluationTestCase(
        test_case_id="tc-5a",
        query="Explain Qdrant vector indexing",
        contexts=[
            "Qdrant vector indexing configures collections with HNSW graphs and payload indexing.",
            "Vegetable gardening tips for beginners.",
            "A history of modern architecture."
        ],
        response="Qdrant vector indexing uses HNSW graphs.",
        ground_truth="Qdrant vector indexing configures collections with HNSW graphs."
    )
    res_top = await evaluator.evaluate_sample(sample_top, [EvaluationMetricType.CONTEXT_PRECISION])

    # Sample B: Relevant chunk is buried at index 2 (rank 3)
    sample_buried = EvaluationTestCase(
        test_case_id="tc-5b",
        query="Explain Qdrant vector indexing",
        contexts=[
            "Vegetable gardening tips for beginners.",
            "A history of modern architecture.",
            "Qdrant vector indexing configures collections with HNSW graphs and payload indexing."
        ],
        response="Qdrant vector indexing uses HNSW graphs.",
        ground_truth="Qdrant vector indexing configures collections with HNSW graphs."
    )
    res_buried = await evaluator.evaluate_sample(sample_buried, [EvaluationMetricType.CONTEXT_PRECISION])

    score_top = res_top.metrics[EvaluationMetricType.CONTEXT_PRECISION.value].score
    score_buried = res_buried.metrics[EvaluationMetricType.CONTEXT_PRECISION.value].score
    assert score_top > score_buried


@pytest.mark.asyncio
async def test_context_recall_full_coverage(evaluator: RuleBasedEvaluator):
    sample = EvaluationTestCase(
        test_case_id="tc-6",
        query="What are the key security principles?",
        contexts=[
            "Principle 1: Least privilege access must be enforced across all service APIs.",
            "Principle 2: Passwords must be hashed using direct bcrypt.",
            "Principle 3: Token refresh requires strict rotation and reuse detection."
        ],
        response="Security requires least privilege, bcrypt hashing, and refresh token rotation.",
        ground_truth="Least privilege access must be enforced. Passwords must be hashed using bcrypt. Token refresh requires rotation."
    )
    result = await evaluator.evaluate_sample(sample, [EvaluationMetricType.CONTEXT_RECALL])
    res = result.metrics[EvaluationMetricType.CONTEXT_RECALL.value]
    assert res.score >= 0.8


@pytest.mark.asyncio
async def test_citation_fidelity_valid_and_invalid(evaluator: RuleBasedEvaluator):
    # Valid citation [SOURCE_1] when 2 contexts exist
    sample_valid = EvaluationTestCase(
        test_case_id="tc-7a",
        query="What is the policy?",
        contexts=["Policy chunk 1", "Policy chunk 2"],
        response="The retention window is 90 days [SOURCE_1]."
    )
    res_valid = await evaluator.evaluate_sample(sample_valid, [EvaluationMetricType.CITATION_FIDELITY])
    assert res_valid.metrics[EvaluationMetricType.CITATION_FIDELITY.value].score == 1.0

    # Invalid citation [SOURCE_99] when only 2 contexts exist
    sample_invalid = EvaluationTestCase(
        test_case_id="tc-7b",
        query="What is the policy?",
        contexts=["Policy chunk 1", "Policy chunk 2"],
        response="The retention window is 90 days [SOURCE_99]."
    )
    res_invalid = await evaluator.evaluate_sample(sample_invalid, [EvaluationMetricType.CITATION_FIDELITY])
    assert res_invalid.metrics[EvaluationMetricType.CITATION_FIDELITY.value].score == 0.0
