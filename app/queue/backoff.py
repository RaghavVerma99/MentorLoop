from __future__ import annotations

from collections.abc import Callable

MAX_BACKOFF_SECONDS = 900
BASE_SECONDS = 5


def compute_backoff_seconds(
    attempt: int,
    rng: Callable[[float], float] | None = None,
) -> int:
    """Compute full-jitter backoff seconds.

    `attempt` is the job attempts value after claim (1 for first claimed run).
    Formula follows AGENTS: min(900, 2**attempts * 5) seconds with full jitter.
    A random value in [0, cap] is returned; caller passes rng for determinism.
    """
    safe_attempt = max(0, attempt)
    cap = min(MAX_BACKOFF_SECONDS, (2**safe_attempt) * BASE_SECONDS)
    if cap == 0:
        return 0
    random_value = rng(cap) if rng is not None else _default_rng(cap)
    bounded = max(0.0, min(float(cap), float(random_value)))
    return int(bounded)


def _default_rng(max_seconds: float) -> float:
    import random

    return random.uniform(0, max_seconds)
