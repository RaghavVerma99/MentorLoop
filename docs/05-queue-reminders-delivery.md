# 05 — Queue, Reminders and Delivery

This document details the mechanics in `AGENTS.md` sections 6–7 and ADR-0003/0004.
The `jobs` table and claim SQL in `AGENTS.md` are canonical; additions here are indices,
partition rules, payload validation, outbox schema and behaviour.

## 1. Job types and partition keys

| Job type | Payload (Pydantic, strict) | Partition key | Idempotency key |
| --- | --- | --- | --- |
| `process_update` | update id, chat id, user id, kind, message id/callback action id | `user:{user_id}` | `tg:{update_id}` |
| `answer_question` (deferred) | user id, message id, standalone query id | `user:{user_id}:deferred` | `answer:{message_id}:deferred:{attempt}` |
| `ingest_document` | document id, cohort id | `doc:{document_id}` | `ingest:{document_id}` |
| `reminder_scan` | minute bucket | `NULL` | `scan:reminders:{minute_epoch}` |
| `nudge_missed` | user id, local date | `user:{user_id}:nudge` | `nudge_missed:{user_id}:{local_date}` |
| `weekly_report` | cohort id, iso week | `NULL` (fan-out per user reports) | `report:{cohort_id}:{iso_week}` |
| `triage_feedback` | window start | `NULL` | `triage:{window_start_epoch}` |
| `route_escalations` | window start | `NULL` | `route_escalations:{window_start_epoch}` |
| `retention_purge` | date bucket | `NULL` | `purge:{date}` |
| `backup_check` | date bucket | `NULL` | `backup_check:{date}` |
| `broadcast_fanout` | broadcast id | `broadcast:{broadcast_id}` | `broadcast_fanout:{broadcast_id}` |

Rules:

- Chat/interactive jobs share `user:{user_id}` to preserve per-user order for fast
  messages. Deterministic slash commands and button callbacks are processed without a
  model call; if a model job is in flight the wait is bounded by the agent wall clock
  and circuit breaker.
- Deferred model retries live on `user:{user_id}:deferred` so model backoff does not
  block commands or reminders (ADR-0003).
- Reminder delivery rows are created by `reminder_scan` under an outbox idempotency
  key; the outbox sender is a dedicated loop rather than a user-partitioned job, so it
  never blocks chat. If a delivery job is used, partition by `goal:{goal_id}`.
- Periodic scans use `NULL` partition keys so a backoff does not block later scans;
  idempotency keys prevent duplicate work.
- Unknown job `type` or invalid payload → `state='dead'` immediately with sanitised
  `last_error='invalid_payload'` and an alert; never execute partial payloads.
- Job completion/failure update must match `id + lease_token + state='leased'`. Zero
  rows means the lease was lost: roll back all side effects from that transaction and
  log a metric (`lease_lost_total`).

## 2. Claim, lease, heartbeat, reaper, backoff

- Claim SQL: canonical `AGENTS.md` query, batch limit 10, ordered by
  `(priority, run_at)`.
- Lease: 60 s. Worker heartbeats every 20 s:
  `UPDATE jobs SET lease_until = now() + interval '60 seconds' WHERE id = :id AND
  lease_token = :token AND state='leased'`; zero rows → stop work/roll back.
- Concurrency: never start more jobs than can be heartbeated concurrently; configure
  worker concurrency (default 2–4 jobs + 1 delivery loop) so heartbeat cadence is safe.
- Reaper (every 30 s in worker, idempotent):
  - `leased` with `lease_until < now()` → `state='dead'` if `attempts >= 5`, else
    `state='ready'`, clear lease, `run_at = now() + backoff(attempts)`.
  - Outbox `sending` with `lease_until < now()` → `state='unknown'`,
    `last_error='sending_lease_expired'`, clear lease; then apply unknown policy
    (section 5).
- Backoff: `min(900, 2**attempts * 5)` seconds with full jitter
  `random.uniform(0, cap)`. Record computed delay in job/trace metric. Telegram 429
  uses the returned `retry_after` on the outbox row instead of job backoff.
- Attempts are incremented on claim (per canonical SQL). `dead` alert fires on any row
  entering `dead`. Admin retry resets the row to `ready`, `attempts=0`, clears lease,
  appends audit; downstream idempotency keys prevent duplicate side effects.

