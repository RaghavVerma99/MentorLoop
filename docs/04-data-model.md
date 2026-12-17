# 04 — Data Model

This is a design specification, not an applied migration. DDL fragments are sketches
to be turned into reviewed Alembic migrations, one vertical slice at a time. `AGENTS.md`
invariants 1, 2 and 5 are binding: student-owned rows carry `user_id` and `cohort_id`,
every repository method takes a `Scope`, and state changes commit with their jobs/outbox
rows.

## 1. Conventions

- PostgreSQL 16, `timestamptz` in UTC for all instants; user-facing conversion uses
  IANA timezone stored on `users.timezone` (never a fixed offset).
- `bigint GENERATED ALWAYS AS IDENTITY` primary keys for domain/queue tables; UUIDs
  for externally referenced action/session ids (`gen_random_uuid()`).
- Enums are `text` + `CHECK` constraints (easier backward-compatible migrations than
  PostgreSQL enum types).
- Student-owned tables include `user_id` and `cohort_id` even when derivable through a
  parent, so repo queries and indexes filter directly and denormalised values cannot
  drift (set from `Scope`/trigger in the same transaction).
- No phone numbers, roll numbers, marks, ID documents or DOB collected in v1.
- Soft deletion only where audit/retrieval requires it (`documents.status`); personal
  data deletion follows the retention/withdrawal rules in section 8.
- `audit_log` is append-only for the application role; a trigger blocks UPDATE/DELETE.

## 2. Entity overview

```mermaid
erDiagram
  users ||--o{ consents : grants
  users ||--o{ goals : owns
  users ||--o{ messages : sends
  users ||--o{ memories : confirms
  users ||--o{ sessions : has
  users ||--o{ outbox : receives
  users ||--o{ traces : generates
  users ||--o{ feedback : gives
  users ||--o{ escalations : raises
  users ||--o{ risk_flags : flagged_by
  goals ||--o{ milestones : has
  goals ||--o{ checkins : has
  goals ||--o{ reminders : schedules
  documents ||--o{ chunks : contains
  documents ||--o{ gaps : closes
  gaps ||--o{ gap_questions : collects
  traces ||--o{ spans : has
  messages ||--o{ feedback : rated
  experiments ||--o{ assignments : assigns
  users ||--o{ assignments : assigned
  users ||--o{ mentor_assignments : mentors
```

(Mentors are `users` with `role='mentor'`; `mentor_assignments` links mentor to
student.)

Core ownership columns:

| Table group | Owner columns | Notes |
| --- | --- | --- |
| users / consents / sessions | `user_id` (user is the owner) | Admin/mentor sessions reference admin user rows. |
| goals, milestones, checkins, reminders | `user_id`, `cohort_id` | Reminders also carry `goal_id`. |
| memories, messages, traces, feedback, escalations, risk_flags | `user_id`, `cohort_id` | All student-owned. |
| outbox | `user_id` nullable (consent notice/broadcast), `cohort_id` nullable | `chat_id` is Telegram chat id. |
| documents, chunks, gaps | `cohort_id` | Cohort documents, not user-owned. |
| jobs | no owner column; partition key/payload carry ids | Payload ids are validated against Scope/user. |

## 3. Tables

### 3.1 Identity, consent and onboarding

**users**

| Column | Type / constraint |
| --- | --- |
| id | bigint identity PK |
| telegram_id | bigint UNIQUE NULL (admins/mentors may have no Telegram id; students have it) |
| role | text NOT NULL DEFAULT 'student' CHECK IN ('student','mentor','admin') |
| cohort_id | bigint NULL REFERENCES cohorts(id) — NULL only for pre-consent/admin bootstrap |
| timezone | text NOT NULL DEFAULT 'Asia/Kolkata' (IANA) |
| quiet_from | time NOT NULL DEFAULT '22:00' |
| quiet_to | time NOT NULL DEFAULT '08:00' |
| nudges_paused | boolean NOT NULL DEFAULT false |
| status | text NOT NULL CHECK IN ('pending_consent','active','inactive','deleting','deleted') |
| created_at / updated_at | timestamptz NOT NULL DEFAULT now() |

