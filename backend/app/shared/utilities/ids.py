"""
Shared utilities — ID generation and deterministic UUID construction.

WHY UUID5 for chunk IDs?
=========================
UUID5 is a deterministic UUID derived from a namespace + name via SHA-1 hash.
Given the same inputs, UUID5 always produces the same output.

For EKIP, chunk point IDs in Qdrant are computed as:
    UUID5(NAMESPACE, f"{org_id}:{kb_id}:{doc_id}:{chunk_index}:{processing_version}")

This means:
  1. IDEMPOTENCY — if we re-run embedding for the same chunk, the Qdrant
     upsert overwrites the existing point rather than creating a duplicate.
  2. TRACEABILITY — given a chunk_index and doc_id, we can compute the
     Qdrant point ID without a database lookup.
  3. DETERMINISM — no random element means reprocessing is predictable.

For user-facing IDs (user_id, org_id, doc_id), we use UUID4 (random) to
prevent ID guessing attacks.
"""

from __future__ import annotations

import uuid


def generate_id(prefix: str | None = None) -> str:
    """Generate a random UUID4 string with optional prefix. Use for user-facing entity IDs."""
    uid = str(uuid.uuid4())
    return f"{prefix}_{uid}" if prefix else uid


def deterministic_chunk_id(
    org_id: str,
    kb_id: str,
    doc_id: str,
    chunk_index: int,
    processing_version: int,
) -> str:
    """
    Generate a deterministic UUID5 for a Qdrant vector point.

    The same inputs always produce the same ID — enabling idempotent upserts.
    """
    name = f"{org_id}:{kb_id}:{doc_id}:{chunk_index}:{processing_version}"
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, name))


def qdrant_collection_name(org_id: str, kb_id: str) -> str:
    """
    Build the Qdrant collection name for a knowledge base.

    Convention: ekip_{org_id}_{kb_id}
    Underscores replace hyphens for Qdrant naming compatibility.
    """
    safe_org = org_id.replace("-", "_")
    safe_kb = kb_id.replace("-", "_")
    return f"ekip_{safe_org}_{safe_kb}"