## 3. Outbox claim and delivery algorithm

### 3.1 Claim (short transaction)

Need per-chat serialization even with multiple workers. Use a transaction-scoped
Postgres advisory lock keyed by chat id in addition to the `NOT EXISTS` guard:

1. Select up to 10 pending candidates (`state='pending' AND next_attempt_at <= now()`,
   ordered by `created_at, id`, `FOR UPDATE SKIP LOCKED`).
2. For a candidate, call `SELECT pg_try_advisory_xact_lock(hashtextextended('outbox:chat:' ||
   chat_id, 0))`. If not acquired, skip it this tick.
3. Re-check no `outbox` row for that `chat_id` is `sending`; `UPDATE` the candidate:
   `state='sending'`, `lease_token=gen_random_uuid()`, `lease_until=now()+60s`,
   `attempts=attempts+1`, `updated_at=now()`.
4. Commit.

The `NOT EXISTS` guard plus the advisory lock prevents two workers sending concurrently
to the same chat under READ COMMITTED. The lock is released at transaction end; sending
happens outside the transaction, and the `sending` state carries the exclusion forward
to other claim transactions.

### 3.2 Recheck and rate limit (outside transaction for Redis)

After commit, in a short DB transaction (no network) recheck wantedness:

- User is `active`, has `core_service` consent, and is not `deleting/deleted`/`inactive`.
- For nudges/reminders: user `nudges_paused` is false; goal `state='active'` and
  linked reminder still relevant (goal not completed/cancelled/paused, deadline not
  passed unless this is an overdue-deadline notice); quiet hours handled per section 6;
  daily proactive nudge quota < 2 (count outbox rows for user with kind in
  `nudge/reminder/reminder_bundle` in the user's local day, sent/sending, lock the user
  row `FOR UPDATE` when checking and deferring/claiming quota).
- For broadcast: broadcast not cancelled, user still in target cohort and consented.
- If unwanted: update outbox to `failed`, `failed_reason='cancelled'` (or `skipped` in
  reminder state), linked reminder cancelled/skipped, release lease; done.
- If quiet-hour/day-cap deferral applies: update outbox to `pending`,
  `next_attempt_at=<deferred time>`, clear lease, `attempts=GREATEST(attempts-1,0)`,
  release reminder back to pending/queued as appropriate; done.
- Otherwise acquire Redis tokens **outside any transaction**:
  - global token bucket ~25 messages/s (burst 25), key `rl:global`;
  - per-chat bucket ~1 message/s, key `rl:chat:{chat_id}`;
  - acquire both with a bounded wait (< 40 s within lease). If not acquired in time,
    release to `pending` with `next_attempt_at=now()+1s`, clear lease, refund attempt
    (no Telegram call was made), done.
  - Redis down: fall back to per-process conservative limits: global 10/s per delivery
    worker, per-chat 0.5/s. DB per-chat exclusion guarantees at most one in-flight send
    per chat across workers. Record metric `rate_limit_fallback_total`.

### 3.3 Send and commit

- Call Telegram `sendMessage` outside any transaction with a 10 s HTTP timeout.
  Bodies are split at paragraph boundaries to ≤ 4096 characters before the outbox row
  is created; each part has its own deterministic idempotency key
  `...:part:{n}`. Use plain text or escaped HTML only (never raw model HTML/markdown).
- Outcome transaction must match `id + lease_token + state='sending'`:

| Telegram outcome | Outbox state | Extra writes |
| --- | --- | --- |
| 200 | `sent`, `telegram_message_id`, `sent_at` | outbound `messages` row linked to trace; linked reminder(s) `sent`; audit/metric. |
| 429 | `pending`, `next_attempt_at=now()+retry_after`, `last_error='429'` | clear lease; refund? attempts stays counted as a send attempt; no dead-letter solely for 429, cap configured. |
| 403 | `failed`, `failed_reason='blocked'` | user `status='inactive'`; cancel pending reminders; audit; metric. |
| Other 4xx | `failed`, `failed_reason='bad_request'` (401/404 bot auth issues also alert admin) | clear lease; no retry. |
| 5xx / timeout / network / connection reset | `unknown`, `last_error=<sanitised class>` | clear lease; apply unknown policy (below). |
| Lease lost (0 rows updated) | leave as is | log `outbox_lease_lost_total`; do not blindly resend; reaper policy handles unknown. |

