# 09 — Testing, Evals and Observability

## 1. Test strategy

`make check` runs ruff, `mypy --strict`, unit, integration and security tests; `make
eval` runs the retrieval eval against the baseline; `make chaos` runs the failpoint
suite. Tests requiring Postgres/Redis use Testcontainers with real PostgreSQL 16 +
pgvector and Redis images; no SQLite mocks for SQL behaviour.

First tests for queue, delivery and permission code are written failing before the
implementation (`AGENTS.md` section 13).

### Fakes and fixtures

- **Fake Telegram server**: HTTP endpoint compatible with `sendMessage`; records every
  call (chat id, body, timestamp, idempotency-independent call sequence), supports
  scripted responses (200 with message id, 429 with `retry_after`, 403, 4xx, 5xx,
  timeout, connection reset). No real Telegram calls in CI.
- **Fake `ModelProvider`**: scripted responses (text, tool calls with valid/invalid
  args, JSON, timeouts, 429, invalid schema), records prompts for assertions and
  token/cost accounting. Deterministic by prompt/case id.
- **Fake Embedding/Reranker**: deterministic vectors/scored candidates, timeout/down
  modes.
- **Clock**: injectable time/zoneinfo for quiet hours, backoff, reminders, retries,
  48 h escalation routing, 90-day purge.
- **Fake Redis failure** switch for fallback tests.
- **Fixtures**: synthetic only; no real student data in git, fixtures, CI or free
  tiers. Canary strings for log-redaction tests.

### Suite matrix

| Category | Location | What it proves |
| --- | --- | --- |
| Unit | `tests/unit` | Domain: date parsing, quiet hours (incl. midnight crossing/tz), backoff/jitter bounds, permissions, token buckets, chunker, RRF, citation validator, splitter, snooze/stop/done, risk rules, callback hashing. |
| Integration | `tests/integration` | Webhook → queue → reply with fakes; consent/onboarding; goal create confirmation; reminders/quiet hours/cap; ingestion; retrieval with expired/versioned docs; admin auth/broadcast; trace viewer audit; purge. |
| Security | `tests/security` | SEC-01..SEC-10 from doc 08 in CI. |
| Chaos | `tests/chaos` | S4 failpoints, crash/restart/drain invariants (section 3). |
| Concurrency | `tests/integration`/load | 4 workers × 10,000 jobs: no double claim; partition ordering; outbox per-chat exclusion. |
| Load | `tests/load` (k6) | 50 concurrent chats; report p50/p95/p99 and hardware. |
| Retrieval eval | `evals/` | S5/S8 metrics and ablation gate (section 4). |
| Restore | monthly manual drill | Rebuild from last night's backup; record time and privacy/deletion checks. |

### Key queue/delivery tests (see doc 07 for edge cases)

- Claim SQL with `FOR UPDATE SKIP LOCKED`; partition `NOT EXISTS` blocks later jobs in
  same partition while backoff/leased; `NULL` partition scans are independent.
- Heartbeat extends lease; stale-token completion updates 0 rows and rolls back side
  effects; reaper returns expired lease or dead after 5; full jitter bounds.
- Outbox: 200 sent; 429 retry_after pending; 403 failed + inactive + cancel reminders;
  other 4xx failed; 5xx/timeout/expired sending lease unknown; unknown retry-once logged;
  broadcast unknown held for admin; cancelled failed reason cancelled.
- Per-chat exclusion with 4 workers: exactly one in-flight `sending` per chat.
- Redis down fallback limits; no send if tokens not acquired in lease window.
- Transactional property: state change and jobs/outbox commit together or neither.
- Failpoint hooks are inactive unless chaos env set and `ENV != production`; app
  refuses to start in production with chaos enabled.

## 2. Integration flow test (webhook to reply)

1. POST webhook without secret → 401/403, no DB writes.
2. POST valid `/start` + invite → consent notice outbox; consent button → user active,
   consent row, welcome outbox (no inbound text stored before consent).
3. POST `/help` duplicate update id → one job, one reply; fake model call count 0.
4. Free-text question → fake embedding/retrieval/model → outbox reply with citation;
   trace/spans persisted; message linked to exactly one trace.
5. Confirm `create_goal` button twice → one goal, one confirmation, second press no-op;
   expired/other-user button no-op.
6. Feedback 👎 action → feedback row links message → exactly one trace.
7. Token expired refresh, reuse → family revoked; login again required.

## 3. Chaos demo spec (S4)

- Failpoints in doc 05: `after_claim`, `after_sending_commit`, `after_send`,
  `before_job_complete`; env gated.
- Harness per run: start Compose services with fake Telegram; seed jobs/outbox/reminders;
  set `FAILPOINT=<name>` + `MENTORLOOP_CHAOS=1`; worker exits abruptly via SIGKILL/
  `os._exit` at failpoint; restart worker; clear failpoint; drain until queue empty and
  outbox rows terminal (or explicitly held unknown per policy); stop; inspect fake
  Telegram call log and DB.
