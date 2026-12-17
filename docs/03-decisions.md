# 03 — Decisions

Architecture Decision Records live in [`docs/adr/`](adr/). `AGENTS.md` requires an ADR
before adding Celery, Kafka, LangChain, a separate vector database, a JS framework, or
any other significant dependency/boundary change. The ADRs below also record the
resolutions of the audit findings in [01-project-audit.md](01-project-audit.md).

| ADR | Decision | Status | Notes |
| --- | --- | --- | --- |
| [0001](adr/0001-single-python-codebase-two-processes.md) | One Python codebase, API + worker processes | Accepted | From spec/AGENTS; no microservices. |
| [0002](adr/0002-postgres-single-store.md) | Postgres for rows, vectors, full-text, jobs, outbox | Accepted | No separate vector DB or broker. |
| [0003](adr/0003-own-queue-and-partitions.md) | Own Postgres queue, leases, reaper, partition rules | Accepted; partition rules Proposed | `user:{id}`, `user:{id}:deferred`, `goal:{id}`, `NULL` scans. |
| [0004](adr/0004-transactional-outbox-at-least-once.md) | Transactional outbox; at-least-once with `unknown` | Accepted | No exactly-once claim. |
| [0005](adr/0005-consent-first-minimal-preconsent.md) | Consent-first onboarding; minimal pre-consent storage | Proposed | Clarifies pre-consent dedup. |
| [0006](adr/0006-telegram-webhook-security.md) | Telegram webhook secret + dedup + long polling dev | Accepted | `telegram_updates` dedup post-consent. |
| [0007](adr/0007-model-provider-boundary.md) | `ModelProvider` interface; paid prod; no free tier | Accepted | Provider choice open (OQ-06). |
| [0008](adr/0008-hybrid-retrieval-eval-gated.md) | Hybrid retrieval, RRF, citations, eval-gated refusal | Accepted | Full-text config benchmarked on Hinglish. |
| [0009](adr/0009-reranker-choice.md) | Reranker model/runtime | Proposed | OQ-07; fallback is RRF order. |
| [0010](adr/0010-admin-auth-and-ui.md) | Jinja + HTMX; argon2id; rotating refresh tokens | Accepted | Details in docs 04/08. |
| [0011](adr/0011-prompts-traces-eval-gate.md) | Versioned prompt files, traces, eval gate | Accepted | Baseline change needs its own commit. |
| [0012](adr/0012-privacy-retention-consent-purposes.md) | Retention, consent purposes, audit maintenance | Proposed | Clarifies DPDP and deletion semantics. |

## How to change a decision

1. Open a new ADR (or amend a Proposed one) with context, decision, consequences and
   rejected alternatives.
2. Update this table and any affected doc.
3. For an Accepted invariant decision, get owner approval and note the commit/reason.
4. Eval baseline changes always require a separate commit with a written reason.
