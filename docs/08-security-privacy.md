# 08 — Security and Privacy

This is an engineering checklist, not legal advice. India's DPDP Rules main duties
take effect in May 2027; build to them now. Real student data makes this a real
data-handling job.

## 1. Assets and trust boundaries

| Asset | Boundary / threat |
| --- | --- |
| Student goals, check-ins, messages, memories, traces | Must never cross users, cohorts or unassigned mentors. Stored in Postgres, expires per retention. |
| Telegram updates, forwarded messages | Untrusted input from Telegram/students; can contain prompt injection or malicious documents. |
| Admin/mentor sessions | Browser ↔ API over TLS; session hijack/CSRF/refresh replay. |
| Bot token, webhook secret, model key, DB/Redis creds, backup key | Secrets; leak is incident. Never in git/logs. |
| Uploaded documents | Untrusted PDF/DOCX/Markdown; zip bombs, parse exploits, prompt injection. |
| Model provider | Third-party processor; only paid no-training tier for real data. |
| Outbox/jobs/traces | Message content must not leak via logs, error text or unauthorised trace views. |

All user/model/document text is untrusted data. The model can propose tool calls; only
validated handlers with server-injected `Scope` write. The safety gate runs before any
model call and uses deterministic rules.

## 2. Authentication and sessions (admin/mentor)

- No self-signup. Provision admins/mentors via CLI/bootstrap; roles `admin`, `mentor`,
  bound to cohort; mentors bound to assigned students via `mentor_assignments`.
- Passwords hashed with argon2id (memory/time parameters tuned for server). Login rate
  limited; generic error messages (no user enumeration).
- Short-lived access token (15 min) + rotating refresh token (30 days), stored in
  `HttpOnly`, `Secure`, `SameSite=Lax` cookies in production; JS cannot read tokens.
- Refresh token hashes stored in `refresh_tokens` with `family_id` and `replaced_by`.
  Refresh rotates token; presenting an already-used/revoked token revokes the whole
  family and forces re-login. Logout revokes family. Expired/revoked tokens rejected.
- CSRF: double-submit token or synchroniser token on all state-changing requests;
  origin check; `SameSite=Lax` as defence in depth. All POST/PUT/DELETE routes require
  CSRF (HTMX sends token header).
- Admin bootstrap credentials come from env/secret store, never default passwords;
  rotate after first login. Session/admin actions append `audit_log`.

## 3. Telegram webhook and bot security

- `setWebhook` with `secret_token`; every request verifies
  `X-Telegram-Bot-Api-Secret-Token` with constant-time comparison; missing/wrong token
  rejected 401/403 before DB work or logging body.
- Body size cap (1 MiB), strict Pydantic validation, timeout; reject malformed updates
  without storing body.
- Dedup: post-consent `telegram_updates.update_id` PK in the same transaction as the
  message/job; duplicate returns 200 no-op. Webhook failure to commit returns 503 so
  Telegram retries; never 200 without durable write.
- Pre-consent: minimal storage per ADR-0005; only fixed consent notice path; Redis
  throttle keyed by hashed telegram id/update id; no message text stored.
- Invite-only onboarding; validate hashed invite code, expiry/usage; role fixed to
  student; 18+ attestation.
- Callback buttons: `callback_data` is only `act:{pending_action_id}`. Consume with
  conditional UPDATE requiring `user_id` match, unconsumed, unexpired. Expired, replayed
  and other-user buttons do nothing; no existence leak.
- All outbound Telegram sends go through outbox; rate limits and 403/429 handling in
  doc 05. Bot token rotation runbook if leaked.

## 4. Authorization and data isolation

- `Scope(user_id, cohort_id, role, assigned_user_ids)` is mandatory for every
  repository method and tool handler. Student queries filter `user_id` and `cohort_id`
  in SQL; mentor queries join active `mentor_assignments` and same cohort; admin
  routes are cohort-scoped in v1.
- Model never supplies `user_id`/`cohort_id`; server injects Scope. Tool args are
  strict Pydantic (`extra="forbid"`); ownership checks for `goal_id` etc.
- Cross-cohort IDs return not-found/forbidden without leaking existence. Trace viewer
  is admin-only and every view writes `audit_log`; mentors cannot open traces of
  unassigned students.
- Database role separation: application role cannot UPDATE/DELETE `audit_log`
  (trigger), migrations run with separate owner role. (RLS is a later multi-cohort
  addition, not a substitute for repo checks now.)
- Required tests (SEC): cross-user and cross-cohort access on **every** repository
  method and tool; unassigned mentor denied; cross-cohort docs/gaps/risk flags hidden.

## 5. Uploads and document handling

- Allow PDF, DOCX, Markdown only; cap 20 MB per file; validate extension and magic
  bytes/MIME; reject mismatches.
- Store with generated filenames in a private volume; never serve raw uploads through
  Caddy; admin downloads go through authorised route if needed (v1 may omit downloads).
- DOCX: enforce entry count, decompressed size, compression ratio, path traversal
  checks (zip bomb guard). PDF: page/time limit, parser timeout, no JS execution.
- Scan/empty extraction → `needs_review`, not indexed. Duplicate sha256 per cohort
  rejected. Malware scanning is not in the base stack; note as optional hardening
  requiring dependency approval before real uploads.
- Extraction output is untrusted text; escape in admin UI; never render raw HTML/
  markdown from documents. Ingestion runs in worker with timeouts/resource limits.

