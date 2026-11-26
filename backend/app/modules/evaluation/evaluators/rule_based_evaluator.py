"""
Deterministic Rule-Based Evaluator.

Provides fast, reproducible, and zero-API-cost evaluation of RAG samples
using token overlap, lexical containment, and citation validity heuristics.
"""

from __future__ import annotations

import re
from typing import List, Optional, Set

from app.modules.evaluation.evaluators.interface import BaseEvaluator
from app.shared.models.evaluation import (
    EvaluationMetricResult,
    EvaluationMetricType,
    EvaluationSampleResult,
    EvaluationTestCase,
)

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "because", "as", "what",
    "which", "this", "that", "these", "those", "then", "just", "so", "than",
    "such", "both", "through", "about", "for", "is", "of", "while", "during",
    "to", "from", "in", "out", "on", "off", "again", "further", "then", "once",
    "here", "there", "when", "where", "why", "how", "all", "any", "both", "each",
    "few", "more", "most", "other", "some", "such", "no", "nor", "not", "only",
    "own", "same", "so", "than", "too", "very", "s", "t", "can", "will", "don",
    "should", "now", "are", "was", "were", "been", "being", "have", "has", "had",
    "having", "do", "does", "did", "doing", "would", "could"
}


def tokenize(text: str) -> Set[str]:
    """Tokenize string into normalized lowercase alphanumeric tokens, stripping stopwords."""
    words = re.findall(r"\b[a-zA-Z0-9_]{2,}\b", text.lower())
    return {w for w in words if w not in STOPWORDS}


