"""
MongoDB repositories for Documents, Chunks, and Ingestion Jobs.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pymongo import ASCENDING, DESCENDING

from app.core.constants import DocumentStatus, FileType, IngestionStage
from app.infrastructure.mongodb.base_repository import BaseRepository
from app.shared.models.document import Chunk, Document, IngestionJob
from app.shared.utilities.ids import generate_id


class DocumentRepository(BaseRepository[Document]):
    """Data access for the 'documents' collection."""

    def __init__(self) -> None:
        super().__init__("documents", Document)

    async def create_document(
        self,
        org_id: str,
        kb_id: str,
        filename: str,
        file_type: FileType,
        file_size_bytes: int,
        content_checksum: str,
        s3_storage_key: str,
        uploaded_by_user_id: str,
    ) -> Document:
        doc_id = generate_id()
        now = datetime.now(UTC)
        record = {
            "_id": doc_id,
            "org_id": org_id,
            "kb_id": kb_id,
            "filename": filename,
            "file_type": file_type.value,
            "file_size_bytes": file_size_bytes,
            "content_checksum": content_checksum,
            "s3_storage_key": s3_storage_key,
            "uploaded_by_user_id": uploaded_by_user_id,
            "processing_status": DocumentStatus.UPLOADED.value,
            "processing_version": 1,
            "total_pages": None,
            "total_chunks": 0,
            "error_message": None,
            "created_at": now,
            "updated_at": now,
            "deleted_at": None,
        }
        await self.collection.insert_one(record)
        return Document(
            id=doc_id,
            org_id=org_id,
            kb_id=kb_id,
            filename=filename,
            file_type=file_type,
            file_size_bytes=file_size_bytes,
            content_checksum=content_checksum,
            s3_storage_key=s3_storage_key,
            uploaded_by_user_id=uploaded_by_user_id,
            processing_status=DocumentStatus.UPLOADED,
            created_at=now,
            updated_at=now,
        )

    async def find_by_id_and_org(self, doc_id: str, org_id: str) -> Document | None:
        return await self.find_one({"_id": doc_id, "org_id": org_id, "deleted_at": None})

    @staticmethod
    def _kb_filter(kb_id: str | None, org_id: str) -> dict:
        # kb_id=None lists every document in the organization
        f = {"org_id": org_id, "deleted_at": None}
        if kb_id:
            f["kb_id"] = kb_id
        return f

    async def find_by_kb(
        self, kb_id: str | None, org_id: str, skip: int = 0, limit: int = 50
    ) -> list[Document]:
        return await self.find_many(
            self._kb_filter(kb_id, org_id),
            skip=skip,
            limit=limit,
            sort=[("created_at", DESCENDING)],
        )

    async def count_by_kb(self, kb_id: str | None, org_id: str) -> int:
        return await self.count(self._kb_filter(kb_id, org_id))

    async def find_by_checksum(
        self, checksum: str, kb_id: str, org_id: str
    ) -> Document | None:
        return await self.find_one({
            "content_checksum": checksum,
            "kb_id": kb_id,
            "org_id": org_id,
            "deleted_at": None,
        })

    async def update_status(
        self,
        doc_id: str,
        org_id: str,
        status: DocumentStatus,
        total_pages: int | None = None,
        total_chunks: int | None = None,
        error_message: str | None = None,
    ) -> None:
        updates: dict[str, object] = {
            "processing_status": status.value,
            "updated_at": datetime.now(UTC),
        }
        if total_pages is not None:
            updates["total_pages"] = total_pages
        if total_chunks is not None:
            updates["total_chunks"] = total_chunks
        if error_message is not None:
            updates["error_message"] = error_message

        await self.collection.update_one(
            {"_id": doc_id, "org_id": org_id},
            {"$set": updates},
        )

    async def soft_delete(self, doc_id: str, org_id: str) -> bool:
        result = await self.collection.update_one(
            {"_id": doc_id, "org_id": org_id, "deleted_at": None},
            {"$set": {"deleted_at": datetime.now(UTC), "processing_status": DocumentStatus.DELETED.value}},
        )
        return result.matched_count > 0


class ChunkRepository(BaseRepository[Chunk]):
    """Data access for the 'chunks' collection in MongoDB."""

    def __init__(self) -> None:
        super().__init__("chunks", Chunk)

    async def insert_chunks(self, chunks: list[Chunk]) -> None:
        if not chunks:
            return
        docs = [
            {
                "_id": c.id,
                "org_id": c.org_id,
                "kb_id": c.kb_id,
                "doc_id": c.doc_id,
                "chunk_index": c.chunk_index,
                "content": c.content,
                "token_count": c.token_count,
                "page_number": c.page_number,
                "section_heading": c.section_heading,
                "metadata": c.metadata,
                "created_at": c.created_at,
            }
            for c in chunks
        ]
        await self.collection.insert_many(docs)

    async def find_by_document(self, doc_id: str, org_id: str) -> list[Chunk]:
        return await self.find_many(
            {"doc_id": doc_id, "org_id": org_id},
            sort=[("chunk_index", ASCENDING)],
            limit=5000,
        )

    async def delete_by_document(self, doc_id: str, org_id: str) -> int:
        result = await self.collection.delete_many({"doc_id": doc_id, "org_id": org_id})
        return result.deleted_count


class IngestionJobRepository(BaseRepository[IngestionJob]):
    """Data access for the 'ingestion_jobs' collection."""

    def __init__(self) -> None:
        super().__init__("ingestion_jobs", IngestionJob)

    async def create_job(
        self,
        org_id: str,
        kb_id: str,
        doc_id: str,
        correlation_id: str,
    ) -> IngestionJob:
        job_id = generate_id()
        now = datetime.now(UTC)
        record = {
            "_id": job_id,
            "org_id": org_id,
            "kb_id": kb_id,
            "doc_id": doc_id,
            "correlation_id": correlation_id,
            "stage": IngestionStage.PARSE.value,
            "status": DocumentStatus.UPLOADED.value,
            "retry_count": 0,
            "max_retries": 3,
            "error_message": None,
            "started_at": now,
            "completed_at": None,
        }
        await self.collection.insert_one(record)
        return IngestionJob(
            id=job_id,
            org_id=org_id,
            kb_id=kb_id,
            doc_id=doc_id,
            correlation_id=correlation_id,
            started_at=now,
        )

    async def update_job(
        self,
        job_id: str,
        stage: IngestionStage,
        status: DocumentStatus,
        error_message: str | None = None,
        completed: bool = False,
    ) -> None:
        now = datetime.now(UTC)
        updates: dict[str, object] = {
            "stage": stage.value,
            "status": status.value,
            "error_message": error_message,
        }
        if completed:
            updates["completed_at"] = now

        await self.collection.update_one({"_id": job_id}, {"$set": updates})

    async def find_latest_by_doc(self, doc_id: str, org_id: str) -> IngestionJob | None:
        jobs = await self.find_many(
            {"doc_id": doc_id, "org_id": org_id},
            limit=1,
            sort=[("started_at", DESCENDING)],
        )
        return jobs[0] if jobs else None
