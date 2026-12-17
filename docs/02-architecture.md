# 02 — Architecture

## 1. Principles

The ten invariants in `AGENTS.md` are the architecture. In particular:

- Postgres is the source of truth for data, vectors, jobs and outbox state.
- The API is thin: verify, authenticate, deduplicate, validate, insert state + jobs in
  one transaction, return fast. Slow/model/network work happens in the worker.
- No network call inside an open database transaction. Embeddings, model calls,
  Telegram sends and Redis operations happen between short transactions.
- State change and the jobs/outbox rows it causes commit atomically.
- Model output proposes; validated handlers with a server-injected `Scope` read/write
  through repositories. Confirmations are rendered from committed rows.
- `user_id` and `cohort_id` always come from authentication (webhook user row or admin
  session), never from model output or message text.

## 2. System context

```mermaid
flowchart LR
  U[Students and mentors] <--> T[Telegram Bot API]
  T -- HTTPS webhook + secret --> A[API process]
  C[Admin / mentor console] --> A
  A <--> P[(PostgreSQL 16 + pgvector: data, vectors, jobs, outbox)]
  A --> R[(Redis: rate limits, cache)]
  W[Worker process] <--> P
  W --> R
  W -- outside any transaction --> T
  W --> M[ModelProvider: hosted prod / Ollama dev]
  W --> E[Embedding + reranker endpoint]
  O[Prometheus / OTel collector] --> A
  O --> W
```

Deployment is one small server running: `caddy`, `api`, `worker`, `postgres`, `redis`,
`ollama` (dev or optional), and observability services. One image, two process entry
points (`app.api.main`, `app.worker.main`).

## 3. Processes and containers

### API process

- `POST /tg/webhook`: verify `X-Telegram-Bot-Api-Secret-Token` (constant-time), bound
  body size, validate update with Pydantic, deduplicate, enqueue.
- Admin/mentor web routes (`/auth/*`, `/admin/*`): Jinja + HTMX, session cookies,
  CSRF, RBAC, server-side checks on every request.
- `/healthz`, `/readyz`, `/metrics` (internal only; not exposed publicly by Caddy).
- Ingestion upload endpoint validates and enqueues; extraction/embedding runs in the
  worker.

### Worker process

- Claims jobs from Postgres with leases; heartbeat every 20 s; one job loop plus
  dedicated delivery loop (or job type) for outbox sends.
- Scheduler enqueues periodic jobs (`reminder_scan`, `nudge_missed`, `weekly_report`,
  `triage`, `route_escalations`, `retention_purge`, `backup_check`) with deterministic
  idempotency keys (`report:{cohort_id}:{iso_week}`, etc.).
- Delivery: claims outbox rows with per-chat exclusion, rechecks wantedness, acquires
  Redis rate tokens outside any transaction, calls Telegram with timeout, commits result.
- Agent jobs: safety gate → router → retrieve or tool loop; writes via handlers, and
  confirmation buttons for writes that need them.

### Database responsibilities

Postgres stores all durable state: users/consents, documents/chunks/vectors,
messages/traces, goals/reminders, jobs/outbox, escalations/feedback/reports/audit.
Extensions: `vector` (required); `pgcrypto` if needed for `gen_random_uuid`
(PostgreSQL 16 provides it in core). Row-level security is a later addition; application
repositories enforce ownership now.

### Redis responsibilities

Only ephemeral coordination: global/per-chat rate-limit buckets, short-lived pre-consent
throttles, optional small caches. Losing Redis must lose no durable data, jobs, outbox
rows or dedup state for consented users. Redis downtime degrades rate limiting to the
conservative in-process fallback (doc 05).

## 4. Module layout and import direction

```
app/
  api/        webhook, auth, admin routes (thin, no business logic)
  domain/     goals, reminders, consent, gaps, risk (pure, no I/O)
  repo/       all SQL; every method takes Scope(user_id, cohort_id, role)
  queue/      claim, lease, heartbeat, reaper, scheduler
  delivery/   outbox sender, rate limiter, Telegram client
  agent/      router, loop, tools, prompts/ (versioned files)
  rag/        parse, chunk, embed, retrieve, cite
  obs/        tracing, metrics, redaction
tests/        unit/ integration/ chaos/ security/
evals/        cases.jsonl, baseline.json, run.py
```

Allowed import direction: `api, queue -> agent, delivery -> rag, repo -> domain`.
`domain` imports nothing from the app. Cross-cutting `obs` and `config` may be imported
by all layers; `repo` never imports `agent`; `delivery` never runs agent logic.

### Planned file map (created slice by slice)

