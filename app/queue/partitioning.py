from __future__ import annotations

DEFERRED_JOB_TYPES = {"answer_deferred"}
NO_PARTITION_JOB_TYPES = {
    "reminder_scan",
    "nudge_missed",
    "weekly_report",
    "triage_feedback",
    "route_escalations",
    "retention_purge",
    "backup_check",
}


def partition_key_for_job(job_type: str, *, user_id: int | None) -> str | None:
    """Return the queue partition key for a job type.

    Rules follow docs/ADR-0003:
    - chat/interactive jobs: user:{id}
    - deferred model retries: user:{id}:deferred
    - system scans: None
    """
    if job_type in NO_PARTITION_JOB_TYPES:
        return None
    if user_id is None:
        return None
    if job_type in DEFERRED_JOB_TYPES:
        return f"user:{user_id}:deferred"
    return f"user:{user_id}"
