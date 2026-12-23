"""
Audit Service coordinating security event logging and audit queries.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Dict, List, Optional, Tuple
import structlog

from app.modules.audit.models import AuditEvent
from app.modules.audit.repository import AuditRepository
from app.shared.utilities.ids import generate_id

logger = structlog.get_logger(__name__)


class AuditService:
    """Manages audit trail ingestion and retrieval."""

    def __init__(self, repo: Optional[AuditRepository] = None) -> None:
        self.repo = repo or AuditRepository()

    async def record_event(
        self,
        org_id: str,
        action: str,
        user_id: Optional[str] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        status: str = "success",
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> AuditEvent:
        """
        Record and persist a structured security audit event.
        """
        event = AuditEvent(
            id=generate_id(),
            org_id=org_id,
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            status=status,
            ip_address=ip_address,
            user_agent=user_agent,
            details=details or {},
            timestamp=datetime.now(UTC),
        )

        try:
            saved = await self.repo.log_event(event)
            logger.info(
                "audit_event_logged",
                action=action,
                org_id=org_id,
                user_id=user_id,
                status=status
            )
            return saved
        except Exception as exc:
            logger.error("failed_to_log_audit_event", error=str(exc), action=action)
            # In fail-safe mode, return unsaved event object rather than breaking primary workflow
            return event

    async def log(
        self,
        action: Any,
        *,
        org_id: Optional[str] = None,
        outcome: Any = "success",
        **kwargs: Any,
    ) -> AuditEvent:
        """
        Convenience wrapper used by domain services: accepts enum action/outcome
        and an optional org_id (e.g. failed logins have no org context).
        """
        return await self.record_event(
            org_id=org_id or "",
            action=getattr(action, "value", action),
            status=getattr(outcome, "value", outcome),
            **kwargs,
        )

    async def query_audit_logs(
        self,
        org_id: str,
        user_id: Optional[str] = None,
        action: Optional[str] = None,
        resource_type: Optional[str] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Tuple[List[AuditEvent], int]:
        """
        Retrieve paginated audit trail logs.
        """
        skip = (page - 1) * page_size
        items = await self.repo.query_logs(
            org_id=org_id,
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            from_date=from_date,
            to_date=to_date,
            skip=skip,
            limit=page_size,
        )
        total = await self.repo.count_logs(
            org_id=org_id,
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            from_date=from_date,
            to_date=to_date,
        )
        return items, total
