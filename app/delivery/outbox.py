from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class OutboxState(StrEnum):
    PENDING = "pending"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    UNKNOWN = "unknown"


RETRY_ONCE_UNKNOWN_KINDS = {
    "reply",
    "nudge",
    "reminder",
    "reminder_bundle",
    "consent_notice",
    "admin_alert",
    "escalation_alert",
    "system",
}
HOLD_UNKNOWN_KINDS = {"broadcast", "change_note", "report_delivery"}


@dataclass(frozen=True)
class DeliveryDecision:
    state: OutboxState
    failed_reason: str | None = None
    retry_after_seconds: int | None = None
    last_error: str | None = None


def classify_telegram_outcome(
    *,
    status_code: int | None,
    retry_after_seconds: int | None = None,
    timed_out: bool = False,
    network_error: bool = False,
) -> DeliveryDecision:
    """Map a Telegram send outcome to an outbox state.

    No network calls happen here. Caller persists the decision in a transaction.
    """
    if timed_out or network_error or status_code is None:
        return DeliveryDecision(state=OutboxState.UNKNOWN, last_error="timeout_or_network")

    if status_code == 200:
        return DeliveryDecision(state=OutboxState.SENT)
    if status_code == 429:
        retry_after = max(1, retry_after_seconds or 1)
        return DeliveryDecision(
            state=OutboxState.PENDING,
            retry_after_seconds=retry_after,
            last_error="429",
        )
    if status_code == 403:
        return DeliveryDecision(state=OutboxState.FAILED, failed_reason="blocked", last_error="403")
    if 400 <= status_code < 500:
        return DeliveryDecision(
            state=OutboxState.FAILED,
            failed_reason="bad_request",
            last_error=str(status_code),
        )
    if 500 <= status_code < 600:
        return DeliveryDecision(state=OutboxState.UNKNOWN, last_error=str(status_code))

    return DeliveryDecision(state=OutboxState.UNKNOWN, last_error=f"unexpected:{status_code}")


def can_retry_unknown(*, kind: str, unknown_retried_at: object | None) -> bool:
    return kind in RETRY_ONCE_UNKNOWN_KINDS and unknown_retried_at is None


def next_state_for_unknown(*, kind: str, unknown_retried_at: object | None) -> OutboxState:
    if can_retry_unknown(kind=kind, unknown_retried_at=unknown_retried_at):
        return OutboxState.PENDING
    if kind in HOLD_UNKNOWN_KINDS:
        return OutboxState.UNKNOWN
    # Retry-once kinds that already retried become failed.
    if kind in RETRY_ONCE_UNKNOWN_KINDS:
        return OutboxState.FAILED
    # Unknown kind defaults to hold for safety.
    return OutboxState.UNKNOWN
