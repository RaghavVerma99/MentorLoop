from __future__ import annotations

from app.delivery.rate_limit import InMemoryRateLimiter


def test_rate_limiter_allows_within_budget() -> None:
    limiter = InMemoryRateLimiter(global_per_second=2, per_chat_per_second=1)
    assert limiter.allow(chat_id=100, now=0.0) is True
    assert limiter.allow(chat_id=200, now=0.0) is True
    assert limiter.allow(chat_id=100, now=0.0) is False  # per-chat limit


def test_rate_limiter_refills_over_time() -> None:
    limiter = InMemoryRateLimiter(global_per_second=1, per_chat_per_second=1)
    assert limiter.allow(chat_id=1, now=0.0) is True
    assert limiter.allow(chat_id=1, now=0.5) is False
    assert limiter.allow(chat_id=1, now=1.0) is True
