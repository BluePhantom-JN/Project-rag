"""
Unit tests for RateLimiter.
"""

from __future__ import annotations

from unittest.mock import MagicMock
import pytest

from app.core.exceptions import RateLimitError
from app.modules.security.rate_limiter import RateLimiter


@pytest.fixture
def rate_limiter():
    # Force in-memory fallback by providing a client whose client property raises RuntimeError
    mock_redis = MagicMock()
    type(mock_redis).client = MagicMock(side_effect=RuntimeError("Redis offline"))
    return RateLimiter(redis_client=mock_redis)


@pytest.mark.asyncio
async def test_rate_limiter_allows_under_limit(rate_limiter: RateLimiter):
    for i in range(5):
        status = await rate_limiter.check_limit(key="user_1", limit=5, window_seconds=60)
        assert status.allowed
        assert status.remaining == (4 - i)


@pytest.mark.asyncio
async def test_rate_limiter_blocks_over_limit(rate_limiter: RateLimiter):
    # Consume 3 tokens
    for _ in range(3):
        res = await rate_limiter.check_limit(key="user_2", limit=3, window_seconds=60)
        assert res.allowed

    # 4th request must be denied
    denied = await rate_limiter.check_limit(key="user_2", limit=3, window_seconds=60)
    assert not denied.allowed
    assert denied.remaining == 0


@pytest.mark.asyncio
async def test_rate_limiter_enforce_raises_error(rate_limiter: RateLimiter):
    await rate_limiter.enforce(key="user_3", limit=1, window_seconds=60)

    with pytest.raises(RateLimitError) as exc_info:
        await rate_limiter.enforce(key="user_3", limit=1, window_seconds=60)

    assert "Rate limit exceeded" in str(exc_info.value)
