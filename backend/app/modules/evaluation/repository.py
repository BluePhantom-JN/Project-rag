"""MongoDB repository for evaluation runs and datasets with strict multi-tenant scoping."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from motor.motor_asyncio import AsyncIOMotorCollection

from app.infrastructure.mongodb.client import get_mongo_client
from app.shared.models.evaluation import EvaluationRun, EvaluationRunStatus


class EvaluationRepository:
    """Repository managing persistence of EvaluationRun records."""

    def __init__(self, collection: Optional[AsyncIOMotorCollection] = None):
        self._collection = collection

    @property
    def collection(self) -> AsyncIOMotorCollection:
        if self._collection is None:
            self._collection = get_mongo_client().get_collection("evaluation_runs")
        return self._collection

    async def save_run(self, run: EvaluationRun) -> EvaluationRun:
        """Upsert evaluation run document."""
        doc = run.model_dump()
        if isinstance(doc.get("created_at"), datetime):
            doc["created_at"] = doc["created_at"].isoformat()
        if isinstance(doc.get("completed_at"), datetime):
            doc["completed_at"] = doc["completed_at"].isoformat()

        await self.collection.update_one(
            {"org_id": run.org_id, "run_id": run.run_id},
            {"$set": doc},
            upsert=True
        )
        return run

    async def get_run(self, org_id: str, run_id: str) -> Optional[EvaluationRun]:
        """Fetch single run by ID scoped to tenant."""
        doc = await self.collection.find_one({"org_id": org_id, "run_id": run_id})
        if not doc:
            return None
        doc.pop("_id", None)
        return EvaluationRun(**doc)

    async def list_runs(
        self,
        org_id: str,
        kb_id: Optional[str] = None,
        limit: int = 50,
        skip: int = 0
    ) -> List[EvaluationRun]:
        """List evaluation runs for tenant with optional kb_id filter."""
        query: Dict[str, Any] = {"org_id": org_id}
        if kb_id:
            query["kb_id"] = kb_id

        cursor = self.collection.find(query).sort("created_at", -1).skip(skip).limit(limit)
        results: List[EvaluationRun] = []
        async for doc in cursor:
            doc.pop("_id", None)
            results.append(EvaluationRun(**doc))
        return results

    async def update_run_status(
        self,
        org_id: str,
        run_id: str,
        status: EvaluationRunStatus,
        aggregate_scores: Optional[Dict[str, float]] = None,
        sample_results: Optional[List[Any]] = None,
        passed_samples: Optional[int] = None,
        pass_rate: Optional[float] = None,
        error_message: Optional[str] = None
    ) -> Optional[EvaluationRun]:
        """Update run completion status and metrics."""
        update_fields: Dict[str, Any] = {"status": status.value}
        if status in (EvaluationRunStatus.COMPLETED, EvaluationRunStatus.FAILED):
            update_fields["completed_at"] = datetime.now(timezone.utc).isoformat()
        if aggregate_scores is not None:
            update_fields["aggregate_scores"] = aggregate_scores
        if sample_results is not None:
            update_fields["sample_results"] = [
                s.model_dump() if hasattr(s, "model_dump") else s for s in sample_results
            ]
        if passed_samples is not None:
            update_fields["passed_samples"] = passed_samples
        if pass_rate is not None:
            update_fields["pass_rate"] = pass_rate
        if error_message is not None:
            update_fields["error_message"] = error_message

        result = await self.collection.find_one_and_update(
            {"org_id": org_id, "run_id": run_id},
            {"$set": update_fields},
            return_document=True
        )
        if not result:
            return None
        result.pop("_id", None)
        return EvaluationRun(**result)

    async def delete_run(self, org_id: str, run_id: str) -> bool:
        """Delete an evaluation run."""
        res = await self.collection.delete_one({"org_id": org_id, "run_id": run_id})
        return res.deleted_count > 0