Before consent only `telegram_id`, `status='pending_consent'`, timestamps may exist
(ADR-0005). `cohorts(id, name, timezone, created_at)` is minimal; the pilot has one
cohort. Index: unique `telegram_id`; `(cohort_id, status)`.

**consents**: `id`, `user_id`, `cohort_id`, `purpose` CHECK IN
('core_service','mentor_insights'), `notice_version`, `granted_at`, `withdrawn_at`,
`created_at`. Partial unique index `(user_id, purpose) WHERE withdrawn_at IS NULL`.

**invite_codes**: `id`, `cohort_id`, `code_hash UNIQUE`, `role` default 'student',
`expires_at`, `max_uses`, `uses` default 0, `revoked_at`, `created_at`.

**mentor_assignments**: `id`, `mentor_id`, `student_id`, `cohort_id`, `assigned_at`,
`revoked_at`. Partial unique `(mentor_id, student_id) WHERE revoked_at IS NULL`;
CHECK `mentor_id <> student_id`. Mentor repository queries join active assignments.

**sessions**: `id uuid PK`, `user_id`, `created_at`, `expires_at`, `revoked_at`.

**refresh_tokens**: `id uuid PK`, `session_id`, `family_id uuid`, `token_hash UNIQUE`,
`replaced_by uuid NULL`, `expires_at`, `used_at`, `revoked_at`, `created_at`.
Presenting a used/revoked token revokes the family (SEC auth test).

### 3.2 Telegram dedup, messages and pending actions

**telegram_updates** (post-consent only): `update_id bigint PK`, `user_id`,
`telegram_id`, `kind` ('message','callback_query','edited_message','other'),
`received_at`, `expires_at` (48 h purge). Dedup insert uses `ON CONFLICT DO NOTHING`.

**messages**: `id`, `user_id`, `cohort_id`, `direction` CHECK
('inbound','outbound'), `kind` ('text','command','button_result','system'), `text`
(redactable/purgeable), `telegram_update_id bigint UNIQUE NULL`,
`telegram_message_id bigint NULL`, `trace_id bigint NULL`, `created_at`, `expires_at`
NOT NULL (default created_at + 90 days). Indexes `(user_id, created_at DESC)` for last
10 messages, `(trace_id)`, `(expires_at)` for purge. Outbound rows are inserted when
the outbox outcome commits (linked via `outbox_id`).

**pending_actions**: `id uuid PK DEFAULT gen_random_uuid()`, `user_id`, `cohort_id`,
`tool` text NOT NULL, `args jsonb NOT NULL`, `expires_at NOT NULL`, `consumed_at NULL`,
`created_at`. Index `(user_id, expires_at)` and `(expires_at) WHERE consumed_at IS NULL`.
Callback data is `act:{id}` (well under 64 bytes). Consume only with:

```sql
UPDATE pending_actions
SET consumed_at = now()
WHERE id = :id AND user_id = :user_id
  AND consumed_at IS NULL AND expires_at > now()
RETURNING tool, args;
```

`tool` values include confirmation tools (`create_goal`, `set_reminder`, `remember`,
`escalate`, `forward_goal`) and direct button actions (`complete_goal`,
`snooze_reminder`, `pause_goal`, `delete_memory`, `withdraw_consent`, `feedback_up`,
`feedback_down`). Args never contain `user_id`/`cohort_id`; those come from Scope.

### 3.3 Goals, check-ins and reminders

**goals**: `id`, `user_id`, `cohort_id`, `title` (3–120 chars), `deadline timestamptz`
(validated future at write), `cadence` CHECK ('daily','weekly','none'), `state` CHECK
('active','paused','completed','cancelled'), `ignored_nudges smallint default 0`,
`created_at`, `updated_at`, `completed_at`. Index `(user_id, state)`; `(cohort_id,
state)` for reports/risk.

**milestones**: `id`, `goal_id`, `user_id`, `cohort_id`, `title`, `due_at NULL`,
`ordinal`, `done_at NULL`, `created_at`. Ownership consistent with goal.

