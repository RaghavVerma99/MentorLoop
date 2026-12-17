# 01 — Project Audit

Audit date: 17 December 2026. Scope: `AGENTS.md` and `MentorLoop build spec.md`.
No code, migrations, tests, `Makefile`, Compose file or git metadata existed at audit
time, so this is a document and design audit, not a runtime or dependency audit.

## 1. Current state

| Area | Exists | Notes |
| --- | --- | --- |
| Problem, users, metrics | Yes | Build spec, sections "Users, scope and success" and metrics table. |
| Feature list F1–F10 | Yes | Phases 1 and 2 defined. |
| Standout features S1–S9 | Yes | Acceptance tests stated at a high level. |
| Invariants and module layout | Yes | `AGENTS.md` sections 2 and 4. |
| Stack choices | Yes | Mostly decided; reranker and tokenizer unspecified. |
| Data model | Partial | Table names and a few fields; many constraints, enums and owning columns missing. |
| APIs and tools | Partial | Endpoint and tool names given; request/response schemas and auth details missing. |
| Queue SQL | Yes | Canonical claim query in `AGENTS.md`; delivery/reaper/outbox schema incomplete. |
| Code, tests, CI, Compose, Makefile | No | Greenfield, as stated in `AGENTS.md`. |
| Eval data, baseline, prompt files | No | Must be created before the retrieval gate can block CI. |
| Legal/college/budget/human contacts | No | Open questions; block pilot, not week-1 scaffolding. |

## 2. Verdict

The spec is coherent and unusually clear about the hard parts: an own Postgres queue,
a transactional outbox, explicit `unknown` delivery, consent before storage, data
isolation in the repository layer, and an eval gate. The main risks are not the stack
choices; they are:

1. **Scope**: F1–F10 plus S1–S9 is too much for one pilot. The three pilot slices
   (cited answers, goals with reminders, weekly report) must be protected from phase-2
   feature creep.
2. **Ambiguity at implementation boundaries**: several behaviours are named but not
   specified to the point where two engineers would build different things (quiet
   hours, reminder cadence, `unknown` retry policy, confirmation policy, partition
   keys, consent purposes, deletion semantics).
3. **A few internal tensions** between the spec and `AGENTS.md` that must be resolved
   in design before code (listed in section 4).
4. **Dependencies that need approval** because `AGENTS.md` says to ask before adding
   them: a reranker runtime, tokenizer, test/observability libraries, and the hosted
   model provider itself.

This docs set resolves the implementation ambiguities with explicit decisions (section
5), leaves genuinely human choices as open questions (section 6), and defines tests
and gates for each.

## 3. Stack audit

| Layer | Choice | Assessment | Gap / action |
| --- | --- | --- | --- |
| Language/API | Python 3.12, FastAPI, Pydantic v2 | Good fit; async stack consistent with SQLAlchemy async. | Pin versions; `mypy --strict`; no business logic in routes. |
| Database | PostgreSQL 16 + pgvector | One store for rows, vectors, jobs, outbox. Appropriate for 25–40 users. | Use `pgvector/pgvector:pg16`. Decide HNSW parameters and test filtered recall against exact search. |
| Keyword search | Postgres full-text | Needed for codes/acronyms/Hinglish. | `simple` vs `english` must be benchmarked on Hinglish cases before choosing; keep config switchable. |
| Redis | Rate limits, short session/rate state | Redis is not the only copy of durable data. | Define multi-worker fallback limits when Redis is down; never store queues/outbox only in Redis. |
| Job queue | Own Postgres queue, `SKIP LOCKED` | Good systems-depth choice; SQL is provided. | Add reaper index, per-job-type partition rules, payload schemas, and a model-retry partition that does not block commands. |
| Embeddings | bge-m3 via Ollama, 1024-d | Local/private, good multilingual support. | Pin model tag/digest; store `embedding_model`; define re-embedding migration; test keyword-only degraded path. |
| Generation | `ModelProvider` interface; hosted paid tier prod, Qwen via Ollama dev | Sensible; avoids free-tier data use. | Choose hosted provider, pricing config, timeouts, structured output mode, daily token budget enforcement, circuit breaker. |
| Reranker | Spec says "rerank to 5"; no model named | **Gap.** Not in stack table. | See ADR-0009 (Proposed): approve `bge-reranker-v2-m3` via a separate local endpoint, or ship hybrid RRF without rerank and report the ablation. |
| Telegram | Bot API, webhook secret token; long polling local | Appropriate. | Define webhook dedup/persistence, pre-consent dedup, callback action ids, 403/429/5xx handling, message splitting. |
| Admin UI | Jinja + HTMX | Appropriate; no JS build chain. | Auth tables, CSRF, session/refresh rotation, RBAC and mentor assignment model were missing; specified in docs 04/08. |
| Migrations/tests | Alembic, pytest, Testcontainers | Required by `AGENTS.md`. | Create Makefile targets first; test against real Postgres + Redis; fake Telegram and fake model. |
| Deploy | Docker Compose, Caddy, GitHub Actions | One small server; two processes. | Compose services, healthchecks, resource limits, backup/restore, deployment runbook in doc 11. |
| Observability | JSON logs, OpenTelemetry, Prometheus, Grafana | Good. | Add redaction processor, trace/spans retention, metrics list, alerts, and a test that message text/secrets never appear in logs. |
| Load test / chaos | k6, failpoints | S4 needs failpoints from day one. | Failpoint hooks belong in the first queue/outbox slice, disabled outside chaos runs. |

