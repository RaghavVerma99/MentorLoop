# ADR-0012: Privacy retention, consent purposes and audit-log maintenance

- Status: Proposed (clarifies build spec "Security and privacy" and S2)
- Date: 2026-12-17
- Source: build spec security checklist, F1/F6/F9/S2; `AGENTS.md` invariants 8–10.

## Context

Real students' data makes this a real data-handling job. India's DPDP Rules main
duties take effect May 2027. We need concrete consent purposes, retention/deletion
mechanics, and a way to stay append-only in normal operation while still deleting
personal data on withdrawal/retention.

## Decision

- Purposes: `core_service` (required for onboarding; message handling, goals,
  reminders, cited Q&A, reports) and `mentor_insights` (opt-in; risk flags and mentor
  sharing beyond assigned goals/check-ins). Consent rows carry `purpose`,
  `notice_version`, `granted_at`, `withdrawn_at`. A plain-language notice version
  states what is stored, why, who sees it, retention and how to delete it.
- Adults only: invite-only cohort, 18+ attestation at onboarding, no DOB/ID documents.
  Any discovered minor account is removed immediately.
- Data minimisation: no phone, roll number, marks or ID documents in v1. Only Telegram
  id, timezone/quiet hours, goals/milestones/check-ins, confirmed memories, messages
  and traces within retention.
- Retention (defaults): raw messages 90 days; outbox message bodies purged/redacted
  at 90 days after terminal state while keeping delivery metadata; traces/spans and
  their query/answer data 90 days; `telegram_updates` 48 hours; goals/milestones/
  check-ins until student leaves; memories until student deletes them or leaves;
  document versions until removed/superseded (audit keeps metadata); audit_log
  metadata 12 months (no message text/secrets).
- Withdrawal/deletion: `/mydata` shows categories and starts a confirmed deletion;
  processing stops immediately (status `deleting`), reminders cancelled, then a
  purge job deletes/anonymises owned rows on schedule while keeping only anonymous
  aggregate counts. Encrypted backups expire on their retention cycle and are not
  restored into production without re-applying deletions (documented in runbook).
- `audit_log` is append-only for the application: a DB trigger rejects UPDATE/DELETE
  from app roles. It never stores message text, tokens or secrets. Controlled
  maintenance (retention anonymisation) runs via an owner/migration role and is
  itself recorded.
- Logs redact message text, tokens and secrets; tests assert canary strings never
  appear. Model provider must be paid with no-training terms; no free tier with real
  data.

## Consequences

- Deletion has a defined user flow and scheduled purge, not ad-hoc SQL.
- Backup retention must be documented and restore drills include privacy checks.
- `mentor_insights` opt-out is enforced in repository queries for S2/mentor views.

## Alternatives rejected

- Single implicit consent for everything: fails purpose limitation and S2 opt-in.
- Hard-deleting audit rows in normal operation: breaks append-only audit and abuse
  investigation; anonymisation/purge via controlled maintenance is safer.
- Keeping messages/traces indefinitely: violates stated retention and minimisation.
