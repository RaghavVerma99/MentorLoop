from __future__ import annotations

from app.queue.backoff import compute_backoff_seconds


def test_backoff_is_bounded() -> None:
    for attempt in range(0, 20):
        delay = compute_backoff_seconds(attempt, rng=lambda _max: _max - 0.01)
        assert 0 <= delay <= 900


def test_backoff_increases_then_caps() -> None:
    # attempts are post-increment in claim; attempt=1 gives 10s cap, etc.
    assert compute_backoff_seconds(1, rng=lambda max_s: max_s) == 10
    assert compute_backoff_seconds(2, rng=lambda max_s: max_s) == 20
    assert compute_backoff_seconds(6, rng=lambda max_s: max_s) == 320
    assert compute_backoff_seconds(10, rng=lambda max_s: max_s) == 900


def test_backoff_negative_attempt_clamps_to_zero() -> None:
    # negative attempt is clamped to 0 => cap is 5s
    assert compute_backoff_seconds(-1, rng=lambda max_s: max_s) == 5
    assert compute_backoff_seconds(-1, rng=lambda _max: 0) == 0