| Area | Files (indicative) |
| --- | --- |
| Scaffold | `pyproject.toml`, `Makefile`, `compose.yaml`, `Dockerfile`, `.env.example`, `alembic.ini`, `migrations/` |
| Config | `app/config.py` (Pydantic Settings, no secrets in logs) |
| API | `app/api/main.py`, `webhook.py`, `auth.py`, `admin/*.py`, `health.py`, templates/static |
| Queue | `app/queue/claim.py`, `lease.py`, `reaper.py`, `scheduler.py`, `failpoints.py`, `worker.py` |
| Delivery | `app/delivery/outbox.py`, `rate_limit.py`, `telegram.py`, `split.py` |
| Agent | `app/agent/safety.py`, `router.py`, `loop.py`, `outcomes.py`, `tools/*.py`, `prompts/*.md` |
| RAG | `app/rag/parse/*.py`, `chunk.py`, `embed.py`, `retrieve.py`, `fusion.py`, `rerank.py`, `cite.py` |
| Repo | `app/repo/*.py`, `scope.py`, `session.py` |
| Domain | `app/domain/goals.py`, `reminders.py`, `quiet_hours.py`, `consent.py`, `gaps.py`, `risk.py` |
| Obs | `app/obs/logging.py`, `tracing.py`, `metrics.py`, `redaction.py` |
| Tests/evals | as in doc 09 |

## 5. Core flows

### 5.1 Inbound Telegram message to reply

```mermaid
sequenceDiagram
  participant TG as Telegram
  participant API as API /tg/webhook
  participant DB as Postgres
  participant W as Worker
  participant M as Model/RAG
  participant O as Outbox sender
  TG->>API: POST update (secret header)
  API->>API: verify secret, validate, size cap
  API->>DB: BEGIN; lookup user by telegram_id
  alt unknown / no consent
    API->>API: validate invite; idempotent fixed consent-notice path (Redis throttle)
    API->>DB: enqueue fixed consent_notice outbox row (no inbound message/profile)
  else consented
    API->>DB: INSERT telegram_updates ON CONFLICT DO NOTHING
    API->>DB: INSERT messages(inbound) + jobs(tg:{update_id}) atomic
  end
  API->>DB: COMMIT
  API-->>TG: 200 fast (503 only if DB unavailable/save failed)
  W->>DB: claim chat job (partition user:{id})
  W->>W: safety gate (deterministic first)
  W->>DB: load last 10 messages/goals/memories (Scoped, after safety gate)
  alt slash command / button
    W->>DB: deterministic handler transaction (state + outbox + job)
  else free text
    W->>W: router
    W->>M: retrieve/embed/rerank/generate (outside transaction)
    W->>DB: validate citations; write trace/spans/message/outbox atomically
  end
  W->>DB: complete job WHERE lease_token matches
  O->>DB: claim outbox sending lease (per-chat exclusion)
  O->>DB: recheck wantedness (goal open, user active, quiet hours, quota)
  O->>O: acquire Redis global + per-chat tokens
  O->>TG: sendMessage (outside transaction, timeout)
  O->>DB: commit sent/failed/pending/unknown + telegram_message_id
```

Important detail: the API does not call Telegram. For a user who has not consented,
the only durable row permitted is the minimal `users(telegram_id,
status='pending_consent')` row from ADR-0005 (or no row, with the outbox row carrying
`chat_id` directly). The API enqueues the fixed consent-notice text to that chat; no
inbound message text, profile or update id is persisted.

Pre-consent webhook dedup is best-effort: duplicate notices are harmless, rate-limited
in Redis; durable `telegram_updates` dedup and the inbound message/job transaction
start at consent.

### 5.2 Goal creation with confirmation

1. Model calls `create_goal(title, deadline, cadence)`; args validate against Pydantic
   `extra="forbid"`; deadline must resolve to a future aware datetime.
2. Handler inserts `pending_actions(user_id, tool='create_goal', args, expires_at)` and
   returns `NeedsConfirmation`. Outbox row renders the parsed deadline in the user's
   timezone with a Confirm/Cancel button; callback data is `act:{action_id}`.
3. On Confirm callback (deterministic, no model): one transaction does the conditional
   consume `UPDATE pending_actions ... WHERE consumed_at IS NULL AND expires_at > now()
   AND user_id = :user RETURNING *`; inserts goal/milestones/reminder rows; inserts
   confirmation outbox rendered from the inserted goal row; inserts audit rows; inserts
   any follow-up jobs. If zero rows consumed, do nothing (or say expired if expired).
4. On Cancel: conditionally mark consumed, no goal write, short reply.

### 5.3 Cited Q&A

1. Safety gate first. If safe, router classifies question (question, goal action, small
   talk, sensitive).
2. For question: rewrite follow-up using last 10 messages into standalone query (no DB
   writes). Embed query (bge-m3) unless embedding service is down.
