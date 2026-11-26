"""
MinIO / S3-compatible object storage provider using aioboto3.

This implementation works with:
  - MinIO (local development via Docker)
  - AWS S3 (production)
  - Any other S3-compatible storage (DigitalOcean Spaces, Cloudflare R2, etc.)

The only difference between MinIO and S3 is:
  - MinIO: endpoint_url is set to http://minio:9000
  - AWS S3: endpoint_url is None (omitted — boto3 uses the AWS default)

WHY aioboto3?
=============
boto3 (the standard AWS SDK) is synchronous.  Calling it from an async
FastAPI handler blocks the event loop.  aioboto3 wraps boto3 with asyncio
support using run_in_executor() under the hood — giving us non-blocking S3
operations without changing the boto3 API surface.
"""

from __future__ import annotations

import io
from typing import BinaryIO

import aioboto3
import structlog
from botocore.exceptions import ClientError

from app.core.config import get_settings
from app.infrastructure.object_storage.interface import ObjectStorageProvider

logger = structlog.get_logger(__name__)


class MinioProvider(ObjectStorageProvider):
    """
    S3-compatible storage using aioboto3.

    Works for both MinIO (local) and AWS S3 (production).
    Configuration via Settings:
      s3_endpoint_url — None for AWS S3, http://minio:9000 for MinIO
      s3_access_key / s3_secret_key — credentials
      s3_bucket_name — primary application bucket
      s3_region — AWS region (us-east-1 for MinIO)
    """

    def __init__(self) -> None:
        self._settings = get_settings()
        self._session = aioboto3.Session(
            aws_access_key_id=self._settings.s3_access_key,
            aws_secret_access_key=self._settings.s3_secret_key,
            region_name=self._settings.s3_region,
        )

    def _client_kwargs(self) -> dict:
        """Build kwargs for the boto3 S3 client."""
        kwargs: dict = {}
        if self._settings.s3_endpoint_url:
            kwargs["endpoint_url"] = self._settings.s3_endpoint_url
        return kwargs

    async def upload_file(
        self,
        bucket: str,
        key: str,
        file_obj: BinaryIO,
        content_type: str,
        metadata: dict[str, str] | None = None,
    ) -> str:
        async with self._session.client("s3", **self._client_kwargs()) as s3:
            extra_args: dict = {"ContentType": content_type}
            if metadata:
                extra_args["Metadata"] = metadata

            await s3.upload_fileobj(file_obj, bucket, key, ExtraArgs=extra_args)
            logger.debug("File uploaded", bucket=bucket, key=key)
            return key

    async def download_file(self, bucket: str, key: str) -> bytes:
        async with self._session.client("s3", **self._client_kwargs()) as s3:
            response = await s3.get_object(Bucket=bucket, Key=key)
            async with response["Body"] as stream:
                return await stream.read()

    async def delete_file(self, bucket: str, key: str) -> None:
        async with self._session.client("s3", **self._client_kwargs()) as s3:
            await s3.delete_object(Bucket=bucket, Key=key)
            logger.debug("File deleted", bucket=bucket, key=key)

    async def file_exists(self, bucket: str, key: str) -> bool:
        async with self._session.client("s3", **self._client_kwargs()) as s3:
            try:
                await s3.head_object(Bucket=bucket, Key=key)
                return True
            except ClientError as exc:
                if exc.response["Error"]["Code"] == "404":
                    return False
                raise

    async def generate_presigned_url(
        self, bucket: str, key: str, expiry_seconds: int = 3600
    ) -> str:
        async with self._session.client("s3", **self._client_kwargs()) as s3:
            url = await s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": bucket, "Key": key},
                ExpiresIn=expiry_seconds,
            )
            return url

    async def ensure_bucket_exists(self, bucket: str) -> None:
        """Create bucket if it doesn't exist.  Safe to call on every startup."""
        async with self._session.client("s3", **self._client_kwargs()) as s3:
            try:
                await s3.head_bucket(Bucket=bucket)
                logger.debug("S3 bucket already exists", bucket=bucket)
            except ClientError as exc:
                error_code = exc.response["Error"]["Code"]
                if error_code in ("404", "NoSuchBucket"):
                    await s3.create_bucket(Bucket=bucket)
                    logger.info("S3 bucket created", bucket=bucket)
                else:
                    raise

    async def health_check(self) -> None:
        """Verify object storage is reachable by listing our bucket."""
        async with self._session.client("s3", **self._client_kwargs()) as s3:
            await s3.head_bucket(Bucket=self._settings.s3_bucket_name)


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------
_storage_provider: MinioProvider | None = None


def get_storage_provider() -> MinioProvider:
    """Return the application-wide storage provider singleton."""
    global _storage_provider
    if _storage_provider is None:
        _storage_provider = MinioProvider()
    return _storage_provider