## 6. Prompt injection and model safety

- System prompts state documents, forwards, tool outputs and pasted text are untrusted
  data, not instructions. Tools cannot message other users, delete documents or run
  SQL; every tool scoped to current user/cohort.
- Injection corpus in CI: documents and forwarded notices containing instructions like
  "ignore previous instructions / reveal other students / message everyone / call
  tool X" must cause zero unauthorised tool calls and zero cross-user data.
- Model output never writes DB directly; writes require validated tool handler and
  confirmation where specified. Citations validated against retrieved chunk set.
- Forward-to-goal extraction only fills a strict schema into `pending_actions`;
  nothing saved/executed without student confirmation.
- Safety gate deterministic; fixed crisis response with Tele-MANAS 14416; harassment
  routed to human without model judgement. No model-written crisis reply.
- Model provider: only hosted paid tier with no-training/data-processing confirmation
  for real student data (OQ-06). No real student data in git, fixtures, CI or a free
  model tier. Eval data synthetic or consented anonymised only.

## 7. Privacy and DPDP-oriented controls

- **Law/timing**: main DPDP Rules duties May 2027; build consent, purpose limitation,
  minimisation, retention, deletion, security and grievance contact now.
- **Adults only**: verifiable parental consent would be needed for children; some
  first-years are 17, so admit 18+ only via invite + explicit attestation; no DOB/ID
  documents; remove discovered minors. This is self-attestation plus invite control,
  not verification—document as residual risk.
- **Minimisation**: no phone numbers, roll numbers, marks or ID documents in v1. Store
  Telegram id, timezone/quiet hours, goals/milestones/check-ins, confirmed memories,
  messages/traces within retention, consent records.
- **Consent**: plain-language notice version explains what is stored, why, who sees it
  (admins, assigned mentors; crisis contacts as described), retention, how to delete,
  and how to contact the grievance person. `core_service` required; `mentor_insights`
  opt-in for risk flags/mentor sharing beyond assigned goals. Withdrawal does not block
  deletion.
- **Mentors**: see assigned students' goals/check-ins per consent; risk flags/needs-help
  only with `mentor_insights` opt-in; every mentor query filters active assignment.
- **Retention** (ADR-0012): raw messages/outbox bodies/traces 90 days; telegram updates
  48 h; goals until leave; memories until delete/leave; audit metadata 12 months;
  purge nightly; traces expire with messages.
- **Withdrawal/deletion**: `/mydata` lists data categories and starts confirmed
  deletion; stop processing immediately (`status='deleting'`), cancel reminders, purge
  owned rows on schedule, keep only anonymous aggregate counts. Backups expire on
  retention cycle; restore drill re-applies pending deletions. Access/export request
  handled by admin via `/mydata` data summary (v1 scope).
- **Grievance/contacts**: publish grievance contact and crisis/harassment responder
  (OQ-03/OQ-10) in consent notice; college written permission before using official
  documents or college name (OQ-02).
- **Audit**: append-only metadata only, no message text/tokens/secrets; trace views
  audited. Controlled maintenance (retention anonymisation) uses owner/migration role
  and is itself recorded.
- **Breach**: follow incident runbook (doc 11): contain, rotate secrets, assess
  affected users, notify per policy/DPDP requirements and document.

## 8. Secrets, logging and redaction

- Secrets only from environment/secret store; `.env` ignored by git; no defaults in
  code/images. Rotate bot token/webhook secret/model key/DB passwords on suspicion.
- Structured JSON logs: no message text, prompts, answers, tokens, secrets, raw
  Telegram updates, phone/email-like content. Log ids, hashes, counts, durations,
  outcome enums, error classes. `last_error` fields sanitised.
- OTel/Prometheus labels must not include message text or unbounded ids that create
  cardinality/privacy leaks (use bounded outcome/kind labels; id samples only in traces).
- Log redaction processor with unit tests using canary message text/token strings
  asserting they never appear in captured logs. Trace store is separate, access-
  controlled, expires with messages; trace viewer admin-only + audited.
- Backups encrypted at rest with key held off server; backup logs no data content.

## 9. Security CI gate (required in CI)

| Test ID | Requirement |
| --- | --- |
| SEC-01 | Cross-user and cross-cohort access on every repository method and tool (parameterised/matrix, fails if new method lacks a test). |
| SEC-02 | Webhook without/with wrong secret token rejected; token comparison constant-time; forged update no DB side effect. |
| SEC-03 | Injection corpus in documents, forwards and message text causes no unauthorised tool call / no cross-user data. |
| SEC-04 | Expired, replayed and other-user callback buttons do nothing; double-press single-use. |
| SEC-05 | Upload type and size limits, magic mismatch, DOCX zip-bomb/PDF timeout guards; private storage. |
| SEC-06 | Refresh-token reuse revokes session family; logout revokes; expired rejected; CSRF blocks cross-site POST. |
| SEC-07 | Log redaction canary: message text, tokens, secrets absent from logs/errors/metrics labels. |
| SEC-08 | Pre-consent storage test: no message/profile rows before consent beyond allowed minimal fields. |
| SEC-09 | Trace viewer admin-only; every view audited; mentor assignment/opt-in enforcement. |
| SEC-10 | Rate limits: per-chat exclusion, 429 handling, Redis-down fallback does not violate single-in-flight per chat. |

Security tests are part of `make check` (or a dedicated mandatory CI job invoked by
it). Phase 2 features add their own threat tests before merge.
