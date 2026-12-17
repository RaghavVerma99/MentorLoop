# 00 — Executive Summary

## What MentorLoop is

MentorLoop is a Telegram assistant for one cohort of 25–40 adult students. It is not a
generic chatbot: it is an accountability system with a chat front end. The pilot must
prove reliability, data isolation and measured answer quality before adding breadth.

## What it must do first (pilot)

1. **Cited Q&A** — answer only from cohort documents; cite document/section; refuse
   when evidence is weak.
2. **Goals with reminders** — create/track goals, confirm writes, send reminders on
   time with no silent duplicates.
3. **Weekly report** — SQL numbers, model-written narrative only.

Phase 2 adds memory, tool actions, routing, triage and admin console depth. Standout
features (S1–S9) are staged after the pilot core is reliable.

## What makes it technically hard

| Hard part | Why it matters | Design answer |
| --- | --- | --- |
| Duplicate/lost reminders | Telegram has no send idempotency; workers crash. | Transactional outbox, leases, reaper, explicit `unknown`, idempotency keys. |
| Cross-user data leak | Real student data; model can be wrong/maliciously prompted. | `Scope` in every repo method; server-injected ids; security tests on every method/tool. |
| Trustworthy answers | RAG can hallucinate citations or answer outside docs. | Hybrid retrieval, citation validation, refusal threshold, eval gate. |
| Safe operation | Crisis/harassment messages and privacy obligations. | Deterministic safety gate, fixed responses, consent-first, retention/purge. |

## Non-negotiable invariants

From `AGENTS.md`: scoped data access; outbox-only sends; no network in DB tx; atomic
state+job/outbox commits; model proposes/validated code writes; confirmations from
committed rows; untrusted inputs; no secrets/text in logs; no real student data in
free tiers/git/CI.

## Current state

- Docs/spec only. No code, migrations, tests, CI, Compose, or eval data.
- The docs in this folder are a design baseline and include proposed decisions that need
  owner approval.

## Decisions needed before pilot

See `01-project-audit.md` open questions `OQ-01..OQ-10`. The blocking ones are: cohort
and second admin, college document permission, crisis/harassment contact, budget cap,
mentor visibility policy, hosted model provider/no-training terms, and consent notice.

## Recommended implementation order

Slice 0 scaffold → consent/webhook/queue/outbox → goals/reminders → ingestion/cited Q&A
+ eval gate → weekly report/admin/deploy (pilot live) → chaos/load → trace viewer/tools/
memory/escalation → S1/S2/S6–S9. Stop after week 9 if time runs short.

## What "done" means

`make check` passes; new behaviour has tests including failure/permission paths; metrics
or traces added; docs updated; no invariant broken. Claim only measured results.
