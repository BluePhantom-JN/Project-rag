"""
Governance & Data Retention Domain Models.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import List, Optional
from pydantic import BaseModel, Field

from app.shared.utilities.ids import generate_id


class RetentionPolicy(BaseModel):
    """Organization-level data governance and retention policy."""
    id: str = Field(default_factory=generate_id)
    org_id: str
    name: str = "Enterprise Compliance Policy"
    document_retention_days: int = Field(default=365, ge=7, le=3650)
    soft_delete_retention_days: int = Field(default=30, ge=1, le=180)
    auto_purge_enabled: bool = False
    pii_redaction_enforced: bool = True
    prompt_injection_guard_enabled: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class PurgeResult(BaseModel):
    """Outcome of retention cycle cleanup."""
    purged_documents_count: int = 0
    purged_chunks_count: int = 0
    space_freed_bytes: int = 0
    details: List[str] = Field(default_factory=list)
