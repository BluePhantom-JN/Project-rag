"""
Audit Logging Domain Models.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field

from app.shared.utilities.ids import generate_id


class AuditAction(StrEnum):
    """Categorized enterprise audit actions."""
    # Auth actions
    AUTH_LOGIN = "auth.login"
    AUTH_LOGOUT = "auth.logout"
    AUTH_REFRESH = "auth.refresh"
    AUTH_FAILED = "auth.failed"

    # Knowledge Base actions
    KB_CREATE = "kb.create"
    KB_UPDATE = "kb.update"
    KB_DELETE = "kb.delete"

    # Document actions
    DOCUMENT_UPLOAD = "document.upload"
    DOCUMENT_DELETE = "document.delete"
    DOCUMENT_REPROCESS = "document.reprocess"

    # Query & Retrieval actions
    QUERY_EXECUTE = "query.execute"
    AGENT_CHAT = "agent.chat"
    TOOL_EXECUTE = "tool.execute"

    # Evaluation actions
    EVALUATION_RUN = "evaluation.run"

    # Governance & Security actions
    GOVERNANCE_UPDATE = "governance.update"
    RETENTION_PURGE = "retention.purge"
    SECURITY_THREAT_BLOCKED = "security.threat_blocked"
    PII_REDACTED = "security.pii_redacted"


class AuditEvent(BaseModel):
    """Structured audit record persisted to the audit collection."""
    id: str = Field(default_factory=generate_id)
    org_id: str
    user_id: Optional[str] = None
    action: str
    resource_type: Optional[str] = None
    resource_id: Optional[str] = None
    status: str = "success"  # "success", "failed", "blocked"
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    details: Dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
