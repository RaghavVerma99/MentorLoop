from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, time
from enum import StrEnum

from app.domain.quiet_hours import is_quiet_hours, next_quiet_end_utc


class OutboxState(StrEnum):
    PENDING = "pending"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    UNKNOWN = "unknown"


class OutboxKind(StrEnum):
    REPLY = "reply"
    NUDGE = "nudge"
    REMINDER = "reminder"
    REMINDER_BUNDLE = "reminder_bundle"
    REPORT_DELIVERY = "report_delivery"
    BROADCAST = "broadcast"
    CHANGE_NOTE = "change_note"
    ESCALATION_ALERT = "escalation_alert"
    ADMIN_ALERT = "admin_alert"
    CONSENT_NOTICE = "consent_notice"
    SYSTEM = "system"


RETRY_ONCE_UNKNOWN_KINDS = {
    OutboxKind.REPLY.value,
    OutboxKind.NUDGE.value,
    OutboxKind.REMINDER.value,
    OutboxKind.REMINDER_BUNDLE.value,
    OutboxKind.CONSENT_NOTICE.value,
    OutboxKind.ADMIN_ALERT.value,
    OutboxKind.ESCALATION_ALERT.value,
    OutboxKind.SYSTEM.value,
}
HOLD_UNKNOWN_KINDS = {
    OutboxKind.BROADCAST.value,
    OutboxKind.CHANGE_NOTE.value,
    OutboxKind.REPORT_DELIVERY.value,
}
QUIET_HOURS_KINDS = {
    OutboxKind.NUDGE.value,
    OutboxKind.REMINDER.value,
    OutboxKind.REMINDER_BUNDLE.value,
}


@dataclass(frozen=True)
class DeliveryDecision:
    state: OutboxState
    failed_reason: str | None = None
    retry_after_seconds: int | None = None
    last_error: str | None = None


@dataclass(frozen=True)
class QuietHoursDecision:
    defer: bool
    next_attempt_at_utc: datetime | None = None
    reason: str | None = None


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
    if kind in RETRY_ONCE_UNKNOWN_KINDS:
        return OutboxState.FAILED
    return OutboxState.UNKNOWN


def should_defer_for_quiet_hours(
    *,
    kind: OutboxKind | str,
    now_utc: datetime,
    timezone: str,
    quiet_from: time,
    quiet_to: time,
    deadline_utc: datetime | None,
) -> QuietHoursDecision:
    """Decide whether a proactive message should be deferred for quiet hours.

    Replies/consent/admin messages are never deferred. Deadline-linked reminders may
    bypass deferral when waiting would cross the deadline.
    """
    kind_value = kind.value if isinstance(kind, OutboxKind) else kind
    if kind_value not in QUIET_HOURS_KINDS:
        return QuietHoursDecision(defer=False)

    if not is_quiet_hours(now_utc, timezone, quiet_from, quiet_to):
        return QuietHoursDecision(defer=False)

    quiet_end = next_quiet_end_utc(now_utc, timezone, quiet_from, quiet_to)
    if deadline_utc is not None:
        deadline = deadline_utc if deadline_utc.tzinfo else deadline_utc.replace(tzinfo=UTC)
        if deadline <= quiet_end:
            return QuietHoursDecision(defer=False, reason="deadline_before_quiet_end")

    return QuietHoursDecision(defer=True, next_attempt_at_utc=quiet_end, reason="quiet_hours")
