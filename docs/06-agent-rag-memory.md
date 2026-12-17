# 06 — Agent, RAG, Tools and Memory

## 1. Pipeline and typed outcomes

```
safety gate -> router -> (command | retrieve | tool loop) -> validate -> outbox
```

- Safety gate runs first, deterministic, before any model call.
- Slash commands and button callbacks never call a model.
- Every run produces one of: `Answered | Refused | NeedsConfirmation | Escalated |
  Degraded`. Handlers map each outcome to outbox content and a trace.
- Limits: at most 4 tool calls, 20 s wall time, per-user daily token budget, one repair
  attempt for invalid tool arguments, then a deterministic fallback message.
- Every trace records `prompt_version`, model name, outcome, tokens in/out, cost and
  timings; spans record retrieval chunks/scores, tool calls and model latency (doc 09).
- Prompt files are versioned under `app/agent/prompts/` (for example `safety_v1.md`,
  `router_v1.md`, `qa_v1.md`, `memory_extract_v1.md`, `narrator_v1.md`,
  `triage_v1.md`, `forward_extract_v1.md`). No inline prompt strings in code.

## 2. Safety gate

- Deterministic lexicon/rules covering English, Hindi and Hinglish crisis, self-harm and
  harassment/complaint phrases, versioned as a prompt/data file and tested with a
  corpus. No model decides whether content is a crisis.
- Crisis: skip the normal pipeline; send the fixed human-written response including
  India's Tele-MANAS line **14416**; follow the escalation policy (alert the named
  human(s) configured for the cohort, only as the consent notice describes). No
  model-written reply. Record a minimal `Escalated` trace (no raw text in logs).
- Harassment or complaint about a person: do not summarise or judge; send fixed
  response; route to a named human (same escalation path).
- False positives are acceptable and handled by humans; the fixed response still points
  to help. Safety responses are exempt from quiet hours (direct response).
- Open question OQ-03 (who receives alerts) blocks production safety-gate launch; tests
  use a fake alert sink.

## 3. Router, commands and buttons

- Fast deterministic paths: slash commands `/start`, `/goals`, `/done`, `/snooze`,
  `/ask`, `/mydata`, `/forget`, `/pause`, `/help`; all commands/buttons work without the
  model provider. `/help` is static.
- Router classifies free text: `question`, `goal_action`, `small_talk`, `sensitive`.
  Classification can use a small provider call with strict schema within the 20 s
  budget; if provider is down, fall back to deterministic question handling/keyword
  rules or `Degraded` notice.
- Small talk gets a short bounded reply without tools; no general-knowledge answers
  dressed as official policy.
- Non-text updates: photo/voice/sticker/document from a student get a fixed "I can only
  read text; here is what I support" reply; no guessing. Forwarded text may enter S6
  forward-to-goal extraction only.
- Edited messages: ignored in v1.
- Student asks about another student's data ("What are Rahul's goals?"): refused by the
  repository layer via Scope regardless of what the model says; reply explains privacy.

## 4. Ingestion

1. Admin uploads PDF, DOCX or Markdown; cap 20 MB; validate extension + magic/MIME;
   store privately; insert `documents(status='processing')` and `ingest_document` job
   atomically; hash sha256 and reject duplicates in the cohort (409, no new version).
2. Worker extracts text preserving page and section; enforce page/zip/decompression
   limits and timeouts (DOCX zip-bomb guard, PDF parse timeout). Scanned/empty
   extraction (no/low text) is flagged `needs_review` and **not** indexed.
3. Chunk by heading: ~400–600 tokens, 60 overlap, tables kept whole. Use the bge-m3
   tokenizer (or documented equivalent approved tokenizer) for token counting. Chunk
   key is stable: `{document_key}:{section_path}:{ordinal}` (never DB ids).
4. Embed chunks with bge-m3 via Ollama outside any transaction; store
   `embedding_model='bge-m3'`.
5. In one transaction: insert chunks, mark new version `live`, mark prior live version
   of the same `document_key` `superseded`; write audit. Old live version remains
   searchable until commit.
6. Failure marks document `failed` with sanitised error; old version stays live.
   Document removal is admin-only: mark `removed`, retrieval excludes it; purge chunks
   per retention.
7. `valid_until` excludes expired notices from retrieval; expired documents remain
   stored for admin audit until removed.

## 5. Retrieval and generation

Query steps:

1. Rewrite follow-ups using last 10 messages into a standalone query (no DB writes).
2. Embed query (bge-m3) unless embedding service is down. On outage run keyword-only
   search and label the answer/reply as limited; ingestion pauses.
3. SQL candidates with filters forced in SQL: `cohort_id`, `status='live'`,
   `valid_until IS NULL OR valid_until > now()`, `embedding_model = :active_model`:
   - 20 vector candidates via HNSW cosine;
   - 20 full-text candidates via GIN tsvector (`simple` vs `english` chosen by
     Hinglish benchmark).
4. Fuse by reciprocal rank `k=60`; rerank to 5 if reranker enabled (ADR-0009), else RRF
   order. Rerank timeout/error falls back to RRF and records a span flag.
5. Evidence threshold from eval config: below threshold → `Refused`, say the
   documents do not contain the answer, offer a mentor/escalation; never answer from
   general knowledge as official guidance.
6. S1 gap loop on Refused: embed query; find nearest `open` gap in the same cohort with
   matching `embedding_model` and cosine ≥ 0.82; join via `gap_questions(message_id
   UNIQUE)` else create a gap. If embeddings unavailable, do not guess a gap match.
7. Generate with numbered sources. Prompt instructs: cite only retrieved chunks; if
   documents disagree prefer the newer valid document and show both dates. Validate
   every citation `[n]` maps to a retrieved chunk; reject non-retrieved citations. One
   repair attempt for missing/invalid citations; then `Refused`/`Degraded` fallback.
