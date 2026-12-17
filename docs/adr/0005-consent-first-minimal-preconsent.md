# ADR-0005: Consent-first onboarding with minimal pre-consent storage

- Status: Proposed (clarifies F1 and invariant 1)
- Date: 2026-12-17
- Source: build spec F1, "Security and privacy"; `AGENTS.md` invariant 1; audit A3.

## Context

F1 requires: "No data stored before consent beyond the Telegram ID." Telegram still
delivers `/start` and retries webhook updates, and we need to reply with a consent
notice and validate an invite code. The spec's `messages.telegram_update_id` dedup
cannot apply before consent if no message row may exist.

## Decision

- Before consent, the only durable row allowed is a minimal `users` row with
  `telegram_id` and lifecycle `status` (`pending_consent`), no profile fields, no
  message text, no update ids. If a row is not needed to enqueue the fixed consent
  notice, do not create it at all; a fixed notice can be enqueued to the Telegram chat
  id via the outbox with `user_id` null and chat id.
- Pre-consent updates are handled idempotently: the same invite-code validation and
  fixed notice are safe to repeat. Duplicate protection is Redis `SETNX` with a short
  TTL keyed by a hash of `update_id`/`telegram_id`; losing Redis only causes a harmless
  duplicate notice, and no text is stored.
- On consent confirmation, one transaction creates/updates the user (role `student`,
  cohort from the invite code, timezone, quiet hours), inserts the `consents` row with
  `purpose='core_service'`, `notice_version`, `granted_at`, consumes invite usage, and
  enqueues the welcome message. Only from this point onward are `telegram_updates`,
  messages, goals and traces written.
- Adults only (18+). The consent screen asks for explicit confirmation; invite-only
  cohort membership is the main control. No DOB, phone, roll number, marks or ID
  documents are collected in v1. If an admin learns a member is under 18, the account
  is removed.
- Separate purposes: `core_service` (required), `mentor_insights` (opt-in for risk
  flags/mentor sharing beyond assigned goals/check-ins). Consent notice describes
  storage, purpose, who sees data, retention and deletion, and names the crisis
  contact policy.

## Consequences

- Invariant "no data before consent beyond Telegram ID" is testable: a test asserts no
  message/profile rows exist for a pre-consent Telegram id.
- A duplicate consent notice is possible on webhook retry before Redis has the key;
  this is accepted as harmless.
- Full deletion/withdrawal workflow is defined in doc 08; invite codes live in
  `invite_codes` with hashed codes and usage counters.

## Alternatives rejected

- Storing full inbound messages before consent to dedup: directly violates F1.
- Using Redis as the only consent state: loses durable consent record; not allowed.
- Collecting age/DOB documents: unnecessary data collection; contradicts minimisation.
