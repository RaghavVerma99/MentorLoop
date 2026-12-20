from __future__ import annotations

from datetime import UTC, datetime, time

from app.delivery.outbox import OutboxKind, should_defer_for_quiet_hours


def test_nudge_defers_during_quiet_hours() -> None:
    decision = should_defer_for_quiet_hours(
        kind=OutboxKind.NUDGE,
        now_utc=datetime(2026, 12, 19, 17, 30, tzinfo=UTC),  # 23:00 IST
        timezone="Asia/Kolkata",
        quiet_from=time(22, 0),
        quiet_to=time(8, 0),
        deadline_utc=None,
    )
    assert decision.defer is True
    assert decision.next_attempt_at_utc == datetime(2026, 12, 20, 2, 30, tzinfo=UTC)


def test_deadline_reminder_not_deferred_past_quiet_end() -> None:
    decision = should_defer_for_quiet_hours(
        kind=OutboxKind.REMINDER,
        now_utc=datetime(2026, 12, 19, 17, 30, tzinfo=UTC),
        timezone="Asia/Kolkata",
        quiet_from=time(22, 0),
        quiet_to=time(8, 0),
        deadline_utc=datetime(2026, 12, 19, 18, 0, tzinfo=UTC),  # before quiet end
    )
    assert decision.defer is False


def test_reply_not_deferred_by_quiet_hours() -> None:
    decision = should_defer_for_quiet_hours(
        kind=OutboxKind.REPLY,
        now_utc=datetime(2026, 12, 19, 17, 30, tzinfo=UTC),
        timezone="Asia/Kolkata",
        quiet_from=time(22, 0),
        quiet_to=time(8, 0),
        deadline_utc=None,
    )
    assert decision.defer is False