**checkins**: `id`, `goal_id`, `user_id`, `cohort_id`, `note NULL` (max length in app,
e.g. 500), `percent smallint CHECK 0..100`, `source` ('command','button','tool'),
`created_at`. Index `(goal_id, created_at DESC)`; `(user_id, cohort_id, created_at)`.

**reminders**: `id`, `goal_id`, `user_id`, `cohort_id`, `kind` text (e.g.
`deadline_24h`, `deadline_1h`, `checkin_due`, `snooze`), `due_at timestamptz`,
`state` CHECK ('pending','queued','sent','cancelled','skipped','failed'), `variant
NULL` (S7 experiment variant), `created_at`, `updated_at`, `sent_at`, `cancelled_at`.
UNIQUE `(goal_id, kind, due_at)`. Index `(state, due_at)` for `reminder_scan`; `(user_id,
state, due_at)`.

### 3.4 Queue and outbox

**jobs** — canonical from `AGENTS.md` (do not change columns without an ADR):

```sql
CREATE TABLE jobs (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  type            text NOT NULL,
  payload         jsonb NOT NULL,
  partition_key   text,
  priority        smallint NOT NULL DEFAULT 5,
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
-- Added: reaper lookup and lease uniqueness
CREATE INDEX jobs_lease ON jobs (lease_until) WHERE state = 'leased';
```

The claim SQL is the one in `AGENTS.md` section 6; completion/failure must use
`WHERE id = :id AND lease_token = :token AND state = 'leased'`. Payload schemas are
Pydantic models per `type`; `last_error` is a sanitised error class/message, never raw
message text/tokens.

**outbox**:

| Column | Type / constraint |
| --- | --- |
| id | bigint identity PK |
| user_id | bigint NULL REFERENCES users(id) |
| cohort_id | bigint NULL |
| chat_id | bigint NOT NULL |
| kind | text NOT NULL CHECK IN ('reply','nudge','reminder','reminder_bundle','report_delivery','broadcast','change_note','escalation_alert','admin_alert','consent_notice','system') |
| body | text NOT NULL (each row ≤ 4096 chars after splitting) |
| parse_mode | text NOT NULL DEFAULT 'plain' CHECK IN ('plain','HTML') |
| state | text NOT NULL DEFAULT 'pending' CHECK IN ('pending','sending','sent','failed','unknown') |
| idempotency_key | text NOT NULL UNIQUE |
| attempts | smallint NOT NULL DEFAULT 0 |
| next_attempt_at | timestamptz NOT NULL DEFAULT now() |
| lease_token | uuid NULL |
| lease_until | timestamptz NULL |
| telegram_message_id | bigint NULL |
| last_error | text NULL (sanitised, no message/token) |
| failed_reason | text NULL (e.g. `blocked`, `cancelled`, `bad_request`, `cancelled_by_admin`) |
| unknown_retried_at | timestamptz NULL |
| context | jsonb NOT NULL DEFAULT '{}' (ids only: goal_id, reminder_ids, broadcast_id, trace_id, report_id) |
| created_at / updated_at / sent_at | timestamptz |

Indexes: `(state, next_attempt_at, id) WHERE state='pending'`; `(chat_id) WHERE
state='sending'` (per-chat exclusion); `(lease_until) WHERE state='sending'` (reaper);
`(user_id, kind, sent_at)` for daily nudge quota; `(expires_at)` if body-purge job uses
created_at instead. Outbox body is message content and is purged/redacted after 90 days
in terminal states while keeping metadata.

### 3.5 Documents, chunks, gaps

**documents**: `id`, `cohort_id`, `document_key` (stable logical key across versions),
`title`, `filename`, `mime`, `sha256`, `version int`, `status` CHECK
('processing','needs_review','live','superseded','failed','removed'), `valid_until
NULL`, `storage_path` (private volume), `page_count`, `error` (sanitised), `uploaded_by
NULL`, `created_at`, `live_at`, `superseded_at`, `removed_at`.
Constraints: UNIQUE `(cohort_id, sha256)`; UNIQUE `(cohort_id, document_key, version)`;
partial unique `(cohort_id, document_key) WHERE status = 'live'` (one live version).

