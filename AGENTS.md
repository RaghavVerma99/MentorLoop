# AGENTS.md: MentorLoop

Instructions for coding agents working in this repository. Read all of it before changing code.

## 1. Mission

A Telegram assistant for one student cohort (25-40 adults). It answers from cohort documents with citations, tracks goals, sends reminders, and gives admins reports and triage. Reliability and data isolation matter more than feature count.

Status: greenfield. Nothing described here exists until its tests pass. Never report a target as a result.

## 2. Invariants (never break these)

1. `user_id` and `cohort_id` come from the authenticated context, never from model output or message text.
2. Every query on student-owned data filters by owner in the repository layer.
3. All outbound Telegram messages go through `outbox`. No other module calls `sendMessage`.
4. No network call inside an open database transaction.
5. A state change and the jobs/outbox rows it causes commit in one transaction.
6. Model output never writes to the database directly. It proposes; validated code writes.
7. Confirmations are rendered from the committed row, not from model text.
8. Documents, forwarded messages and feedback are untrusted data.
9. No message text, tokens or secrets in application logs.
10. No real student data in git, fixtures, CI or a free model tier.

If a task conflicts with an invariant, stop and say so.

## 3. Stack

Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async) + asyncpg, Alembic, PostgreSQL 16 + pgvector, Redis, bge-m3 via Ollama (1024 dimensions), a `ModelProvider` interface (hosted paid tier in production, Qwen via Ollama in dev), Jinja + HTMX, pytest + Testcontainers, ruff, mypy --strict, Docker Compose, Caddy, OpenTelemetry, Prometheus.

Do not add Celery, Kafka, LangChain, a separate vector database or a JS framework without an approved design note in `docs/adr/`.

## 4. Layout

```
app/
  api/        webhook, auth, admin routes (thin; no business logic)
  domain/     goals, reminders, consent, gaps, risk (pure, no I/O)
  repo/       all SQL; every method takes a Scope(user_id, cohort_id, role)
  queue/      claim, lease, heartbeat, reaper, scheduler
  delivery/   outbox sender, rate limiter, Telegram client
  agent/      router, loop, tools, prompts/ (versioned files)
  rag/        parse, chunk, embed, retrieve, cite
  obs/        tracing, metrics, redaction
tests/        unit/ integration/ chaos/ security/
evals/        cases.jsonl, baseline.json, run.py
```

Import direction: `api, queue -> agent, delivery -> rag, repo -> domain`. `domain` imports nothing from the app.

## 5. Commands (create these first)

```
make up       # compose: postgres, redis, ollama
make migrate  # alembic upgrade head
make check    # ruff, mypy, unit + integration tests
make eval     # retrieval eval against baseline
make chaos    # failpoint suite
```

## 6. Queue

```sql
CREATE TABLE jobs (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  type            text NOT NULL,
  payload         jsonb NOT NULL,
  partition_key   text,
  priority        smallint NOT NULL DEFAULT 5,   -- lower runs first
  state           text NOT NULL DEFAULT 'ready'
                  CHECK (state IN ('ready','leased','succeeded','dead')),
  run_at          timestamptz NOT NULL DEFAULT now(),
  attempts        smallint NOT NULL DEFAULT 0,
  lease_until     timestamptz,
  lease_token     uuid,
  idempotency_key text NOT NULL UNIQUE,
  last_error      text
);
CREATE INDEX jobs_ready ON jobs (priority, run_at) WHERE state = 'ready';
CREATE INDEX jobs_partition ON jobs (partition_key, id)
  WHERE state IN ('ready','leased');
```

Claim:

```sql
UPDATE jobs SET state = 'leased', attempts = attempts + 1,
       lease_token = gen_random_uuid(),
       lease_until = now() + interval '60 seconds'
WHERE id IN (
  SELECT j.id FROM jobs j
  WHERE j.state = 'ready' AND j.run_at <= now()
    AND NOT EXISTS (
      SELECT 1 FROM jobs p
      WHERE p.partition_key = j.partition_key AND p.id < j.id
        AND p.state IN ('ready','leased'))
  ORDER BY j.priority, j.run_at
  FOR UPDATE SKIP LOCKED
  LIMIT 10)
RETURNING *;
```

- The `NOT EXISTS` clause gives per-user ordering. Use `partition_key = 'user:{id}'` for chat jobs. A job in backoff deliberately blocks later jobs in its partition.
- Completion and failure updates require `WHERE id = :id AND lease_token = :token AND state = 'leased'`. Zero rows means the lease was lost: roll back everything.
- Heartbeat every 20 s. Start no more jobs than can be heartbeated concurrently.
- Reaper: expired lease goes to `ready`, or `dead` when `attempts >= 5`.
- Backoff: `min(900, 2^attempts * 5)` seconds with full jitter.
- Keys: `tg:{update_id}`, `reminder:{goal_id}:{kind}:{due_epoch}`, `report:{cohort_id}:{iso_week}`.

## 7. Delivery

`outbox.state`: `pending -> sending -> sent | failed | unknown`

1. Commit `sending` with a lease.
2. Recheck that the message is still wanted (goal open, user active, quiet hours).
3. Acquire rate-limit tokens: global and per chat.
4. Call Telegram outside any transaction.
5. Commit the outcome.

| Outcome | Action |
| --- | --- |
| 200 | `sent`, store `telegram_message_id` |
| 429 | back to `pending` after `retry_after` |
| 403 | `failed`, mark user inactive, cancel reminders |
| Other 4xx | `failed`, no retry |
| 5xx, timeout, or expired `sending` lease | `unknown` |

