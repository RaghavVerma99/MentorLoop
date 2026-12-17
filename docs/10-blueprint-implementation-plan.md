# 10 — Implementation Blueprint and Plan

The plan follows the roadmap in the build spec (about 11 weeks part-time, 15 h/week) and
the build order in `AGENTS.md` section 12. One small vertical slice per change; failing
tests first for queue, delivery and permission code. Stop after week 9 if time runs
short.

## 1. Definition of done (every slice)

- `make check` passes (ruff, mypy --strict, unit + integration + security).
- New behaviour has tests, including its failure path and permission/cross-user path
  where applicable.
- Metrics/trace added for new operations; no message text/tokens/secrets in logs.
- Failure paths from doc 07 for the slice are handled.
- Docs (`docs/`, runbook, ADR if decision changed) updated.
- Migrations reviewed; no applied migration edited; backup/rollback considered.
- No new dependency without approval/ADR.

## 2. Scaffold checklist (Slice 0)

Create before feature work:

- `pyproject.toml`: Python 3.12, dependencies pinned/approved (FastAPI, uvicorn,
  SQLAlchemy 2 async, asyncpg, Alembic, Pydantic v2 + settings, redis client, httpx,
  Jinja2, argon2-cffi, pdf/docx/markdown parsers, structlog/OTel/Prometheus client,
  pytest/pytest-asyncio/testcontainers/ruff/mypy). Group dev/test extras.
- `Makefile`: `up`, `down`, `migrate`, `revision`, `check`, `test-unit`,
  `test-integration`, `test-security`, `eval`, `chaos`, `lint`, `type`, `load`, `logs`.
  `AGENTS.md` requires at least `up`, `migrate`, `check`, `eval`, `chaos`.
- `compose.yaml`: `postgres` (pgvector/pgvector:pg16), `redis`, `ollama` (dev),
  `api`, `worker`, `caddy`, optional `prometheus`, `grafana`, `otel-collector`;
  healthchecks, named volumes, no secrets in file (env file ignored).
- `.env.example` with placeholder values only; `.gitignore` including `.env`, data
  volumes, caches.
- `alembic.ini`, `migrations/` with initial empty revision; migration test helper.
- `app/` package skeleton matching doc 02 layout; `app/config.py` with Pydantic
  Settings; `obs/logging.py` JSON + redaction processor.
- Test harness: Testcontainers fixtures (Postgres+Redis), fake Telegram HTTP server,
  fake ModelProvider/Embedding/Reranker, fake clock, canary redaction test.
- CI workflow: lint, mypy --strict, unit/integration/security tests, small eval smoke
  (initially skipped/placeholder until eval set exists), migration check.
- Initial git repo with docs committed; make first commit small and reviewable.

## 3. Vertical slices and gates

