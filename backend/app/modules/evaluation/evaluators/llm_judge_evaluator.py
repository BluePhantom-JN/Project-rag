"""
LLM-as-a-Judge Evaluator using Google Gemini API.

Leverages Gemini 2.0 Flash with structured JSON output to score
faithfulness, answer relevance, context precision, and context recall,
with graceful fallback to RuleBasedEvaluator on transient failures.
"""

from __future__ import annotations

import json
from typing import List, Optional

import structlog
from google import genai
from google.genai import types

from app.core.config import get_settings
from app.modules.evaluation.evaluators.interface import BaseEvaluator
from app.modules.evaluation.evaluators.rule_based_evaluator import RuleBasedEvaluator
from app.shared.models.evaluation import (
    EvaluationMetricResult,
    EvaluationMetricType,
    EvaluationSampleResult,
    EvaluationTestCase,
)

logger = structlog.get_logger(__name__)


PROMPT_TEMPLATES = {
    EvaluationMetricType.FAITHFULNESS: (
        "You are an expert AI evaluator assessing the FAITHFULNESS of a generated answer.\n"
        "Faithfulness measures whether every claim made in the answer is directly supported by the retrieved context.\n"
        "If the answer includes facts or figures NOT found in the context (hallucinations), the score must be penalized.\n\n"
        "Retrieved Context:\n{context}\n\n"
        "User Question:\n{query}\n\n"
        "Generated Answer:\n{response}\n\n"
        "Respond strictly with valid JSON with keys 'score' (float from 0.0 to 1.0) and 'reasoning' (brief string)."
    ),
    EvaluationMetricType.ANSWER_RELEVANCE: (
        "You are an expert AI evaluator assessing ANSWER RELEVANCE.\n"
        "Answer Relevance measures how directly and completely the answer addresses the user's question.\n"
        "Penalize answers that are evasive, incomplete, or go off on irrelevant tangents.\n\n"
        "User Question:\n{query}\n\n"
        "Generated Answer:\n{response}\n\n"
        "Respond strictly with valid JSON with keys 'score' (float from 0.0 to 1.0) and 'reasoning' (brief string)."
    ),
    EvaluationMetricType.CONTEXT_PRECISION: (
        "You are an expert AI evaluator assessing CONTEXT PRECISION.\n"
        "Context Precision measures whether the most useful and relevant chunks are ranked at the top.\n"
        "If chunk 1 is highly relevant to answering the question, precision is high.\n"
        "If the most relevant chunk is buried at the end, precision is lower.\n\n"
        "User Question:\n{query}\n\n"
        "Retrieved Chunks (in order of rank):\n{context}\n\n"
        "Respond strictly with valid JSON with keys 'score' (float from 0.0 to 1.0) and 'reasoning' (brief string)."
    ),
    EvaluationMetricType.CONTEXT_RECALL: (
        "You are an expert AI evaluator assessing CONTEXT RECALL.\n"
        "Context Recall measures whether the retrieved context contains all the necessary facts to fully answer the question.\n\n"
        "User Question:\n{query}\n\n"
        "Retrieved Context:\n{context}\n\n"
        "Reference Ground Truth:\n{ground_truth}\n\n"
        "Respond strictly with valid JSON with keys 'score' (float from 0.0 to 1.0) and 'reasoning' (brief string)."
    ),
}


class LLMJudgeEvaluator(BaseEvaluator):
    """Evaluates RAG quality using Google Gemini as a cross-verifying judge."""

    def __init__(self, model_name: Optional[str] = None):
        settings = get_settings()
        self.model_name = model_name or settings.default_llm_model
        api_key = settings.gemini_api_key or "dummy-key-for-test"
        self.client = genai.Client(api_key=api_key)
        self.fallback_evaluator = RuleBasedEvaluator()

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
            if m in PROMPT_TEMPLATES:
                metric_results[m.value] = await self._judge_metric(m, test_case)
            else:
                # Use rule-based evaluator for metrics not requiring LLM judge (e.g. citation fidelity)
                sample_res = await self.fallback_evaluator.evaluate_sample(test_case, [m])
                if m.value in sample_res.metrics:
                    metric_results[m.value] = sample_res.metrics[m.value]

        passed = all(res.score >= 0.7 for res in metric_results.values()) if metric_results else True

        return EvaluationSampleResult(
            test_case_id=test_case.test_case_id,
            query=test_case.query,
            response=test_case.response,
            ground_truth=test_case.ground_truth,
            metrics=metric_results,
            passed=passed
        )

    async def _judge_metric(
        self,
        metric: EvaluationMetricType,
        test_case: EvaluationTestCase
    ) -> EvaluationMetricResult:
        """Call Gemini LLM with structured JSON output to score a single metric."""
        context_str = "\n---\n".join(
            f"[Chunk {i+1}]: {c}" for i, c in enumerate(test_case.contexts)
        ) if test_case.contexts else "No context retrieved."

        prompt_tpl = PROMPT_TEMPLATES[metric]
        prompt = prompt_tpl.format(
            query=test_case.query,
            context=context_str,
            response=test_case.response,
            ground_truth=test_case.ground_truth or test_case.response
        )

        try:
            config = types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.0,
            )
            response = await self.client.aio.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=config,
            )

            raw_text = response.text or "{}"
            parsed = json.loads(raw_text)
            score = float(parsed.get("score", 0.5))
            score = max(0.0, min(1.0, score))
            reasoning = str(parsed.get("reasoning", "Score produced by LLM judge."))

            return EvaluationMetricResult(
                metric_name=metric,
                score=round(score, 3),
                reasoning=reasoning
            )

        except Exception as exc:
            logger.warning(
                "Gemini LLM judge evaluation failed; falling back to deterministic evaluator",
                metric=metric.value,
                error=str(exc)
            )
            fallback_res = await self.fallback_evaluator.evaluate_sample(test_case, [metric])
            if metric.value in fallback_res.metrics:
                return fallback_res.metrics[metric.value]

            return EvaluationMetricResult(
                metric_name=metric,
                score=0.5,
                reasoning=f"Evaluation failed: {exc}"
            )
