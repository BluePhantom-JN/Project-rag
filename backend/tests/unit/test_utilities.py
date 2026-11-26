"""Unit tests for shared utilities."""

from __future__ import annotations

import pytest
from app.shared.utilities.ids import (
    generate_id,
    deterministic_chunk_id,
    qdrant_collection_name,
)
from app.shared.utilities.hashing import compute_sha256
from app.shared.utilities.retry import async_retry


class TestIdGeneration:
    def test_generate_id_is_uuid_format(self):
        import re
        uid = generate_id()
        pattern = r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
        assert re.match(pattern, uid), f"Not a valid UUID4: {uid}"

    def test_generate_id_is_unique(self):
        ids = {generate_id() for _ in range(100)}
        assert len(ids) == 100

    def test_deterministic_chunk_id_is_stable(self):
        kwargs = dict(org_id="org1", kb_id="kb1", doc_id="doc1", chunk_index=0, processing_version=1)
        id1 = deterministic_chunk_id(**kwargs)
        id2 = deterministic_chunk_id(**kwargs)
        assert id1 == id2

    def test_deterministic_chunk_id_changes_with_inputs(self):
        base = dict(org_id="org1", kb_id="kb1", doc_id="doc1", chunk_index=0, processing_version=1)
        id1 = deterministic_chunk_id(**base)
        id2 = deterministic_chunk_id(**{**base, "chunk_index": 1})
        id3 = deterministic_chunk_id(**{**base, "processing_version": 2})
        assert id1 != id2
        assert id1 != id3

    def test_qdrant_collection_name_format(self):
        name = qdrant_collection_name("org-abc", "kb-xyz")
        assert name == "ekip_org_abc_kb_xyz"
        # No hyphens in result
        assert "-" not in name


class TestHashing:
    def test_sha256_is_deterministic(self):
        data = b"hello world"
        assert compute_sha256(data) == compute_sha256(data)

    def test_sha256_different_inputs_different_hashes(self):
        assert compute_sha256(b"a") != compute_sha256(b"b")

    def test_sha256_known_value(self):
        # Known SHA-256 of empty bytes
        assert compute_sha256(b"") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


class TestRetryDecorator:
    @pytest.mark.asyncio
    async def test_succeeds_on_first_try(self):
        call_count = 0

        @async_retry(max_attempts=3)
        async def succeeds():
            nonlocal call_count
            call_count += 1
            return "ok"

        result = await succeeds()
        assert result == "ok"
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_retries_on_failure(self):
        call_count = 0

        @async_retry(max_attempts=3, base_delay=0.01, jitter=0.0)
        async def fails_twice():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("transient")
            return "ok"

        result = await fails_twice()
        assert result == "ok"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_raises_after_max_attempts(self):
        @async_retry(max_attempts=2, base_delay=0.01, jitter=0.0)
        async def always_fails():
            raise RuntimeError("always down")

        with pytest.raises(RuntimeError, match="always down"):
            await always_fails()

    @pytest.mark.asyncio
    async def test_non_retryable_raises_immediately(self):
        call_count = 0

        @async_retry(
            max_attempts=5,
            base_delay=0.01,
            non_retryable_exceptions=(ValueError,),
        )
        async def raises_value_error():
            nonlocal call_count
            call_count += 1
            raise ValueError("not retryable")

        with pytest.raises(ValueError):
            await raises_value_error()

        assert call_count == 1  # No retries
