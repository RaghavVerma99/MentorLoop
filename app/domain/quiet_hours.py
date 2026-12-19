from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo


def is_quiet_hours(
    now_utc: datetime,
    timezone: str,
    quiet_from: time,
    quiet_to: time,
) -> bool:
    """Return True when local time is inside the configured quiet window.

    Rules (from docs/05):
    - quiet_from == quiet_to disables quiet hours.
    - same-day window: quiet_from <= local_time < quiet_to.
    - cross-midnight window: local_time >= quiet_from or local_time < quiet_to.
    """
    if quiet_from == quiet_to:
        return False

    local_now = _to_utc(now_utc).astimezone(ZoneInfo(timezone))
    local_time = local_now.timetz().replace(tzinfo=None)

    if quiet_from < quiet_to:
        return quiet_from <= local_time < quiet_to
    return local_time >= quiet_from or local_time < quiet_to


def next_quiet_end_utc(
    now_utc: datetime,
    timezone: str,
    quiet_from: time,
    quiet_to: time,
) -> datetime:
    """Return the next local quiet_to instant as UTC.

    Caller should only use this when quiet hours are active.
    """
    tz = ZoneInfo(timezone)
    local_now = _to_utc(now_utc).astimezone(tz)
    end_date = local_now.date()
    local_time = local_now.timetz().replace(tzinfo=None)

    crosses_midnight = quiet_from > quiet_to
    if crosses_midnight and local_time >= quiet_from:
        end_date = (local_now + timedelta(days=1)).date()

    local_end = datetime.combine(end_date, quiet_to, tzinfo=tz)
    if local_end <= local_now:
        local_end = local_end + timedelta(days=1)
    return local_end.astimezone(UTC)


def _to_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