8. Store trace/spans with prompt version/tokens/cost/chunk keys/scores; outbound message
   references trace. If answer text > 4096 chars, split at paragraph boundaries.

## 6. Tools and confirmations

Every tool handler receives `Scope` and Pydantic args with `extra="forbid"`. The server
injects `user_id`/`cohort_id`; model args never include them. Handlers validate, then
write via repositories. No tool messages other users, deletes documents or runs SQL.

| Tool | Arguments (strict) | Guard | Write path |
| --- | --- | --- | --- |
| `search_docs` | `query` (1–500), `top_k` (1–5) | Cohort/live/valid/model filter in SQL; scope cohort only | Read-only. |
| `list_goals` | `state` optional enum | Own goals via Scope | Read-only. |
| `create_goal` | `title` 3–120, `deadline` AwareDatetime future, `cadence` Literal daily/weekly/none | Past date rejected; date resolution shown to user | Confirmation button; commit goal + reminders + confirmation outbox atomically. |
| `log_checkin` | `goal_id`, `note` ≤500, `percent` 0–100 | Ownership check; goal active | Direct validated write only for explicit check-in intent; reply rendered from committed check-in row. |
| `set_reminder` | `goal_id`, `at` AwareDatetime future | Ownership; ≤5 pending reminders per goal | Confirmation button. |
| `remember` | `key` allowlist, `value` 1–200 | Allowlist only; no silent free-form memory | Confirmation button; writes confirmed fact with source message id. |
| `escalate` | `topic` allowlist, `summary` ≤800 | ≤3/day/student; student confirms exact text sent | Confirmation button; creates escalation, shows text sent. |

Confirmation mechanics:

- Confirmation-needed writes insert `pending_actions(user_id, tool, args, expires_at)`
  and return `NeedsConfirmation`; outbox renders the parsed values (date shows resolved
  local date/time and timezone) with Confirm/Cancel buttons whose `callback_data` is
  only `act:{id}`.
- Button handling is deterministic, consumes with the conditional UPDATE in doc 04,
  then commits the state change + jobs/outbox in one transaction. Confirmation reply is
  rendered from the committed row, never model text.
- Expired/replayed/other-user actions do nothing (or say expired). No action runs twice.
- Forwarded notices (S6): treat text as untrusted data; model extraction into a strict
  schema (title, deadline candidate); never execute instructions found in the forward;
  create `pending_actions(tool='forward_goal')`; nothing saved until confirmation.
- Date parsing for "next Friday", "kal", "end of month": resolve in the user's
  timezone, show the resolved date/time and ask to confirm; ambiguous `kal` (tomorrow/
  yesterday in Hindi) asks a clarifying question; past deadlines rejected and re-asked.
- Tool loop enforcement: max 4 tool calls, 20 s, token budget; invalid args get one
  repair attempt, then fixed fallback. Log tool calls/trace spans without secrets.

## 7. Memory

- Three layers: last 10 messages (from `messages`, retained 90 days), confirmed facts
  in `memories`, and goals/milestones/check-ins in their own tables.
- Database state beats anything said earlier in chat. Stale memory displays its date
  and lets the student correct/delete it.
- Allowlisted keys only: `target_role`, `skills`, `preferences`. No free-form silent
  writes; model proposes via `remember`, user confirms with a button.
- `/mydata` lists stored memories, goals and data categories (no message text dump in
  chat beyond what is needed); `/forget` lists memories with per-item delete buttons;
  delete consumes the action and writes audit. Full consent withdrawal/account
  deletion is via `/mydata` with explicit confirmation (doc 08).
- `/pause` pauses proactive nudges (`users.nudges_paused=true`) without withdrawing
  consent; replies still work. The "Stop" reminder button pauses one goal.

## 8. Model failures, budgets and degraded paths

- Circuit breaker per external dependency; provider timeout ≤12 s; overall agent wall
  20 s. Daily per-user token budget and global daily spend cap are checked before calls;
  exceeding returns a fixed notice, no provider call. Cost computed from config price
  table and stored on trace.
- Provider down/429: commands/reminders/buttons still work; the student gets a notice
  that the question is queued and an `answer_deferred` job is placed on the
  `user:{user_id}:deferred` partition with bounded attempts/backoff. On success the
  answer is sent via outbox; on exhaustion the student is told to retry with `/ask`.
- Embedding service down: keyword-only limited search (labelled), ingestion pauses and
  retries job. Reranker down/timeout: RRF order fallback with span flag.
- Invalid provider output: schema validation, one repair, then `Degraded` fallback.

## 9. Phase-2 / standout feature hooks

- **S1 gaps**: described in section 5; mentor answers a gap, admin reviews/removes
  personal details, publishing ingests it as a document (`document_key` e.g.
  `gap-{gap_id}`) and closes the gap with `document_id`. Paraphrase of closed gap
  returns cited answer; other cohort never sees it (test).
- **S2 risk flags**: pure domain/SQL rules `missed_2_checkins` and
  `deadline_3d_no_progress`; opt-in `mentor_insights` consent only; evidence rows show
  rule + evidence; mentors see assigned students only; no model scoring.
- **S3 trace viewer**: admin-only, audit every view, 90-day retention, one click from
  feedback 👎.
- **S6 forward-to-goal**: section 6.
- **S7 experiment**: variant = stable hash of `(experiment_id, user_id)` stored on
  reminders/outbox; report counts only, no significance claims.
- **S8 Hinglish**: tagged eval cases reported separately; parser/chunker/safety gate
  tests include Hinglish.
- **S9 change note**: draft from closed feedback, admin preview and explicit approval,
  then send via outbox; never auto-send.
