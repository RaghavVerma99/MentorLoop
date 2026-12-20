from __future__ import annotations

from app.queue.sql import CLAIM_JOBS_SQL, COMPLETE_JOB_SQL, REAP_EXPIRED_JOBS_SQL


def test_claim_sql_has_skip_locked_and_partition_guard() -> None:
    assert "FOR UPDATE SKIP LOCKED" in CLAIM_JOBS_SQL
    assert "NOT EXISTS" in CLAIM_JOBS_SQL
    assert "partition_key" in CLAIM_JOBS_SQL


def test_complete_sql_requires_lease_token() -> None:
    assert "lease_token = :lease_token" in COMPLETE_JOB_SQL
    assert "state = 'leased'" in COMPLETE_JOB_SQL


def test_reaper_sql_handles_dead_and_ready() -> None:
    assert "attempts >= 5" in REAP_EXPIRED_JOBS_SQL
    assert "'dead'" in REAP_EXPIRED_JOBS_SQL
    assert "'ready'" in REAP_EXPIRED_JOBS_SQL