No transaction is held open during the Telegram call or Redis acquisition. If the
worker dies after the send but before the outcome commit, the row remains `sending`;
the reaper moves it to `unknown`.

### 3.4 `unknown` policy

| Outbox kind | Policy |
| --- | --- |
| `reply`, `nudge`, `reminder`, `reminder_bundle`, `consent_notice`, `admin_alert`, `escalation_alert`, `system` | Retry once if `unknown_retried_at IS NULL`; set `unknown_retried_at=now()` and log an audit row/metric/span `unknown_retry`; second `unknown` becomes `failed` with `failed_reason='unknown'` and alert. |
| `broadcast`, `change_note`, `report_delivery` | No automatic retry. Row stays `unknown` and appears in the admin "unknown/hold" queue; admin explicitly approves a resend (new attempt/idempotency audit) or cancels. |

Retrying a nudge may produce a duplicate message; this is expected and must be logged.
Exactly-once delivery is never claimed.

## 4. Reminder generation rules (Proposed)

Goal creation/update writes future reminders in the same transaction as the goal:

- `deadline_24h` at `deadline - 24h` if in the future;
- `deadline_1h` at `deadline - 1h` if in the future;
- On edit of deadline, cancel pending deadline reminders and recreate; on pause/complete/
  cancel, cancel all pending reminders. Unique `(goal_id, kind, due_at)` prevents dupes.
- No nudges for completed/cancelled goals; paused goals resume on `/goals`.

`reminder_scan` (every minute, idempotent) picks pending `due_at <= now()` rows in
batches, groups by user, and in a transaction marks them `queued`, inserts outbox row(s)
(`reminder` or a collapsed `reminder_bundle`, idempotency keys `reminder:{goal_id}:
{kind}:{due_epoch}` or `reminder_bundle:{user_id}:{max_due_epoch}:{ids_hash}`), inserts
button actions in `pending_actions` (done/snooze/stop), and records variant for S7 if
enabled. Delivery recheck enforces state/quiet hours/quota.

`nudge_missed` (scheduler tick every 5 min; per-user idempotency key
`nudge_missed:{user_id}:{local_date}`) applies to users whose local time is in the
18:00 hour:

- `cadence='daily'`: nudge if no check-in since local midnight.
- `cadence='weekly'`: nudge if no check-in in the last 7 local days.
- `cadence='none'`: no check-in nudge.
- Create `checkin_due` reminder at 18:00 local (UTC stored) and enqueue as above.
- Ignored nudge counting: if a prior check-in nudge for the goal was sent and no
  check-in occurred before the next nudge is due, increment `goals.ignored_nudges`
  (reset on any check-in). After 3 ignored nudges, stop check-in nudges for the goal;
  notify the assigned mentor only if the student has active `mentor_insights` consent
  and the mentor is active. Never notify a mentor without consent.
- After a 403/timeout user disappears, inactive users are skipped.

Overdue collapse after downtime: if a user has more than one pending due reminder older
than 5 minutes (or any reminder overdue by > 15 minutes), combine them into one
`reminder_bundle` message ordered by deadline with goal titles/dates; link all reminder
ids in outbox `context`; delivery success marks all linked reminders `sent`. One bundle
counts as one nudge toward the daily cap.

## 5. Buttons, done, snooze and stop

All reminder message buttons carry `callback_data="act:{pending_action_id}"`
(<= 64 bytes, user-scoped, single-use, expiring; doc 04/06). Actions created in the
same transaction as the reminder outbox row; expiry default 7 days or goal deadline +
7 days, whichever is later; expired/replayed/other-user buttons do nothing and may show
"this button has expired" without model involvement.

- **Done**: consume pending action, validate goal ownership/state in one transaction,
  insert check-in (`percent=100`, `source='button'`), reset `ignored_nudges`; for
  `deadline_*` reminders also set goal `completed` and cancel pending reminders. Reply
  is rendered from the committed row (check-in date/goal title), not model text.