**chunks**: `id`, `document_id`, `cohort_id`, `chunk_key` (stable
`{document_key}:{section_path}:{ordinal}`), `ordinal`, `section`, `page_from`,
`page_to`, `token_count`, `text`, `tsvector` (GIN indexed; configuration chosen by
Hinglish benchmark), `embedding vector(1024)`, `embedding_model`, `created_at`.
UNIQUE `(document_id, chunk_key)`; indexes: GIN on `tsvector`, HNSW on `embedding`
`vector_cosine_ops`, btree `(cohort_id, embedding_model)`. Retrieval always adds
`cohort_id`, `status='live'`, validity and `embedding_model = :active_model`.

**gaps**: `id`, `cohort_id`, `question`, `embedding vector(1024)`, `embedding_model`,
`state` CHECK ('open','answered','in_review','published','closed'), `document_id NULL
REFERENCES documents(id)`, `created_at`, `updated_at`. **gap_questions**: `gap_id`,
`message_id UNIQUE`, `created_at`. Nearest open gap in same cohort uses cosine ≥ 0.82
with matching `embedding_model`; if embeddings are unavailable, do not silently attach.

### 3.6 Agent traces, feedback, escalations, reports, experiments

**traces**: `id`, `user_id`, `cohort_id`, `prompt_version`, `outcome` CHECK
('Answered','Refused','NeedsConfirmation','Escalated','Degraded'), `tokens_in`,
`tokens_out`, `cost numeric(12,6)`, `created_at`, `expires_at` (default +90 days).
Index `(user_id, created_at DESC)`, `(expires_at)`.

**spans**: `id`, `trace_id REFERENCES traces(id) ON DELETE CASCADE`, `kind`
('safety','router','retrieval','embedding','rerank','model','tool','delivery',
'validation'), `started_at`, `ms`, `data jsonb` (query, chunk keys/scores, tool args/
result ids, model name, errors; no secrets; expires with trace). Trace viewer is
admin-only and every view appends `audit_log`.

**feedback**: `id`, `user_id`, `cohort_id`, `message_id`, `trace_id NULL` (copied from
the rated message), `rating smallint CHECK IN (-1, 1)`, `text NULL`, `category NULL`,
`cluster_id NULL`, `state` ('new','triaged','closed'), `created_at`, `updated_at`.
UNIQUE `(user_id, message_id)` so one rating per message; a 👎 always points to exactly
one message and therefore at most one trace (test asserts every thumbs-down links to
exactly one trace).

**escalations**: `id`, `user_id`, `cohort_id`, `topic`, `summary`, `text_sent`, `state`
CHECK ('open','assigned','resolved','returned_to_admin','cancelled'), `assignee_id
NULL`, `assigned_at`, `first_response_at`, `resolved_at`, `created_at`, `updated_at`.
Unclaimed >48 h returns to admin queue. Daily limit 3/student enforced in handler.

**reports**: `id`, `cohort_id`, `kind` CHECK ('weekly_cohort','weekly_student',
'change_note'), `user_id NULL`, `period_start`, `period_end`, `iso_week`, `snapshot
jsonb` (SQL numbers), `narrative text`, `state` CHECK
('draft','preview','approved','sent'), `approved_by NULL`, `created_at`, `sent_at`.
Unique per cohort/kind/period/user using `UNIQUE NULLS NOT DISTINCT` (PG15+) or an
expression index. Numbers in `snapshot` are computed by SQL before any model call.

**risk_flags** (S2): `id`, `user_id`, `cohort_id`, `iso_week`, `rule` CHECK
('missed_2_checkins','deadline_3d_no_progress'), `evidence jsonb NOT NULL`,
`created_at`. UNIQUE `(user_id, iso_week, rule)`. Generated only for students with
active `mentor_insights` consent; mentors see active assigned students only.

**experiments** (S7): `id`, `experiment_id text UNIQUE`, `name`, `variants jsonb`,
`state`, `created_at`, `ended_at`. **assignments**: `experiment_id`, `user_id`,
`variant`, `assigned_at`; UNIQUE `(experiment_id, user_id)`. Variant is stable hash of
`(experiment_id, user_id)`; recorded on each reminder/outbox row.

