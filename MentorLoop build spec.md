# MentorLoop build spec

Dec 17, 2026 · @Raghav

## Verdict

Build MentorLoop as a **reliability-first accountability system with a chat front end**, not as a document chatbot. A RAG chatbot is a common student project. A system that never silently double-sends a reminder, never leaks another student’s data, and publishes its retrieval accuracy is much rarer.

- **Riskiest assumption:** juniors will keep using it after week one. Test this before building the agent layer.
- **Too big if built at once:** chat, RAG, memory, nudges, tools, reports and triage are seven products. Ship three first: cited answers, goals with reminders, a weekly report.
- **Hard part worth showing:** the job system (idempotency, retries, leases, dead letters) and the eval harness.
- **Reuse:** your RAG pipeline (retrieval) and auth service (admin login, refresh rotation).

## Users, scope and success

Pilot with 25–40 students from one cohort, all 18 or older, on Telegram.

| Role | Can do |
| --- | --- |
| Student | Ask questions, set goals, get nudges, view and delete own data, send feedback |
| Mentor | See assigned students’ goals and check-ins, answer escalations, send feedback |
| Admin | Upload documents, manage cohort, approve sends, view reports, triage, audit log |

**Non-goals for v1:** WhatsApp, voice, a mobile app, multi-college tenancy, fine-tuning, placement predictions, grading students, sending anything to recruiters.

