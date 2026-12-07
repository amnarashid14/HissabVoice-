"""Unit tests for Milestone 9 sliding-window rate limiter."""

import pytest

from app.core.exceptions import RateLimitError
from app.core.rate_limit import SlidingWindowRateLimiter


@pytest.mark.unit
async def test_sliding_window_rate_limiter_enforces_limit_and_returns_429() -> None:
    limiter = SlidingWindowRateLimiter()

    await limiter.check("login:1.2.3.4", max_requests=2, window_seconds=60)
    await limiter.check("login:1.2.3.4", max_requests=2, window_seconds=60)

    with pytest.raises(RateLimitError) as exc_info:
        await limiter.check("login:1.2.3.4", max_requests=2, window_seconds=60)

    assert exc_info.value.status_code == 429
    assert exc_info.value.code == "RATE_LIMIT_EXCEEDED"

    # Different client key is unaffected
    await limiter.check("login:5.6.7.8", max_requests=2, window_seconds=60)
