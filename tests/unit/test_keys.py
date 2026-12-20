from __future__ import annotations

from app.queue.keys import job_key_for_telegram_update, outbox_key_for_reminder


def test_telegram_update_key() -> None:
    assert job_key_for_telegram_update(123) == "tg:123"


def test_reminder_outbox_key_is_deterministic() -> None:
    assert outbox_key_for_reminder(goal_id=9, kind="deadline_24h", due_epoch=1700000000) == (
        "reminder:9:deadline_24h:1700000000"
    )