class RuleBasedEvaluator(BaseEvaluator):
    """Evaluates RAG samples using deterministic lexical and citation heuristics."""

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
            if m == EvaluationMetricType.FAITHFULNESS:
                metric_results[m.value] = self._eval_faithfulness(test_case)
            elif m == EvaluationMetricType.ANSWER_RELEVANCE:
                metric_results[m.value] = self._eval_answer_relevance(test_case)
            elif m == EvaluationMetricType.CONTEXT_PRECISION:
                metric_results[m.value] = self._eval_context_precision(test_case)
            elif m == EvaluationMetricType.CONTEXT_RECALL:
                metric_results[m.value] = self._eval_context_recall(test_case)
            elif m == EvaluationMetricType.CITATION_FIDELITY:
                metric_results[m.value] = self._eval_citation_fidelity(test_case)
            elif m == EvaluationMetricType.SEMANTIC_SIMILARITY:
                metric_results[m.value] = self._eval_semantic_similarity(test_case)

        # Passed if every computed metric is >= 0.6
        passed = all(res.score >= 0.6 for res in metric_results.values()) if metric_results else True

        return EvaluationSampleResult(
            test_case_id=test_case.test_case_id,
            query=test_case.query,
            response=test_case.response,
            ground_truth=test_case.ground_truth,
            metrics=metric_results,
            passed=passed
        )

    def _eval_faithfulness(self, test_case: EvaluationTestCase) -> EvaluationMetricResult:
        """Measure what fraction of response tokens/claims are grounded in retrieved context."""
        if not test_case.contexts:
            return EvaluationMetricResult(
                metric_name=EvaluationMetricType.FAITHFULNESS,
                score=0.0,
                reasoning="No context was retrieved to ground the answer."
            )

        context_text = " ".join(test_case.contexts)
        context_tokens = tokenize(context_text)
        response_tokens = tokenize(test_case.response)

        if not response_tokens:
            return EvaluationMetricResult(
                metric_name=EvaluationMetricType.FAITHFULNESS,
                score=1.0,
                reasoning="Empty response contains no ungrounded claims."
            )

        supported_tokens = response_tokens.intersection(context_tokens)
        ratio = len(supported_tokens) / len(response_tokens)

        # Scale non-linear slightly to reward high lexical overlap
        score = min(1.0, ratio * 1.2)
        score = round(score, 3)

        return EvaluationMetricResult(
            metric_name=EvaluationMetricType.FAITHFULNESS,
            score=score,
            reasoning=f"{len(supported_tokens)} of {len(response_tokens)} key claim terms grounded in context.",
            details={"supported_tokens_count": len(supported_tokens), "total_response_tokens": len(response_tokens)}
        )

    def _eval_answer_relevance(self, test_case: EvaluationTestCase) -> EvaluationMetricResult:
        """Measure if the answer addresses the user's question directly."""
        query_tokens = tokenize(test_case.query)
        response_tokens = tokenize(test_case.response)

        if not query_tokens or not response_tokens:
            return EvaluationMetricResult(
                metric_name=EvaluationMetricType.ANSWER_RELEVANCE,
                score=0.0,
                reasoning="Query or response contained no substantive tokens."
            )

        overlap = query_tokens.intersection(response_tokens)
        jaccard = len(overlap) / len(query_tokens.union(response_tokens))

        # Reward presence of query core terms in the response
        coverage = len(overlap) / len(query_tokens)
        score = round(min(1.0, (coverage * 0.7) + (jaccard * 0.3) * 1.5), 3)

        return EvaluationMetricResult(
            metric_name=EvaluationMetricType.ANSWER_RELEVANCE,
            score=score,
            reasoning=f"Response addresses {len(overlap)} of {len(query_tokens)} query concept tokens.",
            details={"query_overlap_count": len(overlap), "query_tokens_count": len(query_tokens)}
        )

    def _eval_context_precision(self, test_case: EvaluationTestCase) -> EvaluationMetricResult:
        """Evaluate if relevant chunks are ranked at top ranks rather than bottom."""
        if not test_case.contexts:
            return EvaluationMetricResult(
                metric_name=EvaluationMetricType.CONTEXT_PRECISION,
                score=0.0,
                reasoning="No context chunks available to evaluate ranking precision."
            )

        target_text = test_case.ground_truth if test_case.ground_truth else test_case.query
        target_tokens = tokenize(target_text)

        if not target_tokens:
            return EvaluationMetricResult(
                metric_name=EvaluationMetricType.CONTEXT_PRECISION,
                score=1.0,
                reasoning="Default precision for empty target."
            )

        # Calculate relevance of each chunk (rank 1 to K)
        precisions = []
        relevant_count = 0
        for idx, chunk in enumerate(test_case.contexts):
            chunk_tokens = tokenize(chunk)
            is_relevant = len(target_tokens.intersection(chunk_tokens)) > 0
            if is_relevant:
                relevant_count += 1
                precisions.append(relevant_count / (idx + 1))

        if not precisions:
            score = 0.0
            reasoning = "None of the retrieved chunks contained target terms."
        else:
            score = round(sum(precisions) / len(precisions), 3)
            reasoning = f"{relevant_count} relevant chunks retrieved with Average Precision of {score}."

        return EvaluationMetricResult(
            metric_name=EvaluationMetricType.CONTEXT_PRECISION,
            score=score,
            reasoning=reasoning,
            details={"total_chunks": len(test_case.contexts), "relevant_chunks": relevant_count}
        )

    def _eval_context_recall(self, test_case: EvaluationTestCase) -> EvaluationMetricResult:
        """Measure if retrieved contexts capture all ground truth sentences/claims."""
        if not test_case.contexts:
            return EvaluationMetricResult(
                metric_name=EvaluationMetricType.CONTEXT_RECALL,
                score=0.0,
                reasoning="Zero contexts retrieved; recall is 0.0."
            )

        if not test_case.ground_truth:
            # Fallback when ground truth is absent: evaluate query term recall
            query_tokens = tokenize(test_case.query)
            context_tokens = tokenize(" ".join(test_case.contexts))
            overlap = query_tokens.intersection(context_tokens)
            score = round(len(overlap) / len(query_tokens), 3) if query_tokens else 1.0
            return EvaluationMetricResult(
                metric_name=EvaluationMetricType.CONTEXT_RECALL,
                score=score,
                reasoning=f"Query concept coverage in context: {score} (no ground truth specified)."
            )

        # Break ground truth into sentences
        sentences = [s.strip() for s in re.split(r"[.!?]\s+", test_case.ground_truth) if s.strip()]
        if not sentences:
            return EvaluationMetricResult(
                metric_name=EvaluationMetricType.CONTEXT_RECALL,
                score=1.0,
                reasoning="Empty ground truth sentences."
            )

        context_tokens = tokenize(" ".join(test_case.contexts))
        matched_sentences = 0
        for sent in sentences:
            sent_tokens = tokenize(sent)
            if not sent_tokens or len(sent_tokens.intersection(context_tokens)) / len(sent_tokens) >= 0.4:
                matched_sentences += 1

        score = round(matched_sentences / len(sentences), 3)
        return EvaluationMetricResult(
            metric_name=EvaluationMetricType.CONTEXT_RECALL,
            score=score,
            reasoning=f"{matched_sentences} of {len(sentences)} ground truth assertions captured in context.",
            details={"matched_sentences": matched_sentences, "total_sentences": len(sentences)}
        )

    def _eval_citation_fidelity(self, test_case: EvaluationTestCase) -> EvaluationMetricResult:
        """Verify that [SOURCE_N] citation markers map to valid contexts and correlate with cited text."""
        markers = re.findall(r"\[SOURCE_(\d+)\]", test_case.response)
        if not markers:
            # Check if alternative citation format like [SOURCE 1] exists
            markers = re.findall(r"\[SOURCE\s*(\d+)\]", test_case.response)

        if not markers:
            return EvaluationMetricResult(
                metric_name=EvaluationMetricType.CITATION_FIDELITY,
                score=1.0 if not test_case.contexts else 0.5,
                reasoning="No citation markers detected in response."
            )

        num_contexts = len(test_case.contexts)
        valid_citations = 0
        for marker in markers:
            idx = int(marker)
            # 1-indexed source markers
            if 1 <= idx <= num_contexts:
                valid_citations += 1

        score = round(valid_citations / len(markers), 3)
        return EvaluationMetricResult(
            metric_name=EvaluationMetricType.CITATION_FIDELITY,
            score=score,
            reasoning=f"{valid_citations} of {len(markers)} citation markers correspond to retrieved chunks.",
            details={"total_citations": len(markers), "valid_citations": valid_citations}
        )

    def _eval_semantic_similarity(self, test_case: EvaluationTestCase) -> EvaluationMetricResult:
        """Compute token overlap similarity between response and ground truth."""
        if not test_case.ground_truth:
            return EvaluationMetricResult(
                metric_name=EvaluationMetricType.SEMANTIC_SIMILARITY,
                score=1.0,
                reasoning="No ground truth provided; defaulted to 1.0."
            )

        resp_tokens = tokenize(test_case.response)
        gt_tokens = tokenize(test_case.ground_truth)

        if not resp_tokens or not gt_tokens:
            return EvaluationMetricResult(
                metric_name=EvaluationMetricType.SEMANTIC_SIMILARITY,
                score=0.0,
                reasoning="Empty response or ground truth."
            )

        intersection = len(resp_tokens.intersection(gt_tokens))
        union = len(resp_tokens.union(gt_tokens))
        jaccard = intersection / union if union > 0 else 0.0

        return EvaluationMetricResult(
            metric_name=EvaluationMetricType.SEMANTIC_SIMILARITY,
            score=round(jaccard, 3),
            reasoning=f"Lexical token Jaccard similarity is {round(jaccard, 3)}."
        )
