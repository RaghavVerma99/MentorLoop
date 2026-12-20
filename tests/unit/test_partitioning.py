from __future__ import annotations

from app.queue.partitioning import partition_key_for_job


def test_chat_jobs_use_user_partition() -> None:
    assert partition_key_for_job("process_update", user_id=42) == "user:42"


def test_deferred_answer_uses_deferred_partition() -> None:
    assert partition_key_for_job("answer_deferred", user_id=42) == "user:42:deferred"


def test_scan_jobs_have_no_partition() -> None:
    assert partition_key_for_job("reminder_scan", user_id=None) is None
    assert partition_key_for_job("weekly_report", user_id=None) is None
