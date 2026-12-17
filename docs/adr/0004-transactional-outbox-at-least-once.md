# ADR-0004: Transactional outbox and explicit `unknown` delivery

- Status: Accepted
- Date: 2026-12-17
- Source: `AGENTS.md` section 7; build spec "Jobs, reminders and reports" and S4.

## Context

Telegram has no idempotency key for `sendMessage`. A worker can crash after Telegram
accepts a message and before the outcome is recorded. Exactly-once delivery is
therefore impossible. Silent duplicates or lost messages are both unacceptable.

## Decision

- All outbound Telegram messages are rows in `outbox`. No other module calls
  `sendMessage`.
- The state machine is `pending -> sending -> sent | failed | unknown`, plus
  `pending -> failed` when cancelled. `sending` carries a lease (`lease_token`,
  `lease_until`), `attempts`, `next_attempt_at`, `last_error`, `failed_reason`,
  `unknown_retried_at` and a unique `idempotency_key`.
- Delivery is done in short transactions around an out-of-transaction send:
  commit sending claim → recheck wantedness → acquire rate tokens → call Telegram →
  commit outcome. Never hold a DB transaction across a network call.
- Outcomes: 200 → `sent` + `telegram_message_id`; 429 → `pending` with
  `retry_after`; 403 → `failed`, mark user inactive, cancel reminders; other 4xx →
  `failed`; 5xx/timeout/connection error or expired sending lease → `unknown`.
- Unknown policy: retry-once kinds (`reply`, `nudge`, `reminder`, `reminder_bundle`,
  `consent_notice`, operational alerts) are retried once and the retry is logged
  (`unknown_retried_at`, audit/metric/span); broadcast-class rows (`broadcast`,
  `change_note`, `report_delivery`) wait for an explicit admin action. No silent
  resend of broadcasts.
- Cancelled rows become `failed` with `failed_reason='cancelled'`. Expired
  `sending` leases are moved to `unknown` by the outbox reaper.
- Exactly-once delivery is never claimed in docs, UI or resume text.

## Consequences

- At-least-once delivery plus logged duplicate risk for the narrow crash window.
- Recheck at send time (goal open, user active/consented, quiet hours, daily nudge
  cap) prevents sending stale or unwanted nudges.
- Per-chat exclusion in the claim query plus rate limits bounds concurrent sends.
- Failpoint hooks (`after_claim`, `after_sending_commit`, `after_send`,
  `before_job_complete`) are part of the first delivery slice so S4 chaos tests can
  prove invariants later.

## Alternatives rejected

- Inline sends from jobs/agent: no lease/outcome audit, duplicates and lost rows on
  crash are unobservable.
- Sagas/2PC with Telegram: Telegram offers no such API.
- Retrying every unknown blindly: risks duplicate broadcasts, which is why those wait
  for an admin.
