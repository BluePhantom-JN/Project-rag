"""
Sliding-Window Rate Limiter with Redis and In-Memory Fallback.

Prevents API abuse, protects downstream LLM quotas, and provides standard
HTTP 429 RateLimit headers (X-RateLimit-Limit, X-RateLimit-Remaining, X-RateLimit-Reset).
"""

from __future__ import annotations

import collections
import time
import uuid
from typing import Deque, Dict, Optional
import structlog

from app.core.exceptions import RateLimitError
from app.infrastructure.redis.client import RedisClient, get_redis_client
from app.modules.security.schemas import RateLimitStatus

logger = structlog.get_logger(__name__)


class RateLimiter:
    """
    High-precision sliding-window rate limiter.
    Uses Redis Sorted Sets (ZADD/ZREMRANGEBYSCORE/ZCARD) with in-memory fallback.
    """

    def __init__(self, redis_client: Optional[RedisClient] = None) -> None:
        self._redis = redis_client or get_redis_client()
        # In-memory fallback dictionary: key -> deque of timestamps
        self._memory_cache: Dict[str, Deque[float]] = collections.defaultdict(collections.deque)

    async def check_limit(
        self,
        key: str,
        limit: int = 60,
        window_seconds: int = 60,
    ) -> RateLimitStatus:
        """
        Evaluate request allowance for a given client key.
        """
        now = time.time()
        cutoff = now - window_seconds

        # Attempt Redis sliding window
        try:
            client = self._redis.client
            namespaced_key = f"ratelimit:{key}"

            pipe = client.pipeline()
            # 1. Remove timestamps outside the sliding window
            pipe.zremrangebyscore(namespaced_key, 0, cutoff)
            # 2. Count requests currently in window
            pipe.zcard(namespaced_key)
            results = await pipe.execute()

            current_count = int(results[1])

            if current_count < limit:
                # Add current request timestamp
                add_pipe = client.pipeline()
                add_pipe.zadd(namespaced_key, {str(uuid.uuid4()): now})
                add_pipe.expire(namespaced_key, window_seconds + 5)
                await add_pipe.execute()

                remaining = max(0, limit - (current_count + 1))
                return RateLimitStatus(
                    allowed=True,
                    limit=limit,
                    remaining=remaining,
                    reset_seconds=window_seconds,
                )
            else:
                return RateLimitStatus(
                    allowed=False,
                    limit=limit,
                    remaining=0,
                    reset_seconds=window_seconds,
                )

        except Exception as exc:
            logger.warning(
                "Redis rate limiter unavailable; using in-memory sliding window fallback",
                error=str(exc)
            )
            return self._check_memory(key, limit, window_seconds, now, cutoff)

    def _check_memory(
        self,
        key: str,
        limit: int,
        window_seconds: int,
        now: float,
        cutoff: float,
    ) -> RateLimitStatus:
        """Deterministic in-memory sliding window fallback."""
        dq = self._memory_cache[key]

        # Purge entries older than cutoff
        while dq and dq[0] <= cutoff:
            dq.popleft()

        if len(dq) < limit:
            dq.append(now)
            remaining = max(0, limit - len(dq))
            return RateLimitStatus(
                allowed=True,
                limit=limit,
                remaining=remaining,
                reset_seconds=window_seconds,
            )

        return RateLimitStatus(
            allowed=False,
            limit=limit,
            remaining=0,
            reset_seconds=window_seconds,
        )

    async def enforce(
        self,
        key: str,
        limit: int = 60,
        window_seconds: int = 60,
    ) -> RateLimitStatus:
        """
        Check rate limit and raise RateLimitError if budget is exhausted.
        """
        status = await self.check_limit(key=key, limit=limit, window_seconds=window_seconds)
        if not status.allowed:
            raise RateLimitError(
                f"Rate limit exceeded: maximum {limit} requests per {window_seconds} seconds."
            )
        return status
