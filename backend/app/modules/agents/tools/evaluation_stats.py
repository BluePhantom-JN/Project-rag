"""
Enterprise Tool: Evaluation & Quality Benchmark Metrics.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from app.modules.agents.schemas import ToolDefinition, ToolExecutionResult, ToolParameter
from app.modules.agents.tools.base import BaseTool
from app.modules.evaluation.repository import EvaluationRepository


class EvaluationStatsTool(BaseTool):
    """Summarizes RAG Triad evaluation metrics and benchmark pass rates."""

    def __init__(self, eval_repo: Optional[EvaluationRepository] = None) -> None:
        self.eval_repo = eval_repo or EvaluationRepository()

    @property
    def name(self) -> str:
        return "evaluation_stats"

    @property
    def description(self) -> str:
        return (
            "Retrieves historical evaluation runs, average faithfulness, answer relevance, "
            "context precision, context recall, and test case pass rates."
        )

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=self.name,
            description=self.description,
            parameters=[
                ToolParameter(
                    name="kb_id",
                    type="string",
                    description="Knowledge Base ID to inspect (optional, inspects all if omitted).",
                    required=False
                ),
                ToolParameter(
                    name="limit",
                    type="integer",
                    description="Number of recent evaluation runs to aggregate (default 5).",
                    required=False
                )
            ]
        )

    async def execute(self, params: Dict[str, Any], context: Dict[str, Any]) -> ToolExecutionResult:
        org_id = context.get("org_id")
        kb_id = params.get("kb_id") or context.get("kb_id")
        limit = int(params.get("limit", 5))

        if not org_id:
            return ToolExecutionResult(
                tool_name=self.name,
                success=False,
                output=None,
                error="Tenant context 'org_id' is missing."
            )

        runs = await self.eval_repo.find_by_org(org_id=org_id, kb_id=kb_id, limit=limit)
        if not runs:
            return ToolExecutionResult(
                tool_name=self.name,
                success=True,
                output={
                    "total_runs": 0,
                    "message": "No evaluation runs recorded yet for this scope."
                }
            )

        total_runs = len(runs)
        avg_pass_rate = sum(r.pass_rate for r in runs) / total_runs

        durations = [
            (r.completed_at - r.created_at).total_seconds()
            for r in runs
            if r.completed_at and r.created_at
        ]
        avg_duration = sum(durations) / len(durations) if durations else 0.0

        # Aggregate metric scores
        metric_sums: Dict[str, float] = {}
        metric_counts: Dict[str, int] = {}

        for run in runs:
            for metric, score in run.aggregate_scores.items():
                metric_sums[metric] = metric_sums.get(metric, 0.0) + score
                metric_counts[metric] = metric_counts.get(metric, 0) + 1

        avg_metrics = {
            metric: round(metric_sums[metric] / metric_counts[metric], 4)
            for metric in metric_sums
        }

        output_data = {
            "total_runs_analyzed": total_runs,
            "average_pass_rate": round(avg_pass_rate, 4),
            "average_duration_seconds": round(avg_duration, 2),
            "aggregate_metrics": avg_metrics,
            "latest_run": {
                "id": runs[0].run_id,
                "name": runs[0].name,
                "status": str(runs[0].status),
                "created_at": runs[0].created_at.isoformat() if runs[0].created_at else None,
                "scores": runs[0].aggregate_scores
            }
        }

        return ToolExecutionResult(
            tool_name=self.name,
            success=True,
            output=output_data
        )
