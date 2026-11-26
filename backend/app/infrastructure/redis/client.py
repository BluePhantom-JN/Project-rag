"""
Async Redis client using redis-py's asyncio support.

THEORY: Redis Use Cases in EKIP
=================================
Redis is an in-memory data structure store.  "In-memory" means reads/writes
are measured in microseconds — 100-1000× faster than MongoDB for hot data.

EKIP uses Redis for four things:

1. CACHING
   Frequently read, rarely changed data (organization metadata, KB configs)
   is cached in Redis to avoid MongoDB round-trips on every request.
   Cache entries have a TTL (time-to-live) — they expire and are refreshed.

   CRITICAL: Cache keys ALWAYS include org_id.
   Caching `kb:{kb_id}:config` is WRONG — a kb_id could collide across orgs.
   Caching `org:{org_id}:kb:{kb_id}:config` is correct.

2. RATE LIMITING
   Redis INCR + EXPIRE implements a sliding window counter.
   Per-user and per-org rate limits prevent API abuse and control LLM costs.

3. DISTRIBUTED COORDINATION
   In Phase 10, we use Redis distributed locks (Redlock pattern) to prevent
   two embedding workers from simultaneously processing the same document.

4. TEMPORARY STATE
   Processing job status that needs fast reads without MongoDB round-trips.

CONNECTION POOLING
==================
redis.asyncio uses a connection pool internally.  max_connections limits
the pool size to prevent exhausting Redis's connection limit (default 10,000
but should be sized based on your server config).
"""

from __future__ import annotations

import structlog
from redis.asyncio import Redis, ConnectionPool

from app.core.config import get_settings

logger = structlog.get_logger(__name__)


class RedisClient:
    """
    Async Redis client wrapper.

    Wraps redis.asyncio.Redis with lifecycle management and health checks.
    """

    def __init__(self) -> None:
        self._pool: ConnectionPool | None = None
        self._client: Redis | None = None

    async def connect(self) -> None:
        """Create the connection pool and verify connectivity."""
        settings = get_settings()
        self._pool = ConnectionPool.from_url(
            settings.redis_url,
            max_connections=settings.redis_max_connections,
            decode_responses=True,   # Return str instead of bytes
            socket_timeout=5.0,      # Command timeout
            socket_connect_timeout=5.0,
        )
        self._client = Redis(connection_pool=self._pool)
        # Verify connection immediately
        await self._client.ping()
        logger.info("Redis connected", url=settings.redis_url)

    async def disconnect(self) -> None:
        """Close all connections in the pool."""
        if self._client:
            await self._client.aclose()
        if self._pool:
            await self._pool.aclose()
        self._client = None
        self._pool = None
        logger.info("Redis disconnected")

    async def ping(self) -> None:
        """Health check — raises if Redis is unreachable."""
        if not self._client:
            raise RuntimeError("Redis client is not connected")
        await self._client.ping()

    @property
    def client(self) -> Redis:
        """Return the raw Redis client for direct use."""
        if self._client is None:
            raise RuntimeError(
                "Redis is not connected. Ensure connect() was called at startup."
            )
        return self._client

    # -------------------------------------------------------------------------
    # Cache helpers (tenant-scoped key builders)
    # -------------------------------------------------------------------------

    def _make_key(self, org_id: str, *parts: str) -> str:
        """
        Build a namespaced cache key.

        Always prefixes with org_id to prevent cross-tenant cache pollution.
        Example: org:org_abc:kb:kb_xyz:config
        """
        return f"org:{org_id}:" + ":".join(parts)

    async def get_json(self, org_id: str, *key_parts: str) -> str | None:
        """Get a cached JSON string, or None if not cached / expired."""
        key = self._make_key(org_id, *key_parts)
        return await self.client.get(key)

    async def set_json(
        self, org_id: str, *key_parts: str, value: str, ttl_seconds: int = 300
    ) -> None:
        """Cache a JSON string with a TTL."""
        key = self._make_key(org_id, *key_parts)
        await self.client.setex(key, ttl_seconds, value)

    async def delete(self, org_id: str, *key_parts: str) -> None:
        """Invalidate a cache entry."""
        key = self._make_key(org_id, *key_parts)
        await self.client.delete(key)

    # -------------------------------------------------------------------------
    # Rate limiting
    # -------------------------------------------------------------------------

    async def check_rate_limit(
        self,
        org_id: str,
        user_id: str,
        action: str,
        max_requests: int,
        window_seconds: int,
    ) -> tuple[bool, int]:
        """
        Sliding window rate limit using Redis INCR + EXPIRE.

        Returns (allowed: bool, remaining: int).

        HOW IT WORKS:
          1. INCR the counter key (atomic — no race condition)
          2. If counter == 1 (first request in window), set TTL with EXPIRE
          3. If counter <= max_requests → allowed
          4. If counter > max_requests → rate limited

        This is the "fixed window" algorithm.  Simple and sufficient for
        per-user rate limiting.  Phase 10 introduces sliding window for
        more accurate burst control.
        """
        key = f"rate:{action}:org:{org_id}:user:{user_id}"
        count = await self.client.incr(key)
        if count == 1:
            await self.client.expire(key, window_seconds)
        remaining = max(0, max_requests - int(count))
        return int(count) <= max_requests, remaining


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------
_redis_client: RedisClient | None = None


def get_redis_client() -> RedisClient:
    """Return the application-wide RedisClient singleton."""
    global _redis_client
    if _redis_client is None:
        _redis_client = RedisClient()
    return _redis_client