### Missing dependencies/pieces to approve or add

- Reranker model/runtime (ADR-0009).
- Tokenizer used for chunk token counts (prefer the bge-m3 tokenizer; if it pulls a
  large dependency, document the chosen tokenizer and run chunker tests).
- Hosted model provider and DPA/no-training confirmation.
- Structured logging / OpenTelemetry / Prometheus libraries.
- Password hashing (`argon2-cffi`), JWT/session library, HTTP client, PDF/DOCX parsing
  libraries, test fakes, `k6` binary.
- `docs/adr/` entries for any of the above before merging code that imports them.

## 4. Consistency check: spec vs `AGENTS.md`

Aligned: stack table, invariants, module layout, queue SQL, delivery outcome table,
agent limits, tool list, retrieval pipeline, retention figures, security test list,
and build-order intent.

Tensions and gaps found:

| # | Finding | Resolution |
| --- | --- | --- |
| A1 | Spec data model omits `pending_actions`, `telegram_updates`/callback dedup, sessions/refresh tokens, mentor assignments, invite codes, experiments, assignments and change-note/report details, though features need them. | Added in [04-data-model.md](04-data-model.md). |
| A2 | `AGENTS.md` queue says a job in backoff blocks later jobs in its partition, but spec requires questions to be queued when the model is down without blocking slash commands. | ADR-0003: interactive chat keeps one `user:{id}` partition; model-outage retry jobs use `user:{id}:deferred`; system scans use `NULL` partition. |
| A3 | Spec says "No data stored before consent beyond Telegram ID", but webhook dedup needs `update_id`. | ADR-0005: pre-consent only a minimal `users(telegram_id, status)` row; pre-consent duplicate handling is idempotent and Redis rate-limited; `telegram_updates` is written only after consent. |
| A4 | `outbox` columns needed for leases, retries, `unknown` policy, recheck references and rate limiting are not defined. | Full schema and state machine in docs 04/05. |
| A5 | Spec says "unknown nudges retried once; broadcasts wait for admin" but does not classify replies, reports, change notes. | Explicit kind-to-policy table in doc 05; retry-once class is `reply`, `nudge`, `reminder`; hold-for-admin class is `broadcast`, `change_note`, `report_delivery`. |
| A6 | Tool confirmation policy is ambiguous: `create_goal` needs confirmation, `log_checkin`/`set_reminder`/`remember`/`escalate` are writes. | Doc 06 decision: confirmation buttons for `create_goal`, `set_reminder`, `remember`, `escalate`; `log_checkin` executes directly with ownership/range checks and reply rendered from the committed row. |
| A7 | "/forget" is listed but not defined; memory deletion vs full data deletion are different. | Doc 06 decision: `/forget` lists confirmed memories with per-item delete buttons; full consent withdrawal/data deletion is in `/mydata` with a confirmation button. |
| A8 | Quiet hours and reminder cadence rules are illustrative only. | Concrete rules and deferral algorithm in doc 05. |
| A9 | "One-tap done / snooze / stop" has no duration or state semantics. | Doc 05 decision: done = log check-in (completes goal for deadline reminders), snooze = one follow-up at +1h adjusted for quiet hours and deadline, stop = pause goal and cancel pending reminders. |
| A10 | Consent is a single table, but S2 needs opt-in for mentor visibility and crisis alerts need a named human policy. | Consent gets a `purpose` key: `core_service`, `mentor_insights` (opt-in); crisis contact is described in the core consent notice with a configurable named recipient. |
| A11 | Rate-limit fallback when Redis is down is unspecified across multiple workers. | Doc 05: DB per-chat claim exclusion + conservative in-process limits (global 10/s per delivery worker, 0.5/s per chat). |
| A12 | Callback data for reminder buttons vs confirmation buttons is unspecified. | Both use opaque `act:{pending_action_id}` referencing `pending_actions`; callback_data carries only the action id. |
| A13 | Messages edits and non-text updates are not covered by `messages.telegram_update_id` alone. | `telegram_updates` deduplicates all post-consent updates; message rows additionally carry `telegram_update_id` unique. |
| A14 | Spec says `messages` retention 90 days and traces purge with message retention; `audit_log` is append-only. | Retention table in doc 04; deletion/anonymisation is a controlled maintenance path, audit metadata never stores message text. |
| A15 | "A student can list, correct and delete every memory item" vs model-written memory. | Only allowlisted keys; writes only after a confirmation button; `/forget` deletes one item at a time. |

