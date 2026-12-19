from __future__ import annotations

from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

from app.domain.quiet_hours import is_quiet_hours, next_quiet_end_utc


def test_quiet_hours_disabled_when_equal() -> None:
    now = datetime(2026, 12, 19, 23, 0, tzinfo=UTC)
    assert is_quiet_hours(now, "Asia/Kolkata", time(22, 0), time(22, 0)) is False


def test_quiet_hours_same_day_window() -> None:
    tz = ZoneInfo("Asia/Kolkata")
    inside = datetime(2026, 12, 19, 3, 30, tzinfo=tz)  # inside 01:00-06:00 IST
    outside = datetime(2026, 12, 19, 9, 0, tzinfo=tz)
    assert is_quiet_hours(inside.astimezone(UTC), "Asia/Kolkata", time(1, 0), time(6, 0)) is True
    assert is_quiet_hours(outside.astimezone(UTC), "Asia/Kolkata", time(1, 0), time(6, 0)) is False


def test_quiet_hours_cross_midnight_window() -> None:
    assert (
        is_quiet_hours(
            datetime(2026, 12, 19, 17, 30, tzinfo=UTC),
            "Asia/Kolkata",
            time(22, 0),
            time(8, 0),
        )
        is True
    )  # 23:00 IST
    assert (
        is_quiet_hours(
            datetime(2026, 12, 19, 2, 30, tzinfo=UTC),
            "Asia/Kolkata",
            time(22, 0),
            time(8, 0),
        )
        is False
    )  # 08:00 IST boundary excluded (end of quiet window)
    assert (
        is_quiet_hours(
            datetime(2026, 12, 19, 4, 30, tzinfo=UTC),
            "Asia/Kolkata",
            time(22, 0),
            time(8, 0),
        )
        is False
    )  # 10:00 IST


def test_next_quiet_end_cross_midnight() -> None:
    end = next_quiet_end_utc(
        datetime(2026, 12, 19, 17, 30, tzinfo=UTC),
        "Asia/Kolkata",
        time(22, 0),
        time(8, 0),
    )
    assert end == datetime(2026, 12, 20, 2, 30, tzinfo=UTC)  # 08:00 IST next day