3. SQL retrieval filters `cohort_id`, `status='live'`, validity window, active
   embedding model. 20 vector candidates + 20 full-text candidates → RRF (k=60) →
   rerank to 5 (if enabled). Below threshold → `Refused`, offer escalation; optionally
   join/create gap (S1) in a separate validated transaction.
4. Generate with numbered sources. Validate every citation against the retrieved set;
   reject citations to non-retrieved chunks. Invalid/empty citations → one repair attempt
   or fallback refusal/degraded. Store trace/spans with prompt version, token counts,
   cost, chunk ids/scores, latency; store outbound message linked to trace.

### 5.4 Reminder creation and delivery

1. Goal creation/update computes future reminder rows (`deadline_24h`, `deadline_1h`)
   and cancels/replaces stale pending rows in the same transaction as the goal write.
2. `reminder_scan` every minute selects due pending reminders; in one transaction per
   user (or batch with per-user rows) marks them queued, creates one outbox row per
   send (or a collapsed bundle if overdue after downtime), creates reminder action
   buttons in `pending_actions`, and enqueues delivery.
3. Outbox sender rechecks goal state/pause/quiet hours/daily cap right before send.
   Quiet-hour deferral and max 2 nudges/local day are enforced there, under a row lock
   on the user to prevent concurrent overspend.
4. Delivery result updates outbox and linked reminder(s)/message/trace in one txn.

### 5.5 Admin document upload

1. Admin uploads PDF/DOCX/Markdown; API validates type/magic/size, limits, stores in a
   private volume/path with generated name, inserts `documents(status='processing')`
   and an ingestion job in one transaction.
2. Worker parses outside transaction (timeouts/zip limits), flags scanned/empty as
   `needs_review`, chunks, embeds via Ollama outside transaction.
3. One transaction inserts chunks, marks new document `live`, supersedes prior live
   version for the same `document_key`, and records audit. Retrieval switches live
   version atomically.

### 5.6 Admin broadcast

Preview shows rendered message and estimated recipients; second click creates
`broadcast` + one outbox row per active consented recipient (chunked/streamed if large)
in a transaction. Delivery rechecks user active/consent and rate limits. Any `unknown`
broadcast outcome is held for admin; resend requires explicit admin action.

## 6. Data ownership and Scope

Every repository method takes `Scope(user_id, cohort_id, role, assigned_user_ids? or
filters by assignment in SQL)`. For students, `user_id` is the authenticated user.
For mentors, repository queries join through active `mentor_assignments` so only
assigned students in the same cohort are visible. Admins are scoped to their cohort
(or explicitly global for multi-cohort admin, not in v1). No route or tool constructs
a query without a Scope. Cross-user and cross-cohort tests are required for every
repository method and tool (SEC-01).

`user_id`/`cohort_id` on rows are denormalized where needed for filtering and
constraints, and are always set from Scope/triggered DB values, never from message
text or model args.

## 7. Latency, timeout and failure budgets

Targets from the build spec: reply p95 < 8 s, reminders within 2 min ≥ 99%.

| Stage | Budget / timeout |
| --- | --- |
| Webhook handler | < 100 ms typical; hard body/time limits; returns 503 on DB failure. |
| Queue wait | < 1 s under normal load (single chat partition serialized). |
| Safety gate | < 10 ms deterministic. |
| Embedding query | ~100–300 ms local bge-m3; timeout 3 s. |
| Retrieval SQL + RRF | < 100 ms at pilot size. |
| Rerank | ≤ 500 ms if enabled; timeout 800 ms → fall back to RRF order with metric. |
| Generation | ≤ 12 s per provider call; overall agent loop 20 s wall. |
| Agent limits | 4 tool calls, 20 s total, daily token budget, 1 arg repair. |
| Telegram send | HTTP timeout 10 s; overall outbox lease 60 s (heartbeat or release if token wait exceeds ~40 s). |
| Embedding ingestion | per-document timeout, job lease renewed; failure marks document failed, old live version untouched. |

Circuit breaker per external dependency (model, embedding, reranker): open after
consecutive failures/timeouts, fail fast with typed `Degraded` outcomes; half-open probe.
Commands and reminders never depend on model provider availability. Postgres down →
webhook 503. Redis down → conservative in-process rate limit. Embedding down →
keyword-only retrieval labelled limited; ingestion pauses. Model down → commands and
reminders work; question gets a notice and a deferred retry job (doc 05).

## 8. Configuration and environments

- Environments: local (long polling, Ollama dev models, fake Telegram option),
  staging (staging bot, test data only), production (webhook + paid provider, real
  consented cohort).
- Config via Pydantic Settings from env. Secrets only from env/secret store; never git;
  never logged. See [11-deployment-operations.md](11-deployment-operations.md) for the
  variable list.
- `AGENTS.md` commands are the contract: `make up`, `make migrate`, `make check`,
  `make eval`, `make chaos`.
