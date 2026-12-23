"""
MongoDB repository for Audit Events.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from pymongo import DESCENDING

from app.infrastructure.mongodb.base_repository import BaseRepository
from app.modules.audit.models import AuditEvent


class AuditRepository(BaseRepository[AuditEvent]):
    """Data access repository for audit trail logs."""

    def __init__(self) -> None:
        super().__init__("audit_events", AuditEvent)

    async def log_event(self, event: AuditEvent) -> AuditEvent:
        """Insert a single audit record."""
        await self.collection.insert_one(self._model_to_doc(event))
        return event

    async def query_logs(
        self,
        org_id: str,
        user_id: Optional[str] = None,
        action: Optional[str] = None,
        resource_type: Optional[str] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> List[AuditEvent]:
        """Query audit events with tenant isolation and compound filters."""
        query: Dict[str, Any] = {"org_id": org_id}

        if user_id:
            query["user_id"] = user_id
        if action:
            query["action"] = action
        if resource_type:
            query["resource_type"] = resource_type

        if from_date or to_date:
            date_filter: Dict[str, Any] = {}
            if from_date:
                date_filter["$gte"] = from_date
            if to_date:
                date_filter["$lte"] = to_date
            query["timestamp"] = date_filter

        return await self.find_many(
            filter_=query,
            skip=skip,
            limit=limit,
            sort=[("timestamp", DESCENDING)]
        )

    async def count_logs(
        self,
        org_id: str,
        user_id: Optional[str] = None,
        action: Optional[str] = None,
        resource_type: Optional[str] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
    ) -> int:
        """Count total matching audit records for pagination."""
        query: Dict[str, Any] = {"org_id": org_id}

        if user_id:
            query["user_id"] = user_id
        if action:
            query["action"] = action
        if resource_type:
            query["resource_type"] = resource_type

        if from_date or to_date:
            date_filter: Dict[str, Any] = {}
            if from_date:
                date_filter["$gte"] = from_date
            if to_date:
                date_filter["$lte"] = to_date
            query["timestamp"] = date_filter

        return await self.count(query)


# Re-export AuditService for backwards compatibility with earlier module stubs
from app.modules.audit.service import AuditService  # noqa: E402

