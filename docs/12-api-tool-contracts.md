# 12 — API and Tool Contracts (Design)

This is a design-level contract for the first implementation slices. Request/response
fields may be refined during implementation, but invariant-related fields (`Scope`,
idempotency, confirmation, auth) must not be weakened.

## 1. HTTP endpoints

### Public / Telegram

| Method | Path | Auth | Purpose | Notes |
| --- | --- | --- | --- | --- |
| POST | `/tg/webhook` | Telegram secret header | Receive Telegram update | Verify `X-Telegram-Bot-Api-Secret-Token`; body cap 1 MiB; dedup; enqueue; return 200 fast; 503 only when durable write fails. |

### Admin/mentor auth

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/auth/login` | none (CSRF-exempt bootstrap endpoint uses rate limit + SameSite/origin rules) | Password login, sets access+refresh cookies |
| POST | `/auth/refresh` | refresh cookie + CSRF | Rotate refresh token; revoke family on reuse |
| POST | `/auth/logout` | access cookie + CSRF | Revoke session/family |

Auth payload (design): `email`/`username` + `password`. No self-signup. Errors are
generic.

### Admin routes (access token + CSRF for state changes)

| Method | Path | Role | Purpose |
| --- | --- | --- | --- |
| POST | `/admin/documents` | admin | Upload PDF/DOCX/Markdown; validate; enqueue ingestion |
| DELETE | `/admin/documents/{id}` | admin | Mark removed; exclude from retrieval |
| GET | `/admin/students` | admin/mentor | List cohort students; mentor sees assigned only |
| GET | `/admin/students/{id}` | admin/mentor | Student detail (goals/check-ins; risk flags only if permitted) |
| GET | `/admin/reports/{week}` | admin | Weekly cohort report (and student report links) |
| POST | `/admin/broadcasts` | admin | Create preview draft |
| POST | `/admin/broadcasts/{id}/approve` | admin | Approve/send (second click/state transition) |
| GET | `/admin/jobs?state=dead` | admin | Dead-letter queue |
| POST | `/admin/jobs/{id}/retry` | admin | Reset/re-enqueue dead job with audit |
| GET | `/admin/feedback` | admin | Feedback/triage queue |
| GET | `/admin/gaps` | admin/mentor | Unanswered-question clusters (S1) |
| POST | `/admin/gaps/{id}/publish` | admin | Publish reviewed answer as document |
| GET | `/admin/traces/{id}` | admin | Trace viewer (audited) |
| GET | `/admin/outbox?state=unknown` | admin | Unknown/held deliveries |

### Ops

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/healthz` | internal | Process alive |
| GET | `/readyz` | internal | DB reachable, migrations current |
| GET | `/metrics` | internal | Prometheus metrics |

## 2. Telegram command contracts

| Command | Model? | Behaviour |
| --- | --- | --- |
| `/start <invite>` | no | Invite + 18+ consent + timezone/quiet hours onboarding. |
| `/help` | no | Static supported commands and limits. |
| `/goals` | no | List own goals with state/deadlines. |
| `/done [goal]` | no | Deterministic check-in flow/button selection. |
| `/snooze` | no | Deterministic snooze for latest eligible reminder action. |
| `/pause` | no | Pause proactive nudges (`nudges_paused=true`). |
| `/ask <question>` | route may use model | Force question path; safe degradation on provider down. |
| `/mydata` | no | Show categories, memories, deletion/withdrawal entry points. |
| `/forget` | no | List memories with per-item delete buttons. |

## 3. Tool contracts (model-visible)

All tools receive server-injected `Scope`. Model never supplies `user_id`/`cohort_id`.
Args use Pydantic `extra="forbid"`.

```python
class SearchDocsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=5, ge=1, le=5)

class ListGoalsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: Literal["active", "paused", "completed", "cancelled"] | None = None

class CreateGoalArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=3, max_length=120)
    deadline: AwareDatetime
    cadence: Literal["daily", "weekly", "none"]

class LogCheckinArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal_id: int
    note: str = Field(default="", max_length=500)
    percent: int = Field(ge=0, le=100)

class SetReminderArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal_id: int
    at: AwareDatetime

class RememberArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: Literal["target_role", "skills", "preferences"]
    value: str = Field(min_length=1, max_length=200)

class EscalateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: Literal["curriculum", "assignment", "logistics", "career", "wellbeing_admin", "other"]
    summary: str = Field(min_length=5, max_length=800)
```

Tool result (design):

```python
class ToolResult(BaseModel):
    status: Literal["ok", "needs_confirmation", "refused", "degraded", "error"]
    data: dict[str, object] = {}
    user_message: str | None = None
```

## 4. Callback/action contract

- `callback_data`: `act:{pending_action_id}` only.
- `pending_action_id` is UUID from `pending_actions`.
- Consume query is conditional on `user_id`, `consumed_at IS NULL`, `expires_at > now()`.
- Action kinds include: confirm/cancel tool writes, done, snooze, stop, delete memory,
  withdraw consent confirmation, feedback rating.

## 5. Job/outbox payload contracts

Jobs and outbox payload/context are strict Pydantic models by type. IDs only; no raw
secrets. Example job payloads:

- `process_update`: `{update_id, telegram_id, chat_id, user_id?, kind}`
- `ingest_document`: `{document_id, cohort_id, document_key, version}`
- `answer_deferred`: `{user_id, cohort_id, message_id, query_text_hash}` (or stored
  message reference; no prompt secrets)
- `weekly_report`: `{cohort_id, iso_week}`

Outbox `context` stores ids only (`goal_id`, `reminder_ids`, `broadcast_id`,
`trace_id`, `report_id`) for rechecks/audit.

## 6. Error/response conventions

- Webhook: 200 on durable accept/no-op; 503 on DB failure/unavailable; 401/403 on bad
  secret.
- Admin HTML forms: PRG/HTMX partial with explicit error banners; no stack traces.
- API JSON errors: `{code, message, request_id}`; message safe/redacted.
- Never return other users' existence details from scoped resources (404/403 as chosen
  consistently per route policy; prefer 404 for cross-user resource IDs).