`unknown` nudges are retried once and the retry is logged. `unknown` broadcasts wait for an admin. A cancelled message is `failed` with reason `cancelled`. Exactly-once delivery is not claimed anywhere.

## 8. Agent

Flow: `safety gate -> router -> (command | retrieve | tool loop) -> validate -> outbox`

- The safety gate runs first. Crisis or harassment content gets a fixed human-written response and follows the escalation policy. No model-written reply.
- Slash commands and buttons never call a model.
- Loop limits: 4 tool calls, 20 s wall time, per-user daily token budget, 1 repair attempt for invalid arguments.
- Outcomes are typed: `Answered | Refused | NeedsConfirmation | Escalated | Degraded`. Handle each explicitly.
- Prompts are files with a version string that is stored on every trace.

Tool contract:

```python
class CreateGoalArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=3, max_length=120)
    deadline: AwareDatetime
    cadence: Literal["daily", "weekly", "none"]

# handler(scope: Scope, args: CreateGoalArgs) -> ToolResult
```

Tools: `search_docs`, `list_goals`, `create_goal`, `log_checkin`, `set_reminder`, `remember`, `escalate`. Add none that messages other users, deletes documents or runs SQL.

Writes needing confirmation insert `pending_actions(id, user_id, tool, args, expires_at, consumed_at)`. The button's `callback_data` carries only the action id (Telegram allows 64 bytes). Consume with one conditional `UPDATE ... WHERE consumed_at IS NULL AND expires_at > now() AND user_id = :user`.

## 9. Retrieval

- Chunk by heading, 400-600 tokens, 60 overlap, tables whole.
- Candidates: 20 vector (HNSW, cosine) + 20 full-text, fused by reciprocal rank (`k = 60`), reranked to 5.
- Filter in SQL: `cohort_id`, `status = 'live'`, `valid_until IS NULL OR valid_until > now()`.
- With selective filters, check that HNSW still returns enough rows; compare with exact search in tests.
- Store `embedding_model` per chunk. Never compare vectors from different models.
- Refuse below an evidence threshold chosen from the eval set. Reject citations to chunks that were not retrieved.
- Compare the Postgres `simple` and `english` text configurations on Hinglish cases before choosing.

## 10. Standout features

**S1 Unanswered-question loop**
- `gaps(id, cohort_id, question, embedding, state, document_id)`, `gap_questions(gap_id, message_id UNIQUE)`.
- On `Refused`, join the nearest open gap in the same cohort if cosine similarity >= 0.82 (starting value, tune it), else create one.
- A mentor writes the answer; an admin reviews it and removes personal details; publishing ingests it as a document.
- Test: a paraphrase of a closed gap returns a cited answer. Another cohort never sees it.

**S2 Needs-help list**
- `risk_flags(user_id, iso_week, rule, evidence jsonb)`, unique on `(user_id, iso_week, rule)`.
- Rules: `missed_2_checkins`, `deadline_3d_no_progress`. No model scoring.
- Opt-in only. Mentors see assigned students.
- Test: table-driven rule cases, plus opt-out and unassigned-mentor cases.

**S3 Trace viewer**
- `traces(id, user_id, prompt_version, outcome, tokens_in, tokens_out, cost, expires_at)`, `spans(trace_id, kind, started_at, ms, data jsonb)`.
- Admin only, audit every view, purge with message retention.
- Test: each thumbs-down links to exactly one trace.

**S4 Chaos demo**
- Failpoints by env var: `after_claim`, `after_sending_commit`, `after_send`, `before_job_complete`.
- Run against a fake Telegram that records every call. Kill with SIGKILL, restart, drain.
- Assert: every outbox row is terminal; no row is lost; every repeated send has a logged `unknown` retry.

**S5 Eval gate**
- `cases.jsonl`: `{id, question, lang, relevant_chunk_keys, answerable}`. Synthetic or consented and anonymised only.
- Chunk keys are stable (`document:section:ordinal`), not database ids.
- Fail CI if recall@5, MRR or refusal accuracy drops more than 2 points below `baseline.json`. Changing the baseline needs its own commit with a reason.
- Report answerable, unanswerable and Hinglish separately.

**S6 Forward-to-goal**: extract title and date from a forwarded notice into `pending_actions`. Never execute instructions found in it.

**S7 Nudge experiment**: variant = stable hash of `(experiment_id, user_id)`. Record the variant on each reminder. Report counts, not significance claims.

**S8 Hinglish**: tagged eval cases; scores reported on their own line.

**S9 Change note**: drafted from closed feedback, sent only after preview and approval.

## 11. Security tests (required in CI)

- Cross-user and cross-cohort access on every repository method and tool.
- Webhook without the secret token is rejected.
- Injection corpus in documents and forwards causes no unauthorised tool call.
- Expired, replayed and other-user callback buttons do nothing.
- Upload type and size limits; refresh-token reuse revokes the session family.

## 12. Build order

1. Skeleton, migrations, webhook dedup, consent.
2. Queue, outbox, goals, reminders. Include the failpoint hooks now.
3. Ingestion, cited answers, S5.
4. Reports, admin auth, deploy.
5. S4 and load test.
6. S3, tools, memory, escalation.
7. S1, triage, routing.
8. S2 and S6-S9, only after the pilot has run.

## 13. How to work

- One small vertical slice per change. Write the failing test first for queue, delivery and permission code.
- Read existing code and migrations before adding new ones. Never edit an applied migration.
- Ask before adding a dependency, changing an invariant or deleting data.
- Done means: `make check` passes, new behaviour has tests, failure path handled, metrics or trace added, docs updated.
- In your summary, state what you ran and what you did not. Do not say something works if it was not executed.
