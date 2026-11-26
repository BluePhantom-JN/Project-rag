"""
Enterprise Tool: Knowledge Base & Document Statistics.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from app.modules.agents.schemas import ToolDefinition, ToolExecutionResult, ToolParameter
from app.modules.agents.tools.base import BaseTool
from app.modules.documents.repository import DocumentRepository
from app.modules.knowledge_bases.repository import KBRepository


class DocumentStatsTool(BaseTool):
    """Queries and computes aggregate statistics for knowledge bases and documents."""

    def __init__(
        self,
        doc_repo: Optional[DocumentRepository] = None,
        kb_repo: Optional[KBRepository] = None
    ) -> None:
        self.doc_repo = doc_repo or DocumentRepository()
        self.kb_repo = kb_repo or KBRepository()

    @property
    def name(self) -> str:
        return "document_stats"

    @property
    def description(self) -> str:
        return (
            "Provides knowledge base operational metrics including total document count, "
            "indexed chunks, storage size, and processing status breakdown."
        )

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=self.name,
            description=self.description,
            parameters=[
                ToolParameter(
                    name="kb_id",
                    type="string",
                    description="The unique Knowledge Base identifier to analyze.",
                    required=True
                )
            ]
        )

    async def execute(self, params: Dict[str, Any], context: Dict[str, Any]) -> ToolExecutionResult:
        kb_id = params.get("kb_id") or context.get("kb_id")
        org_id = context.get("org_id")

        if not kb_id:
            return ToolExecutionResult(
                tool_name=self.name,
                success=False,
                output=None,
                error="Parameter 'kb_id' is required."
            )

        if not org_id:
            return ToolExecutionResult(
                tool_name=self.name,
                success=False,
                output=None,
                error="Tenant context 'org_id' is missing."
            )

        kb = await self.kb_repo.find_by_id_and_org(kb_id=kb_id, org_id=org_id)
        if not kb:
            return ToolExecutionResult(
                tool_name=self.name,
                success=False,
                output=None,
                error=f"Knowledge base '{kb_id}' not found in organization '{org_id}'."
            )

        docs = await self.doc_repo.find_by_kb(kb_id=kb_id, org_id=org_id, limit=200)
        total_docs = len(docs)
        total_chunks = sum(doc.total_chunks or 0 for doc in docs)
        total_bytes = sum(doc.file_size_bytes or 0 for doc in docs)

        status_counts: Dict[str, int] = {}
        type_counts: Dict[str, int] = {}

        for doc in docs:
            status_counts[doc.processing_status] = status_counts.get(doc.processing_status, 0) + 1
            file_type_val = doc.file_type.value if hasattr(doc.file_type, "value") else str(doc.file_type)
            type_counts[file_type_val] = type_counts.get(file_type_val, 0) + 1

        stats_data = {
            "kb_id": kb_id,
            "kb_name": kb.name,
            "total_documents": total_docs,
            "total_chunks": total_chunks,
            "total_size_mb": round(total_bytes / (1024 * 1024), 2),
            "status_breakdown": status_counts,
            "file_types": type_counts,
            "vector_dimension": kb.embedding_dimensions,
        }

        return ToolExecutionResult(
            tool_name=self.name,
            success=True,
            output=stats_data
        )