| Slice / Phase | Weeks | Deliverables | Tests / acceptance | Gate |
| --- | --- | --- | --- | --- |
| **0. Groundwork** | 0 | Interviews with 8 juniors; collect 50 real questions + documents; confirm college permission (OQ-02), cohort (OQ-01), crisis contact (OQ-03), budget (OQ-04), mentor visibility (OQ-05), model provider (OQ-06), reranker decision (OQ-07). Resolve proposed ADRs. Scaffold Slice 0 above. | Decisions recorded; scaffold `make check` passes (empty suites). | They name a problem they have weekly; documents permission in writing. |
| **1. Onboarding + webhook + queue foundation** | 1–2 (F1, AGENTS build 1) | Migrations: cohorts/users/consents/invite_codes/mentor_assignments/telegram_updates/messages/sessions/refresh_tokens/jobs/outbox. Webhook verify secret + dedup + enqueue. Consent-first onboarding, invite code, 18+ attestation, timezone + quiet hours, `/start`, `/help`, `/mydata` basics. Queue module (canonical claim, lease, heartbeat, reaper, scheduler, failpoints hooks), outbox sender + rate limiter + Telegram client + fake. Log redaction/metrics baseline. | Unit: quiet hours, backoff, Scope permissions. Integration: pre-consent stores nothing; duplicate webhook no-op; 401/403 forbidden; invite/consent flow; outbox 200/429/403/4xx/5xx with fake Telegram; lease lost rollback; job claim/reaper. SEC-01/02/04/06/07/08. | Webhook/consent/queue flow works end to end with fake Telegram; 10 test students complete onboarding. |
| **2. Goals, reminders, delivery** | 1–2 (F3, F4, AGENTS build 2) | `pending_actions` confirmation flow; goals/milestones/checkins/reminders tables and handlers; `/goals`, `/done`, `/snooze`, `/pause`; deadline reminders (`deadline_24h`, `deadline_1h`); `reminder_scan`; daily cap/quiet hours/deferral; buttons done/snooze/stop; 403 cancels reminders; overdue collapse. Failpoints already live from slice 1. | Service/handler tests; race test goal complete vs reminder; quiet hours matrix; daily cap concurrency; duplicate/replayed/other-user buttons; fake Telegram 403/unknown policy. | 10 students set a goal; reminder demo sends one-tap done/snooze/stop. |
| **3. Ingestion, cited Q&A, eval gate** | 3 (F2, S5, S8 seed, AGENTS build 3) | `documents/chunks/gaps` schema; admin upload (initially via admin API/CLI or minimal admin session); parser/chunker/embedder; live switch transaction; retrieval (vector+FTS, RRF, reranker interface/fallback); citations validation; refusal + escalation offer; agent pipeline safety→router→retrieve/answer; `traces/spans` prerequisite minimal or full; prompts v1; eval `cases.jsonl` (100+ incl. 20 unanswerable + Hinglish tags), `baseline.json`, `evals/run.py`, ablation report (vector vs hybrid vs rerank if enabled); CI eval gate + broken-chunker self-test. | Unit: chunker, RRF, citation validator, threshold, date parser; Integration: upload→ingest→answer with citation; expired doc excluded; two versions agree/disagree; refusal; fake model/tool validation; security injection corpus SEC-03/05. Eval gate fail if metric drop >2 points. | Citation accuracy measured; S5 gate passes; a deliberately broken chunker fails CI. |
| **4. Weekly report, admin auth/console, deploy** | 4 (F5, partial F10, AGENTS build 4) | Admin/mentor auth (argon2, cookies, refresh rotation family reuse), CSRF, RBAC; admin console pages: documents upload/list, students, feedback list, jobs dead/retry, broadcasts preview+approve; weekly report job (SQL snapshot → model narrative → per-student/cohort; numeric fallback if model down); Caddy TLS, Compose production/staging configs, deploy script/runbook, basic logs/metrics/alerts. | Security auth tests SEC-06; report numbers-from-SQL tests; broadcast two-step/idempotency/unknown-hold tests (fake Telegram); admin cross-cohort tests; deploy smoke (healthz/readyz). | **Pilot live**: weekly report, admin login, deployed staging→production with consented cohort. |
| **5. Chaos demo + load test** | 5 (S4, AGENTS build 5) | Chaos harness for four failpoints; run 100 total kills with fake Telegram; assertions in doc 09; k6 script 50 concurrent chats with mocked model/Telegram or staging; 4-worker/10k job concurrency test; metrics/alerts/dashboards tuned; design note on exactly-once impossibility. | Each chaos run invariant check; report duplicate/loss counts; concurrency test; load report p50/p95/p99 with hardware stated. | No unlogged duplicates, no losses; p95 recorded; S4 complete. |
| **6. Trace viewer, tools, memory, escalation** | 6 (F6, F7, partial F8/F9/S3, AGENTS build 6) | Trace viewer admin-only + audit every view + purge; feedback 👍/👎 actions and free-text; tool loop full set with confirmation policy; memory allowlist + `/forget`/`/mydata`; escalation tool + `escalations` + routing job (topic match, least-loaded mentor, 48 h admin return); safety gate full rules/corpus + named contact config; circuit breaker/deferred answer queue refined. | Permission tests every repo/tool; trace viewer/thumbs-down links exactly one trace; expired/replayed actions; memory list/correct/delete; escalation limits; safety fixed responses; injection corpus; model outage deferred test. | Permission tests pass; trace viewer + tools + memory + escalation work end to end. |
| **7. Unanswered-question loop, triage, routing** | 7–8 (S1, F9, F8, AGENTS build 7) | Gaps join/create on Refused (cosine ≥0.82 same cohort/model); mentor answer → admin review (remove PII) → publish as document → close gap; feedback triage job every 15 min (classify/cluster, urgent first; no model callbacks); escalation routing complete; mentor assignment flows in admin UI; S1 tests paraphrase/cohort isolation. | S1: paraphrase of closed gap answered with citation; other cohort never sees it; gap questions unique message; triage urgent ordering; mentor assignment security. | One gap closed end to end. |
| **8. Write-up, demo, results** | 9 | Publish measured results (real users, reliability, eval table/ablation, latency, hardware), design note about exactly-once, demo video, runbook/README polish. | Numbers match metrics/records; no unmeasured claims. | Numbers published; stop point if time short. |
| **9. Needs-help list + forward-to-goal** | 10 (S2, S6, AGENTS build 8 start) | `risk_flags` rules (`missed_2_checkins`, `deadline_3d_no_progress`) pure SQL/domain, opt-in `mentor_insights`, assigned-mentor filtering, evidence display; forward-to-goal extraction → `pending_actions` → confirm; no instruction execution. | Table-driven rule cases; opt-out/unassigned mentor tests; S6 injection/no-save-until-confirm tests. | Opt-in and confirmation tests pass. |
| **10. Experiment, Hinglish, change note** | 11 (S7–S9) | Stable hash variant assignment on reminders/outbox; report counts not significance; Hinglish tagged eval line separate; monthly change note drafted from closed feedback, admin preview+approval send. | Variant stability test; Hinglish slice reported separately; change note requires approval/idempotent send. | Results labelled as observations. |

