"""Evaluator factory for creating evaluators by name."""

from __future__ import annotations

from app.modules.evaluation.evaluators.interface import BaseEvaluator
from app.modules.evaluation.evaluators.llm_judge_evaluator import LLMJudgeEvaluator
from app.modules.evaluation.evaluators.mock_evaluator import MockEvaluator
from app.modules.evaluation.evaluators.rule_based_evaluator import RuleBasedEvaluator


class EvaluatorFactory:
    """Factory creating BaseEvaluator instances."""

    @staticmethod
    def create(evaluator_type: str = "gemini") -> BaseEvaluator:
        eval_type = (evaluator_type or "gemini").lower()
        if eval_type in ("gemini", "llm", "llm_judge"):
            return LLMJudgeEvaluator()
        elif eval_type in ("rule", "rule_based", "deterministic"):
            return RuleBasedEvaluator()
        elif eval_type == "mock":
            return MockEvaluator()
        else:
            return RuleBasedEvaluator()