WhatsApp is out because Meta [barred general-purpose AI chatbots from its Business API](https://techcrunch.com/2025/10/18/whatssapp-changes-its-terms-to-bar-general-purpose-chatbots-from-its-platform). A narrow cohort assistant might qualify, but that is a policy risk a pilot does not need.

The figures below are targets to measure against, not results.

| Metric | Target |
| --- | --- |
| Weekly active students, week 4 | ≥ 50% of enrolled |
| Goals with at least one check-in per week | ≥ 60% |
| Answers with a correct citation (golden set) | ≥ 85% |
| Correct refusal when the documents lack the answer | ≥ 90% |
| Reply latency, p95 | < 8 s |
| Reminders delivered within 2 min of due time | ≥ 99% |
| Duplicate reminders | 0 unlogged in fault-injection tests |
| Cross-user data leaks | 0 |

## Features

| ID | Feature | Behaviour | Done when | Phase |
| --- | --- | --- | --- | --- |
| F1 | Onboarding | Invite code, consent notice, age 18+ confirmation, timezone, quiet hours | No data stored before consent beyond the Telegram ID | 1 |
| F2 | Cited Q&A | Answers only from cohort documents, names document and section | Says “not in the documents” and offers a mentor when evidence is weak | 1 |
| F3 | Goals | Create, edit, pause, complete; title, deadline, cadence, milestones | Bot reads back the parsed date and waits for confirmation | 1 |
| F4 | Nudges | Reminders before deadlines and after missed check-ins | Respects quiet hours, max 2 per day, one-tap done / snooze / stop | 1 |
| F5 | Weekly report | Per student and cohort summary | Numbers come from SQL; the model only writes the narrative | 1 |
| F6 | Memory | Stable facts: target role, skills, preferences | Student can list, correct and delete every item | 2 |
| F7 | Tool actions | Set reminder, log progress, escalate, search documents | Every write is validated and logged; destructive ones need a button press | 2 |
| F8 | Task routing | Escalations go to a mentor by topic and load | Unclaimed after 48 h returns to the admin queue | 2 |
| F9 | Feedback triage | 👍/👎 and free text, classified and clustered | Each 👎 links to the trace: query, chunks, prompt version, answer | 2 |
| F10 | Admin console | Upload, review, broadcast, dead-letter retry, metrics | Broadcasts need a preview and a second click | 2 |

**Bot commands:** `/start`, `/goals`, `/done`, `/snooze`, `/ask`, `/mydata`, `/forget`, `/pause`, `/help`. Commands work even when the model provider is down.

## Standout features

The unanswered-question loop and the trace viewer come first. The others follow once the pilot is live.

| ID | Feature | How it works | New data | Acceptance test |
| --- | --- | --- | --- | --- |
| S1 | Unanswered-question loop | Refused questions are clustered; a mentor’s approved answer becomes a document | gaps, gap\_questions | The same question, reworded, is answered with a citation after approval |
| S2 | Who needs help this week | Rules flag missed check-ins and stalled deadlines; opt-in only | risk\_flags | Every flag shows its rule and evidence; opted-out students never appear |
| S3 | Trace viewer | Shows chunks, scores, tool calls, latency and cost per answer | traces, spans | Any 👎 opens its full trace in one click |
| S4 | Chaos demo | Kills the worker at named failpoints, then checks invariants | none | No lost message and no unlogged duplicate in 100 runs |
| S5 | Eval gate | CI compares retrieval scores with a stored baseline | baseline file | A deliberately broken chunker fails the build |
| S6 | Forward-to-goal | A forwarded notice becomes a proposed deadline | pending\_actions | Nothing is saved until the student confirms |
| S7 | Nudge experiment | Stable two-way split of reminder styles | experiments, assignments | A student always gets the same variant |
| S8 | Hinglish support | Separate tagged question set | eval cases | Scores reported separately from English |
| S9 | Monthly change note | Admin-approved summary of feedback acted on | reports | Sent only after preview and approval |

## Stack and architecture

One Python codebase runs as two processes (API and worker) on one small server. No microservices, no Kafka.

```mermaid
flowchart LR
  U[Students and mentors] <--> T[Telegram Bot API]
  T -- webhook --> A[API process]
  C[Admin console] --> A
  A <--> P[(PostgreSQL: data, vectors, jobs, outbox)]
  A --> R[(Redis)]
  W[Worker process] <--> P
  W -- sends messages --> T
  W --> M[Models]
```

The API only records and enqueues; the worker does the slow work, so a slow model never blocks the webhook.

| Layer | Choice | Why, and what was rejected |
| --- | --- | --- |
| Language / API | Python 3.12, FastAPI, Pydantic | Matches your RAG work; Express would split the codebase |
| Database | PostgreSQL 16 + pgvector | One store for rows, vectors and jobs; no separate vector DB |
| Keyword search | Postgres full-text | Catches codes, names and acronyms that embeddings miss |
| Cache / limits | Redis | Rate limits, short session state; never the only copy of anything |
| Job queue | Own queue on Postgres, `FOR UPDATE SKIP LOCKED` | The systems-depth piece; Celery hides what you want to demonstrate |
| Embeddings | bge-m3 via Ollama (1024 dimensions) | Local, private, handles mixed Hindi and English; benchmark against one alternative |
| Generation | Provider interface: hosted paid tier, Qwen on Ollama for dev | Swappable; a small server cannot serve a good model to 40 users |
| Bot | Telegram Bot API, webhook with secret token | Free and simple; long polling for local dev |
| Admin UI | Jinja + HTMX | A React app adds weeks and proves little here |
| Migrations / tests | Alembic, pytest, Testcontainers | Tests run against real Postgres and Redis |
| Deploy | Docker Compose, Caddy for TLS, GitHub Actions | One command to rebuild |
| Observability | Structured JSON logs, OpenTelemetry, Prometheus, Grafana | Traces cover retrieval, model and tool steps |

## Data model, APIs and tools

Every student-owned row carries `user_id` and `cohort_id`; queries filter on both in the data layer, not in the prompt.

| Table | Key fields and constraints |
| --- | --- |
| users | id, telegram\_id (unique), role, cohort\_id, timezone, quiet\_from, quiet\_to, status |
| consents | user\_id, notice\_version, granted\_at, withdrawn\_at |
| documents | id, cohort\_id, title, sha256 (unique per cohort), version, status, valid\_until |
| chunks | document\_id, ordinal, section, text, tsvector, embedding, embedding\_model |
| messages | user\_id, direction, text, telegram\_update\_id (unique), trace\_id, expires\_at |
| memories | user\_id, key, value, source\_message\_id, confirmed\_at |
| goals / milestones / checkins | owner, deadline (timestamptz), cadence, state |
| reminders | goal\_id, due\_at, state, unique (goal\_id, kind, due\_at) |
| jobs | type, payload, run\_at, state, attempts, lease\_until, idempotency\_key (unique) |
| outbox | chat\_id, body, state, idempotency\_key, telegram\_message\_id |
| escalations / feedback / reports / audit\_log | assignee, state, timestamps; audit\_log is append-only |

**HTTP API**

| Endpoint | Purpose |
| --- | --- |
| `POST /tg/webhook` | Verify secret, deduplicate by update\_id, enqueue, return 200 fast |
| `POST /auth/login`, `/auth/refresh`, `/auth/logout` | Admin and mentor sessions |
| `POST /admin/documents`, `DELETE /admin/documents/{id}` | Ingest and remove |
| `GET /admin/students`, `/admin/reports/{week}` | Cohort views |
| `POST /admin/broadcasts`, `/admin/broadcasts/{id}/approve` | Two-step sends |
| `GET /admin/jobs?state=dead`, `POST /admin/jobs/{id}/retry` | Dead-letter handling |
| `GET /healthz`, `/readyz`, `/metrics` | Operations |

**Model tools.** The server injects `user_id`; the model never supplies it.

| Tool | Arguments | Guard |
| --- | --- | --- |
| search\_docs | query, top\_k | Cohort filter forced in SQL |
| list\_goals | state | Own goals only |
| create\_goal | title, deadline, cadence | Confirmation button before write |
| log\_checkin | goal\_id, note, percent | Ownership check, percent 0–100 |
| set\_reminder | goal\_id, at | Future time, ≤ 5 pending per goal |
| remember | key, value | Allowlisted keys only |
| escalate | topic, summary | 3 per day, student sees the text sent |

There is deliberately no tool that messages other students, deletes documents or runs SQL.

## RAG, agent loop and memory

**Ingestion**

1. Accept PDF, DOCX, Markdown; cap 20 MB; hash to reject duplicates.
2. Extract text and keep page and section. Flag scanned or empty extractions for review instead of indexing them.
3. Chunk by heading, about 400–600 tokens with 60 overlap; keep tables whole.
4. Embed, store, then switch the new version live in one transaction.

**Query**

1. Classify intent: question, goal action, small talk, sensitive.
2. Rewrite follow-ups into a standalone query.
3. Retrieve 20 by vector and 20 by keyword, merge with reciprocal rank fusion, rerank to 5.
4. If the best evidence is under a threshold tuned on the eval set, refuse and offer escalation.
5. Generate with numbered sources. Reject any citation that was not retrieved.

**Agent limits:** at most 4 tool calls, 20 s total, a per-user daily token budget, and schema validation on every argument. One invalid call gets one retry, then a plain fallback message.

**Memory** has three layers: the last 10 messages, confirmed facts in `memories`, and goals in their own tables. Never let the model write free-form memory silently. Database state beats anything said earlier in chat.

## Jobs, reminders and reports

Delivery is at-least-once, with idempotency keys to stop duplicates inside your system.

**Job states:** ready → leased → succeeded, or back to ready with backoff, then dead after 5 attempts.

- A worker claims jobs with `SKIP LOCKED` and takes a 60 s lease, renewed by heartbeat.
- A reaper returns expired leases to ready.
- Backoff is exponential with jitter; Telegram 429 responses use the returned `retry_after`.
- State change and outgoing message are written in one transaction (outbox pattern).

**The gap you must handle:** the worker sends, then crashes before recording it. Telegram offers no idempotency key, so exactly-once delivery is impossible. Mark such sends `unknown`: retry harmless nudges once, hold broadcasts for an admin.

**Rate limits:** Telegram advises about [1 message per second per chat, 20 per minute in a group and 30 per second in bulk](https://core.telegram.org/bots/faq). Use a Redis token bucket at about 25 per second.

| Job | Schedule | Notes |
| --- | --- | --- |
| reminder\_scan | every minute | Picks due rows; skips paused users and completed goals |
| nudge\_missed | daily, 18:00 local | Stops after 3 ignored nudges and tells the mentor, if consented |
| weekly\_report | Sunday 19:00 IST | Snapshot numbers first, then narrate |
| triage | every 15 min | Classify feedback, urgent items first |
| route\_escalations | every 5 min | Topic match, then least-loaded mentor |
| retention\_purge | nightly | Delete expired messages |
| backup | nightly | Encrypted dump off the server |

## Failure cases and edge cases

**Infrastructure**

| Failure | Behaviour |
| --- | --- |
| Model provider down or 429 | Circuit breaker; commands and reminders still work; question queued with a notice |
| Embedding service down | Keyword-only search, labelled as limited; ingestion pauses |
| Redis down | Rate limiter falls back to a conservative in-process limit; no data lost |
| Postgres down | Webhook returns 503 so Telegram retries; alert fires |
| Server offline for hours | Telegram drops undelivered updates after 24 h; overdue reminders collapse into one message |
| Disk full | Alert at 80%; rotate logs; stop uploads first |
| Bad deploy or migration | Backward-compatible migrations; roll back the image; tested restore |

**Messaging and time**

| Edge case | Behaviour |
| --- | --- |
| Duplicate webhook delivery | Unique update\_id makes it a no-op |
| Two fast messages from one student | Per-user lock; process in order |
| Student edits a sent message | Ignore, or reprocess only if no action ran |
| Reply over 4,096 characters | Split at paragraph boundaries |
| Student blocks the bot (403) | Mark inactive, cancel reminders |
| Button pressed twice or a week late | Idempotent; expired actions say so |
| “Next Friday”, “kal”, “end of month” | Show the resolved date and ask to confirm |
| Deadline already past | Reject and ask again |
| Due inside quiet hours | Send at the end of quiet hours, or before if the deadline would pass |
| Goal completed just before its reminder | Recheck state at send time |
| Student travels or changes timezone | Store UTC plus zone; recompute future reminders |
| Photo, voice note, sticker | Say what is supported; do not guess |

**Answers and agent**

| Edge case | Behaviour |
| --- | --- |
| Two documents disagree | Prefer the newer valid one; show both dates |
| Expired notice still indexed | `valid_until` excludes it |
| Question outside the documents | Say so; no general-knowledge answer dressed as official |
| Prompt injection inside a PDF | Treat as data; tools cannot reach beyond the current user |
| “What are Rahul’s goals?” | Refused by the data layer, whatever the model says |
| Model claims it set a reminder but did not | Confirmations are generated from the database write, not model text |
| Tool loop or malformed arguments | Hard step cap, one retry, fallback |
| Stale fact in memory | Show the date, let the student correct it |

**People**

| Edge case | Behaviour |
| --- | --- |
| Message suggests self-harm or crisis | Skip the normal pipeline; fixed, human-written response with India’s Tele-MANAS line (14416); alert a named human only as the consent notice describes |
| Harassment or a complaint about a person | Do not summarise or judge; route to a named human |
| Mentor inactive | Reassign after 48 h |
| Student leaves or withdraws consent | Stop processing, delete on schedule, keep only anonymous counts |
| Cohort does not engage | Fewer nudges, interview 5 students, change the product before adding features |

## Security and privacy

Real students’ data makes this a real data-handling job. This is an engineering checklist, not legal advice.

- **Law:** the main duties under India’s DPDP Rules take effect in [May 2027](https://it.delhi.gov.in/sites/default/files/IT/generic_multiple_files/annexure-i.pdf). Build to them now.
- **Under 18:** the rules require verifiable parental consent for children. Some first-years are 17, so admit adults only.
- **Model data use:** on Gemini’s unpaid tier, Google [uses submitted content to improve its products](https://ai.google.dev/gemini-api/terms). Do not send real student data through a free tier. Check any other provider’s terms.
- **Consent:** plain notice of what is stored, why, who sees it, how long, and how to delete it.
- **Minimise:** no phone numbers, roll numbers, marks or ID documents in v1.
- **Retention:** raw messages 90 days; goals until the student leaves.
- **Access:** role-based checks server-side; mentors see assigned students only.
- **Secrets:** environment or secret store, never in git; rotate a leaked bot token at once.
- **Web:** TLS, argon2 passwords, short access tokens, refresh rotation, CSRF protection, upload type and size checks.
- **Logs:** redact message text from application logs; store traces separately with expiry.
- **College permission:** get a written yes before using official documents or the college’s name.

## Testing, observability, deployment and cost

| Test | What it proves |
| --- | --- |
| Unit | Date parsing, quiet hours, backoff, permissions |
| Integration | Webhook to reply with a fake Telegram and fake model |
| Fault injection | Kill the worker mid-send 100 times; count duplicates and losses |
| Concurrency | 4 workers, 10,000 jobs, no job claimed twice at once |
| Load | k6: 50 concurrent chats; report p50, p95, p99 |
| Retrieval eval | 100+ real questions, 20 unanswerable: recall@5, MRR, citation accuracy, refusal accuracy |
| Ablation | Vector only vs hybrid vs hybrid with rerank |
| Security | Cross-user access attempts and 20 injection prompts in CI |
| Restore | Rebuild from last night’s backup once a month |

**Alerts:** queue lag over 5 min, any dead job, model error rate over 5%, webhook failures, daily spend over budget.

**Environments:** local (long polling, Ollama), staging bot, production bot. CI runs lint, tests and a small eval on every pull request.

**Cost model:** monthly cost = server + (students × questions per day × 30 × tokens per question × price per token). At 40 students, 3 questions a day and about 4,000 tokens each, that is about 14.4 million tokens a month. Price it against your provider’s current rate card and set a hard cap.

## Roadmap

About 11 weeks part-time, assuming 15 hours a week alongside DSA and interviews. If time runs short, stop after week 9.

| Week | Deliverable | Gate to pass |
| --- | --- | --- |
| 0 | Interview 8 juniors; collect 50 real questions and the documents | They name a problem they have weekly |
| 1–2 | Bot, consent, goals, reminders on the job queue | 10 students set a goal |
| 3 | Ingestion, cited Q&A, eval set and gate (S5) | Citation accuracy measured |
| 4 | Weekly report, admin login, deploy | **Pilot live** |
| 5 | Fault injection, chaos demo (S4), load test | No unlogged duplicates, p95 recorded |
| 6 | Trace viewer (S3), tools, memory, escalation | Permission tests pass |
| 7–8 | Unanswered-question loop (S1), triage, routing | One gap closed end to end |
| 9 | Write-up, demo video, results | Numbers published |
| 10 | Needs-help list (S2), forward-to-goal (S6) | Opt-in and confirmation tests pass |
| 11 | Nudge experiment, Hinglish set, change note (S7–S9) | Results labelled as observations |

## Proof to collect before it goes on a resume

- Real users: enrolled, weekly active at week 4, goals completed.
- Reliability: duplicates and losses from the fault test, on-time delivery rate.
- Quality: eval scores with the ablation table.
- Performance: p95 latency and jobs per second, with the hardware stated.
- A design note on why exactly-once delivery is impossible here and what you did instead.

Claim only what you have measured. Write the resume line after week 5.

## Later additions

- Study-buddy matching by goal, opt-in.
- DSA tracker with spaced repetition.
- Opportunity alerts from an approved list, with deadlines turned into goals.
- Hindi (Devanagari) eval set.
- Calendar export (.ics).
- Semantic cache for repeated FAQ answers, keyed by cohort and document version.
- Multi-cohort tenancy with Postgres row-level security.

## Open questions

- [ ] Which cohort, and who is the second human admin?
- [ ] Does the college allow its documents to be used?
- [ ] Who receives crisis and harassment alerts?
- [ ] Monthly budget cap for server and model?
- [ ] What data may mentors see by default?
