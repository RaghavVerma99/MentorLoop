# ADR-0003: Own Postgres job queue, leases and partition rules

- Status: Accepted (queue mechanics); Proposed (partition rules)
- Date: 2026-12-17
- Source: `AGENTS.md` section 6; build spec "Jobs, reminders and reports"; audit A2.

## Context

The queue is the hardest and most useful part of the project. It must give per-user
ordering for chat, at-most-one worker per job lease, retries with backoff, dead-letter
handling, reaper recovery, and state changes committed with their jobs/outbox rows.
The canonical `jobs` table and claim SQL are in `AGENTS.md`.

## Decision

- Keep the canonical schema and claim SQL: `FOR UPDATE SKIP LOCKED`, lease 60 s,
  heartbeat every 20 s, completion/failure conditional on `id + lease_token +
  state='leased'`. Zero rows means lease lost: roll back and discard side effects.
- Reaper moves expired `leased` rows to `ready`, or `dead` when `attempts >= 5`;
  backoff is full jitter `random(0, min(900, 2**attempts * 5))` seconds.
- Payloads are validated per job type with Pydantic (`extra="forbid"`); invalid payload
  marks the job failed/dead and alerts, never executes partially.
- Partition keys (Proposed, pending owner acceptance):
  - Chat/interactive jobs: `user:{user_id}` (per-user ordering for two fast messages).
  - Model-down deferred question retries: `user:{user_id}:deferred` so a backoff does
    not block slash commands/reminders for that user.
  - Reminder delivery jobs: `goal:{goal_id}` so a reminder backoff does not block chat.
  - Broadcast fan-out child jobs: `broadcast:{broadcast_id}`.
  - Periodic system scans (`reminder_scan`, `nudge_missed`, `weekly_report`,
    `triage`, `route_escalations`, `retention_purge`, `backup_check`): `NULL`
    partition key; `NOT EXISTS` partition comparison is false/null for NULL, so scans
    never block each other. Each scan is deduplicated by `idempotency_key`.
- Dead-letter retry by admin resets the same row (`state='ready'`, `attempts=0`,
  lease cleared) and appends an audit row; downstream unique keys/outbox idempotency
  prevent duplicate side effects.

## Consequences

- Commands stay responsive during a model outage because the model retry lives in a
  different partition and the chat job fails fast to `Degraded`.
- A chat job can still hold a user's partition for up to the agent wall time (20 s) if
  a provider hangs; circuit breaker + per-call timeout bound this. Splitting command
  and chat partitions was rejected to preserve message ordering.
- System scan jobs need separate idempotency keys (for example per minute) so a
  retried execution does not double-create outbox rows.
- Added index `jobs_lease ON jobs (lease_until) WHERE state = 'leased'` for the reaper.

## Alternatives rejected

- Celery/Kafka: hides lease/outbox mechanics and adds dependencies.
- Separate partition per job type: breaks per-user chat ordering.
- Putting all user jobs in one partition: a failing model job would block `/help` and
  reminders for that user.
