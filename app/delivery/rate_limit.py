from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class _Bucket:
    tokens: float
    updated_at: float


@dataclass
class InMemoryRateLimiter:
    """Conservative in-process fallback when Redis is unavailable.

    Not a distributed limiter; DB per-chat exclusion still prevents concurrent sends
    to the same chat across workers.
    """

    global_per_second: float = 10.0
    per_chat_per_second: float = 0.5
    burst: float = 1.0
    _global: _Bucket = field(init=False)
    _chats: dict[int, _Bucket] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        self._global = _Bucket(tokens=max(self.burst, self.global_per_second), updated_at=0.0)

    def allow(self, *, chat_id: int, now: float) -> bool:
        if not self._take(self._global, self.global_per_second, now, self._global_capacity()):
            return False
        bucket = self._chats.get(chat_id)
        if bucket is None:
            capacity = self._chat_capacity()
            bucket = _Bucket(tokens=capacity, updated_at=now)
            self._chats[chat_id] = bucket
        if not self._take(bucket, self.per_chat_per_second, now, self._chat_capacity()):
            return False
        return True

    def _global_capacity(self) -> float:
        return max(self.burst, self.global_per_second)

    def _chat_capacity(self) -> float:
        return max(self.burst, self.per_chat_per_second)

    def _take(self, bucket: _Bucket, rate: float, now: float, capacity: float) -> bool:
        elapsed = max(0.0, now - bucket.updated_at)
        bucket.tokens = min(capacity, bucket.tokens + elapsed * rate)
        bucket.updated_at = now
        if bucket.tokens < 1.0:
            return False
        bucket.tokens -= 1.0
        return True
