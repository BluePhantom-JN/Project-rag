"""
Object storage provider interface (Adapter Pattern).

THEORY: The Adapter Pattern
============================
Our application code deals with abstract concepts: "store a file", "get a file",
"delete a file".  It should not need to know whether the storage backend is
MinIO (local dev) or AWS S3 (production) or Google Cloud Storage (future).

The Adapter pattern defines a stable interface (ObjectStorageProvider) that
the rest of the application uses.  Concrete implementations (MinioProvider,
S3Provider) adapt the specific SDK's API to that stable interface.

To switch from MinIO to S3 in production:
  - Change one line in the factory (or an env var)
  - No application code changes required

This also makes testing easier: a MockStorageProvider can implement the
same interface and return test data without touching real object storage.

WHY object storage and not MongoDB GridFS?
==========================================
GridFS stores files in MongoDB as chunks.  This works for small files but
creates problems:
  - Large files create many chunks, polluting the oplog and stressing replication
  - Object storage (S3/MinIO) is purpose-built for large binary blobs
  - Object storage supports presigned URLs — the client can download files
    directly without proxying through the API server
  - Object storage scales storage independently of the database
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import BinaryIO


class ObjectStorageProvider(ABC):
    """
    Abstract interface for S3-compatible object storage.

    All methods are async to allow non-blocking I/O in the FastAPI event loop.
    """

    @abstractmethod
    async def upload_file(
        self,
        bucket: str,
        key: str,
        file_obj: BinaryIO,
        content_type: str,
        metadata: dict[str, str] | None = None,
    ) -> str:
        """
        Upload a file object to object storage.

        Parameters
        ----------
        bucket:       Target bucket name.
        key:          Storage key (path within the bucket).
        file_obj:     File-like object opened in binary mode.
        content_type: MIME type (stored as object metadata).
        metadata:     Optional key-value metadata attached to the object.

        Returns
        -------
        str: The storage key (can be used to construct URLs or download later).
        """
        ...

    # Convenience helpers bound to the configured bucket (used by ingestion).
    async def upload(self, key: str, data: bytes, content_type: str) -> str:
        import io
        from app.core.config import get_settings
        return await self.upload_file(get_settings().s3_bucket_name, key, io.BytesIO(data), content_type)

    async def download(self, key: str) -> bytes:
        from app.core.config import get_settings
        return await self.download_file(get_settings().s3_bucket_name, key)

    @abstractmethod
    async def download_file(self, bucket: str, key: str) -> bytes:
        """Download a file and return its raw bytes."""
        ...

    @abstractmethod
    async def delete_file(self, bucket: str, key: str) -> None:
        """Delete a file from object storage."""
        ...

    @abstractmethod
    async def file_exists(self, bucket: str, key: str) -> bool:
        """Return True if the file exists."""
        ...

    @abstractmethod
    async def generate_presigned_url(
        self, bucket: str, key: str, expiry_seconds: int = 3600
    ) -> str:
        """
        Generate a time-limited URL for direct client download.

        WHY presigned URLs?
        Instead of streaming every download through the API server, we generate
        a temporary URL that the client uses to download directly from storage.
        This reduces API server load and network bandwidth by keeping large
        binary transfers off the application tier.
        """
        ...

    @abstractmethod
    async def ensure_bucket_exists(self, bucket: str) -> None:
        """Create the bucket if it does not exist.  Idempotent."""
        ...

    @abstractmethod
    async def health_check(self) -> None:
        """Verify storage is reachable.  Raise on failure."""
        ...

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    @staticmethod
    def build_document_key(org_id: str, kb_id: str, doc_id: str, filename: str) -> str:
        """
        Build the standard object storage key for an uploaded document.

        Pattern: {org_id}/{kb_id}/{doc_id}/original/{filename}

        Including org_id in the key provides a path-level isolation layer
        in addition to the application-layer authorization checks.
        Even if someone guessed a key, an S3 bucket policy can restrict
        access by prefix.
        """
        return f"{org_id}/{kb_id}/{doc_id}/original/{filename}"
