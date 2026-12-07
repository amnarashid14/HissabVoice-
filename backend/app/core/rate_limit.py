"""In-memory sliding-window rate limiter for authentication and AI endpoints."""

import asyncio
import time
from collections import defaultdict, deque

from fastapi import Request

from app.core.config import get_settings
from app.core.exceptions import RateLimitError


class SlidingWindowRateLimiter:
    """Thread/async-safe sliding-window rate limiter keyed by scope and client."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def check(self, key: str, *, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        async with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                retry_after = max(1, int(bucket[0] + window_seconds - now) + 1)
                raise RateLimitError(retry_after_seconds=retry_after)
            bucket.append(now)

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


async def rate_limit_login(request: Request) -> None:
    """Enforce rate limit on login and registration endpoints."""
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    ip = _extract_client_ip(request)
    await rate_limiter.check(
        f"login:{ip}",
        max_requests=settings.rate_limit_login_max_requests,
        window_seconds=settings.rate_limit_login_window_seconds,
    )


async def rate_limit_ai(request: Request) -> None:
    """Enforce rate limit on voice and AI command endpoints."""
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    ip = _extract_client_ip(request)
    await rate_limiter.check(
        f"ai:{ip}",
        max_requests=settings.rate_limit_ai_max_requests,
        window_seconds=settings.rate_limit_ai_window_seconds,
    )
