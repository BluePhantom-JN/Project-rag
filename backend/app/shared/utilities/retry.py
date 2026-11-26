"""
Retry utility with exponential backoff and jitter.

THEORY: Why Exponential Backoff + Jitter?
==========================================
When an external API (Gemini, Qdrant, MongoDB) returns a transient error
(network glitch, rate limit, brief unavailability), retrying immediately
is usually the wrong choice:

1. IMMEDIATE RETRY: If the service is briefly overloaded, 100 clients each
   retrying immediately creates a "retry storm" that makes the overload worse.

2. FIXED DELAY: All clients retry at the same time (synchronized retry storm).

3. EXPONENTIAL BACKOFF: Wait 1s, then 2s, then 4s, then 8s...  Gives the
   service time to recover.  But if 100 clients all waited exactly 2 seconds,
   they all hit again simultaneously.

4. EXPONENTIAL BACKOFF + JITTER: Add a random offset to each wait time.
   Different clients retry at slightly different times, spreading the load.
   This is the standard approach used by AWS SDK, Google SDK, and Stripe.

Formula:
    wait = min(base * (2 ** attempt), max_delay) + random(0, jitter)

CIRCUIT BREAKER (Phase 11)
==========================
Retrying indefinitely is dangerous: if Gemini is down for 10 minutes,
we keep accumulating retrying requests that all fail.
A circuit breaker counts consecutive failures and "opens" after a threshold:
  - Open state: requests fail immediately without hitting the downstream service
  - Half-open state: allow one test request; if it succeeds, close the circuit
  - Closed state: normal operation

We document this here and implement it in Phase 11 using the `circuitbreaker`
library or a manual implementation.
"""

from __future__ import annotations

import asyncio
import functools
import random
from collections.abc import Callable, Coroutine
from typing import Any, TypeVar

import structlog

logger = structlog.get_logger(__name__)

F = TypeVar("F", bound=Callable[..., Coroutine[Any, Any, Any]])


def async_retry(
    *,
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    jitter: float = 0.5,
    retryable_exceptions: tuple[type[Exception], ...] = (Exception,),
    non_retryable_exceptions: tuple[type[Exception], ...] = (),
) -> Callable[[F], F]:
    """
    Decorator for async functions that adds exponential backoff + jitter retry.

    Parameters
    ----------
    max_attempts:           Total attempts (1 = no retry).
    base_delay:             Initial wait in seconds.
    max_delay:              Maximum wait in seconds.
    jitter:                 Maximum random extra seconds added to each wait.
    retryable_exceptions:   Exception types that trigger a retry.
    non_retryable_exceptions: Exception types that immediately re-raise.

    Usage:
        @async_retry(max_attempts=3, retryable_exceptions=(httpx.HTTPError,))
        async def call_gemini(prompt: str) -> str:
            ...
    """
    def decorator(func: F) -> F:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            last_exception: Exception | None = None

            for attempt in range(1, max_attempts + 1):
                try:
                    return await func(*args, **kwargs)

                except non_retryable_exceptions as exc:
                    logger.warning(
                        "Non-retryable error — giving up immediately",
                        func=func.__name__,
                        error=str(exc),
                        exception_type=type(exc).__name__,
                    )
                    raise

                except retryable_exceptions as exc:
                    last_exception = exc

                    if attempt == max_attempts:
                        logger.error(
                            "Max retry attempts exhausted",
                            func=func.__name__,
                            attempts=max_attempts,
                            error=str(exc),
                        )
                        raise

                    delay = min(base_delay * (2 ** (attempt - 1)), max_delay)
                    delay += random.uniform(0, jitter)

                    logger.warning(
                        "Transient error — retrying",
                        func=func.__name__,
                        attempt=attempt,
                        max_attempts=max_attempts,
                        delay_seconds=round(delay, 2),
                        error=str(exc),
                    )
                    await asyncio.sleep(delay)

            # Should never reach here
            raise last_exception  # type: ignore[misc]

        return wrapper  # type: ignore[return-value]

    return decorator
