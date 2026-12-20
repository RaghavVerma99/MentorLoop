from __future__ import annotations

import pytest

from app.delivery.outbox import (
    OutboxState,
    can_retry_unknown,
    classify_telegram_outcome,
    next_state_for_unknown,
)


def test_outcome_200_is_sent() -> None:
    decision = classify_telegram_outcome(status_code=200)
    assert decision.state == OutboxState.SENT


def test_outcome_429_is_retry_pending() -> None:
    decision = classify_telegram_outcome(status_code=429, retry_after_seconds=12)
    assert decision.state == OutboxState.PENDING
    assert decision.retry_after_seconds == 12


def test_outcome_403_is_failed_blocked() -> None:
    decision = classify_telegram_outcome(status_code=403)
    assert decision.state == OutboxState.FAILED
    assert decision.failed_reason == "blocked"


def test_outcome_5xx_is_unknown() -> None:
    decision = classify_telegram_outcome(status_code=503)
    assert decision.state == OutboxState.UNKNOWN


def test_timeout_is_unknown() -> None:
    decision = classify_telegram_outcome(status_code=None, timed_out=True)
    assert decision.state == OutboxState.UNKNOWN


@pytest.mark.parametrize(
    "kind",
    ["reply", "nudge", "reminder", "reminder_bundle", "consent_notice"],
)
def test_unknown_retry_once_for_retryable_kinds(kind: str) -> None:
    assert can_retry_unknown(kind=kind, unknown_retried_at=None) is True
    assert can_retry_unknown(kind=kind, unknown_retried_at=object()) is False
    assert next_state_for_unknown(kind=kind, unknown_retried_at=None) == OutboxState.PENDING


@pytest.mark.parametrize("kind", ["broadcast", "change_note", "report_delivery"])
def test_unknown_broadcast_class_held(kind: str) -> None:
    assert can_retry_unknown(kind=kind, unknown_retried_at=None) is False
    assert next_state_for_unknown(kind=kind, unknown_retried_at=None) == OutboxState.UNKNOWN
