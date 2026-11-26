"""
API Schemas for Governance & Retention Policies.
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class UpdatePolicyRequest(BaseModel):
    name: Optional[str] = Field(default=None, max_length=100)
    document_retention_days: Optional[int] = Field(default=None, ge=7, le=3650)
    soft_delete_retention_days: Optional[int] = Field(default=None, ge=1, le=180)
    auto_purge_enabled: Optional[bool] = None
    pii_redaction_enforced: Optional[bool] = None
    prompt_injection_guard_enabled: Optional[bool] = None


class PolicyOut(BaseModel):
    id: str
    org_id: str
    name: str
    document_retention_days: int
    soft_delete_retention_days: int
    auto_purge_enabled: bool
    pii_redaction_enforced: bool
    prompt_injection_guard_enabled: bool
    updated_at: datetime


class PurgeResponse(BaseModel):
    purged_documents_count: int
    purged_chunks_count: int
    space_freed_bytes: int
    details: List[str]