**audit_log**: `id`, `actor_user_id NULL`, `actor_role`, `cohort_id NULL`, `action`,
`target_type`, `target_id`, `metadata jsonb NOT NULL DEFAULT '{}'` (no message text,
tokens or secrets), `created_at`. Trigger rejects UPDATE/DELETE from app role.
Indexes `(cohort_id, created_at)`, `(target_type, target_id)`.

## 4. Repository contract and ownership enforcement

Every repository method receives `Scope`:

```python
@dataclass(frozen=True)
class Scope:
    user_id: int | None      # authenticated actor; None only for system jobs
    cohort_id: int
    role: Literal["student", "mentor", "admin", "system"]
    assigned_user_ids: frozenset[int] = frozenset()  # resolved in SQL for mentors
```

Rules:

- Student-owned reads/writes include `user_id = scope.user_id AND cohort_id =
  scope.cohort_id` in the SQL `WHERE`, not in Python filtering or prompts.
- Mentor reads join `mentor_assignments` on active assignment and same cohort. Mentor
  cannot see unassigned students (security test).
- Admin views are cohort-scoped in v1. Cross-cohort IDs return not-found/forbidden
  without leaking existence.
- System jobs use `role='system'` with a fixed cohort in the payload and still filter
  by owner ids from payload; never accept `user_id` from model args.
- Writes that change state and create reminders/jobs/outbox rows use one transaction
  and `SELECT ... FOR UPDATE` where a concurrent update (goal complete vs reminder send)
  could race.

## 5. Indexes, vector and full-text notes

- HNSW cosine index on `chunks.embedding`; test filtered queries (cohort + status +
  validity + model) against exact search at pilot scale. Tune `hnsw.ef_search` (and
  iterative scan if available in the installed pgvector) so selective filters return
  enough candidates; record results in eval/recall tests.
- Full-text uses a `tsvector` generated column or trigger-maintained column; the
  configuration (`simple` vs `english`) is selected by Hinglish benchmark before the
  migration is finalized. Keep the choice documented in the eval report and migration.
- Add indexes only with evidence from query plans; the listed indexes cover claim,
  reaper, partition ordering, reminder scan, purge, last-10 messages, trace lookup and
  feedback linkage.

## 6. Retention and purge

Nightly `retention_purge` job (idempotent, batched, no long transactions) deletes or
anonymises expired rows; it writes a metric/audit summary without message text.

| Data | Default retention | Action on expiry |
| --- | --- | --- |
| messages.text | 90 days (`expires_at`) | delete row (or null text + keep metadata; default delete) |
| outbox.body | 90 days after terminal state | delete body/redact; keep state/idempotency/metadata 90 days more if needed for support |
| traces/spans | 90 days (`expires_at`) | delete (cascade spans) |
| feedback.text | 90 days or when linked message is purged | delete free text; keep anonymous rating counts if needed |
| telegram_updates | 48 hours | delete |
| pending_actions | 7 days after expiry/consumption | delete |
| gaps / gap_questions | until closed + 180 days | delete question/ids or anonymise; published document remains |
| goals, milestones, checkins, memories | until student leaves/deletes | delete on confirmed withdrawal/account deletion |
| documents/chunks | until admin removes/supersedes | superseded chunks may be deleted after trace expiry; removed document chunks deleted |
| sessions/refresh_tokens | expiry + 30 days | delete |
| audit_log | 12 months metadata | controlled maintenance anonymisation; never contained message text |
| risk_flags | 90 days | delete |
| reports | 1 year | snapshot numbers are aggregate; change notes approved; delete/anonymise after period |

Withdrawal/account deletion (doc 08) sets `users.status='deleting'`, cancels reminders,
stops processing, and runs the purge job; anonymous aggregate counts may remain.

## 7. Migration rules

- Alembic only; never edit an applied migration.
- Expand/contract for zero/low-downtime: add nullable columns/tables → deploy code
  that writes both/reads new → backfill in batches → add constraints → remove old in a
  later migration.
- Migrations that add `NOT NULL` or indexes on large tables use safe locks/`CREATE INDEX
  CONCURRENTLY` where appropriate.
- Back up before deploys; rollback image first, rollback migration only when reversible;
  restore drill monthly (doc 11).