## 5. Decisions taken in this docs set

Accepted (consistent with existing docs, detailed here):

- One Python codebase; API and worker processes; no microservices/Kafka/Celery.
- Postgres owns data, vectors, jobs, outbox; Redis only for ephemeral limits/cache.
- Own queue with leases, heartbeat, reaper, full-jitter backoff, `pending_actions`.
- Transactional outbox; at-least-once with explicit `unknown`; no exactly-once claim.
- Consent-first onboarding; adults only; minimum pre-consent data.
- Hybrid retrieval (vector + full-text, RRF k=60) with citation validation and eval-gated
  refusal threshold.
- Prompt files with version strings on every trace; redacted logs; admin-only trace
  viewer with audited access.
- Jinja + HTMX admin; argon2id passwords; short access tokens; rotating refresh tokens.

Proposed (need approval before code depends on them):

- ADR-0003 partition strategy (`user:{id}` chat, `user:{id}:deferred` model retries,
  `goal:{id}` reminders, `NULL` system scans).
- ADR-0005 minimal pre-consent row and no durable pre-consent update dedup.
- ADR-0009 reranker choice.
- Doc 05 reminder rules, quiet-hours deferral, snooze and stop semantics.
- Doc 06 confirmation policy, allowlisted memory keys, `/forget` semantics.
- Doc 04 added tables/columns (consent purpose, sessions, invite codes, assignments).
- Doc 08 retention/anonymisation and audit-log maintenance.

## 6. Open questions (need human answers)

Canonical tracker: [15-open-questions.md](15-open-questions.md). Summary:

| ID | Question | Blocks | Default if unanswered |
| --- | --- | --- | --- |
| OQ-01 | Which cohort and second human admin? | Pilot onboarding | Do not start pilot. |
| OQ-02 | College permission for documents/name? | Document ingestion | Use only self-authored docs. |
| OQ-03 | Crisis/harassment alert recipient and response expectation? | Safety gate production | No pilot launch. |
| OQ-04 | Monthly budget cap (server + model)? | Hosted provider setup | No paid provider/launch. |
| OQ-05 | Mentor default visibility? | Mentor views, S2 | Goals/check-ins assigned only; risk flags opt-in. |
| OQ-06 | Hosted provider + no-training terms confirmed? | Production model calls | No real data on free tier. |
| OQ-07 | Reranker dependency approved? | Retrieval ablation | Hybrid RRF only. |
| OQ-08 | Backup encryption key owner? | Backup runbook | No real-data backups without key. |
| OQ-09 | Server sizing/host? | Deploy/latency | Verify before pilot; record hardware. |
| OQ-10 | Consent notice/grievance contact? | Onboarding launch | No production consent. |

## 7. Audit conclusion and next action

Nothing in the stack is a blocker. The first implementation slice can start once the
owner accepts or edits the proposed decisions in this docs set, starting with the
scaffold, migrations, webhook dedup, consent, queue and outbox. The first code change
should be the failing tests and schema for that slice, not the agent layer. Re-run this
audit after the week-4 pilot only for items marked phase 2.

Not run: tests, linters, migrations, Docker Compose, evals, load or chaos (no code
exists). Verified: both source documents read completely, cross-references checked,
proposed docs checked for internal consistency with `AGENTS.md` invariants.