## 4. Feature traceability

| Feature | Phase/Slice | Primary docs | Key tests |
| --- | --- | --- | --- |
| F1 Onboarding | Slice 1 | ADR-0005, docs 04/08 | pre-consent storage, invite/consent, SEC-08 |
| F2 Cited Q&A | Slice 3 | ADR-0008, doc 06 | retrieval/eval, citation validation, refusal |
| F3 Goals | Slice 2 | docs 04/05/06 | confirmation double-press, date parsing, deadline validation |
| F4 Nudges | Slice 2 | doc 05 | quiet hours, cap, snooze/stop/done, 403 cancel |
| F5 Weekly report | Slice 4 | docs 05/06 | SQL numbers snapshot, model down fallback |
| F6 Memory | Slice 6 | doc 06 | allowlist, confirm, `/forget`, stale fact |
| F7 Tool actions | Slice 6 | doc 06 | schema validation, loop limits, confirmation policy |
| F8 Task routing | Slice 6–7 | docs 04/06 | least-loaded, 48h admin return, assignment security |
| F9 Feedback triage | Slice 6–7 | docs 06/09 | thumbs→trace, triage job, urgent first |
| F10 Admin console | Slice 4+, parts slice 5–7 | doc 11, ADR-0010 | auth/CSRF/refresh reuse, broadcast two-step, dead retry |
| S1 Unanswered loop | Slice 7 | doc 06 | paraphrase answered, cohort isolation |
| S2 Needs-help | Slice 9 | docs 04/06 | rule table, opt-out, unassigned mentor |
| S3 Trace viewer | Slice 6 | ADR-0011, doc 09 | admin-only, audit view, thumbs-down→one trace |
| S4 Chaos demo | Slice 5 (hooks from slice 1) | ADR-0004, docs 05/09 | 100 kill runs invariants |
| S5 Eval gate | Slice 3 | ADR-0008/0011, doc 09 | broken chunker fails CI, baseline drop >2 fails |
| S6 Forward-to-goal | Slice 9 | doc 06 | pending_actions only, injection corpus |
| S7 Nudge experiment | Slice 10 | docs 04/05 | stable variant hash |
| S8 Hinglish | Slice 3 seed + Slice 10 | doc 09 | separate report line |
| S9 Change note | Slice 10 | docs 04/06 | preview+approve only |

## 5. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Scope creep beyond three pilot features | Enforce slice gates; phase-2 features after pilot live (Slice 4). |
| Juniors stop using after week 1 | Week-0 interviews + measure weekly active; if low, fewer nudges/interviews before adding features (spec). |
| Model outage blocks commands | Separate partitions, circuit breaker, commands deterministic, deferred answer queue. |
| Unlogged duplicate reminder | Outbox/chaos tests from day one; unknown retry logged; acceptance gate S4. |
| Cross-user leak via model/tool | Scope in repo layer, server-injected ids, SEC tests on every method/tool, injection corpus. |
| Privacy/DPDP gap | Consent purposes, adults-only, minimisation, retention purge, deletion flow, paid model tier only; review consent notice with owner (OQ-10). |
| Reranker dependency unapproved | Fallback hybrid RRF, ablation marks rerank not run; ADR-0009 proposed. |
| Eval data insufficient/biased | Start collecting in week 0, 100+ real + 20 unanswerable + Hinglish, consented anonymised; separate slices; ablation. |
| Small server resource pressure | Measure model/embed latency, consider reranker separate; doc 11 sizing; paid generation avoids serving LLM locally in prod. |
| Migration/deploy incident | Backward-compatible migrations, backup before deploy, rollback image, monthly restore drill. |
| Mentor/crisis human availability | OQ-01/OQ-03 resolved before pilot; default do not launch without contacts. |

## 6. Decisions needed before specific slices

- Before Slice 1: accept/adjust proposed partition rules (ADR-0003), pre-consent
  storage (ADR-0005), retention/consent purposes (ADR-0012), scaffold dependency list.
- Before Slice 3: OQ-02 college permission, OQ-06 provider, OQ-07 reranker, full-text
  config benchmark choice, eval data consent.
- Before Slice 4/pilot: OQ-01 cohort/admin, OQ-03 crisis contact, OQ-04 budget, OQ-05
  mentor visibility, OQ-09 server sizing, OQ-10 consent notice/grievance.
- Before Slice 5: OQ-08 backup key.