- Run each failpoint 25 times (100 total) and assert every run:
  - every outbox row is terminal, or an allowed held `unknown` (broadcast-class waiting
    admin) — none lost or stuck `ready`/`sending`/`pending`;
  - no row lost from jobs/outbox/reminders;
  - every repeated Telegram send corresponds to a logged `unknown` retry
    (`unknown_retried_at`/audit/metric) — zero unlogged duplicates;
  - no broadcast auto-resent; unknown nudge retried at most once;
  - job/outbox state consistent with leases cleared.
- Report run count, duplicate count, losses (must be 0), and on-time delivery stats.

## 4. Retrieval eval and ablation (S5/S8)

**Cases** (`evals/cases.jsonl`):

```json
{"id":"q-001","question":"...","lang":"en","relevant_chunk_keys":["policy:attendance:1"],"answerable":true}
```

- 100+ real questions including ≥20 unanswerable and tagged Hinglish (`lang:"hi-en"`);
  synthetic or consented anonymised only. Collected from week-0 interviews with consent.
- `relevant_chunk_keys` use stable `{document_key}:{section_path}:{ordinal}` keys, never
  database ids. Chunk keys stay stable across re-ingestion and DB resets.
- Metrics reported separately for **answerable**, **unanswerable**, and **Hinglish**
  slices: recall@5 (answerable), MRR, citation accuracy (answerable), refusal accuracy
  (unanswerable; proportion correctly refused). Report counts alongside scores.
- `baseline.json` stores baseline values/thresholds per metric/slice. `make eval` fails
  (nonzero) if recall@5, MRR or refusal accuracy drops more than 2 points below
  baseline on any required slice; report all slices even on failure. Baseline changes
  require their own commit with a written reason (CI checks changed baseline has a note).
- Ablation table in eval report: vector-only vs hybrid (vector+FTS RRF) vs hybrid +
  rerank (if enabled; else explicitly "rerank not run" per ADR-0009). Also compare
  Postgres `simple` vs `english` full-text configs on Hinglish before fixing the
  migration config.
- CI runs lint, unit/integration/security tests and a small eval smoke on every PR;
  `make eval` full run is required before merge for retrieval/prompt/threshold changes
  and on main/nightly. A deliberately broken chunker must fail CI (gate self-test).
- S8 Hinglish scores appear on their own line in the eval report, never averaged into
  English silently.

## 5. Observability

### Logs and traces

- Structured JSON logs (one event per line) with timestamp, level, service, event,
  request/job/trace id, outcome, durations, sanitised error class. No message text,
  prompts, answers, tokens, secrets or raw Telegram bodies. Redaction processor +
  canary test (SEC-07).
- OpenTelemetry traces for webhook, worker job, agent steps, retrieval, model call,
  tool call, delivery attempt; trace/span attributes use ids/outcomes/scores only.
- Product traces (`traces`, `spans`) are separate DB rows for the admin trace viewer,
  expire with message retention (90 days), and every admin view appends audit.
- Prompt version string stored on every product trace; model/reranker/embedding model
  versions stored on spans.

### Prometheus metrics (bounded labels only)

| Metric | Labels / notes |
| --- | --- |
| `webhook_requests_total` | status, kind |
| `webhook_latency_seconds` | histogram |
| `jobs_claimed_total`, `jobs_completed_total`, `jobs_failed_total`, `jobs_dead_total` | type, outcome |
| `job_queue_lag_seconds` | oldest ready job age (gauge) |
| `lease_lost_total`, `reaper_requeued_total`, `reaper_dead_total` | type |
| `outbox_delivery_total` | kind, outcome (sent/failed/429/403/unknown) |
| `outbox_unknown_total`, `unknown_retry_total`, `outbox_hold_total` | kind |
| `outbox_delivery_latency_seconds`, `reminder_on_time_ratio` | histogram/gauge |
| `rate_limit_fallback_total`, `rate_limit_wait_seconds` | |
| `model_requests_total`, `model_errors_total`, `model_latency_seconds`, `model_tokens_total`, `model_cost_total` | prompt_version, model, outcome (no user label) |
| `circuit_breaker_state` | dependency |
| `retrieval_latency_seconds`, `retrieval_candidates`, `rerank_fell_back_total` | |
| `agent_outcomes_total` | outcome |
| `safety_gate_triggered_total` | category only |
| `feedback_thumbs_total` | rating |
| `rate_limit`, `purge_deleted_total`, `dead_job_count` | |

### Alerts

From the build spec plus design needs:

- Queue lag > 5 minutes; any dead job; any `unknown` broadcast/held row; lease lost
  spike; outbox stuck `sending`.
- Model error rate > 5% over 5 min; circuit breaker open; daily spend > budget cap;
  token budget exhaustion spike.
- Webhook failure rate/5xx; Postgres unavailable; Redis down/fallback active.
- Disk > 80%; backup missed/failed; certificate expiry; reminder on-time ratio below
  target; 403 wave (bot blocked).
- Purge job failure; retention backlog; audit trigger error.

### Product metrics / targets (measure, don't claim)

Weekly active students week 4 ≥50%, goals with weekly check-in ≥60%, citation accuracy
≥85%, refusal accuracy ≥90%, reply p95 <8 s, reminders within 2 min ≥99%, unlogged
duplicate reminders 0 in chaos, cross-user leaks 0. Collect real-user proof per build
spec "Proof to collect before it goes on a resume"; claim only measured numbers.