- **Snooze**: consume action, validate goal active; create one follow-up `snooze`
  reminder at `now + 1h` adjusted by quiet hours; if that would meet/pass the goal
  deadline, schedule `max(now+5min, deadline-10min)` only if before deadline, otherwise
  reply that no time remains before the deadline. At most 2 snoozes per original
  reminder (third says no more snoozes; use `/goals`). Snooze follow-up counts as a
  nudge for the daily cap.
- **Stop**: pause the goal (`state='paused'`), cancel its pending reminders, confirm
  from the committed row. Student resumes via `/goals` (deterministic command/button).
- Slash commands `/done`, `/snooze` do the same deterministic handling without model.

## 6. Quiet hours and daily cap algorithm

Inputs: `users.timezone` (IANA), `quiet_from`, `quiet_to` (local times),
`users.nudges_paused`, optional linked goal `deadline`.

```
local_now = now_utc.astimezone(zoneinfo(timezone))
if quiet_from == quiet_to: quiet = False
elif quiet_from < quiet_to: quiet = quiet_from <= local_now.time() < quiet_to
else: quiet = local_now.time() >= quiet_from or local_now.time() < quiet_to
if not quiet: send now
quiet_end = next local occurrence of quiet_to in user tz converted to UTC
if linked deadline exists and deadline <= quiet_end:
    # waiting would miss/cross the deadline; deadline reminder may be sent now
    send now
else:
    defer to quiet_end (outbox pending, next_attempt_at=quiet_end)
```

- Quiet hours apply only to proactive `nudge`, `reminder`, `reminder_bundle`. Direct
  replies to the student's own message, consent notices and ops/admin alerts are not
  delayed by quiet hours.
- Daily cap: at most 2 proactive nudges per user per local calendar day across all
  goals/kinds, counted from outbox rows in terminal/sending states for that local day.
  Deadline reminders have priority over check-in nudges; if more than 2 are due, lower
  priority rows are marked `skipped` with reason `daily_cap` (metric), not sent later.
  A collapsed bundle counts as one nudge. Enforcement happens under a `FOR UPDATE` lock
  on the user row in the delivery recheck so concurrent sends cannot exceed 2.
- Timezone change: updating `users.timezone` cancels/recreates pending check-in
  reminders at the new local 18:00 and leaves UTC deadline reminders unchanged (they
  then fall in the new local quiet window and defer appropriately).

## 7. Failpoints and chaos hooks

Failpoints are environment-driven, disabled unless explicitly enabled in test/chaos
(`MENTORLOOP_CHAOS=1` and `ENV != production`; startup asserts not production):

| Failpoint | Point in code |
| --- | --- |
| `after_claim` | After job claim commits, before handler side effects. |
| `after_sending_commit` | After outbox `sending` transaction commits, before rate tokens/Telegram. |
| `after_send` | After Telegram returns 200, before outcome transaction commits. |
| `before_job_complete` | After side effects/outbox outcome, before job completion update. |

The failpoint aborts the process abruptly (`SIGKILL`/`os._exit`) so leases and crash
windows are exercised. Chaos harness (doc 09) kills and restarts the worker, drains,
then asserts: every outbox row terminal or explicitly held/unknown per policy, no row
lost, every repeated send has a logged `unknown` retry.

## 8. Properties and tests (see doc 09 for full matrix)

- Q-T01: 4 workers, 10,000 jobs → no job claimed twice at once; partition ordering
  preserved; `NOT EXISTS` blocks later jobs in the same partition during backoff.
- Q-T02: completion with stale lease updates 0 rows and rolls back side effects.
- Q-T03: reaper recovers expired leases; attempts >= 5 → dead; beat cadence test.
- Q-T04: outbox 429 retries after `retry_after`; 403 marks user inactive & cancels
  reminders; 4xx failed; 5xx/timeout unknown; expired sending lease unknown.
- Q-T05: unknown nudge retried once and logged; second unknown failed+alert; broadcast
  unknown never auto-retried and appears in admin queue.
- Q-T06: quiet hours crossing midnight, timezone change, deadline inside quiet hours
  sends instead of deferring, non-deadline defers; daily cap under concurrent delivery.
- Q-T07: reminder dedupe unique key; goal completed before send cancels reminder;
  overdue collapse into one bundle; snooze/stop/done from committed rows; expired /
  replayed / other-user buttons no-op.
- Q-T08: chaos failpoints 100 runs with fake Telegram recording calls; invariants hold.
