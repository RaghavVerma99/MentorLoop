from __future__ import annotations

from enum import StrEnum


class JobState(StrEnum):
    READY = "ready"
    LEASED = "leased"
    SUCCEEDED = "succeeded"
    DEAD = "dead"


class JobType(StrEnum):
    PROCESS_UPDATE = "process_update"
    ANSWER_DEFERRED = "answer_deferred"
    INGEST_DOCUMENT = "ingest_document"
    REMINDER_SCAN = "reminder_scan"
    NUDGE_MISSED = "nudge_missed"
    WEEKLY_REPORT = "weekly_report"
    TRIAGE_FEEDBACK = "triage_feedback"
    ROUTE_ESCALATIONS = "route_escalations"
    RETENTION_PURGE = "retention_purge"
    BACKUP_CHECK = "backup_check"
    BROADCAST_FANOUT = "broadcast_fanout"
