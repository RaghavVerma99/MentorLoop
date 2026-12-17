# MentorLoop Documentation

Status: design baseline, December 2026. No application code exists yet. The repository
currently contains `AGENTS.md` and `MentorLoop build spec.md`; everything in `docs/`
is a plan derived from them. Items marked **Proposed** need owner approval before code
depends on them.

## Reading order

1. [Executive summary](00-executive-summary.md) — one-page overview and pilot priorities.
2. [Project audit](01-project-audit.md) — what exists, what is missing, risks, open
   questions.
3. [Architecture](02-architecture.md) — processes, modules, flows, latency budgets.
4. [Decisions](03-decisions.md) and [ADRs](adr/) — why the stack and boundaries are what
   they are.
5. [Data model](04-data-model.md) — tables, constraints, ownership, retention.
6. [Queue, reminders and delivery](05-queue-reminders-delivery.md) — job lifecycle,
   outbox state machine, quiet hours, failpoints.
7. [Agent, RAG and memory](06-agent-rag-memory.md) — safety gate, routing, tools,
   retrieval, confirmation, memory, evals.
8. [Edge cases](07-edge-cases.md) — expected behaviour and enforcement for each case.
9. [Security and privacy](08-security-privacy.md) — threat model, DPDP checklist,
   security CI gate.
10. [Testing, evals and observability](09-testing-evals-observability.md) — test matrix,
    chaos, eval methodology, metrics and alerts.
11. [Implementation blueprint](10-blueprint-implementation-plan.md) — vertical slices,
    milestones, gates, feature traceability.
12. [Deployment and operations](11-deployment-operations.md) — Compose topology, env,
    migrations, backups, runbooks, cost.
13. [API and tool contracts](12-api-tool-contracts.md) — endpoint/tool/action schemas.
14. [Glossary](13-glossary.md) — shared terminology.
15. [Risk register](14-risk-register.md) — risks, mitigations, review cadence.
16. [Open questions tracker](15-open-questions.md) — canonical unresolved decisions.

## Conventions

- **Invariants** from `AGENTS.md` are binding. If a document appears to conflict with
  them, `AGENTS.md` wins and the conflict is a bug in the document.
- Timestamps are stored in UTC (`timestamptz`); user-facing dates and quiet hours use
  the user's IANA timezone.
- "Must" means required for the milestone where the feature lands. "Phase 2" means not
  in the first pilot slice.
- Test identifiers in this docs set (for example `Q-01`, `E-01`, `SEC-01`) are intended
  to become test names or markers.
- Design documents are not migrations. DDL fragments in [04-data-model.md](04-data-model.md)
  are sketches to be turned into reviewed Alembic migrations, one slice at a time.

## Status legend

| Status | Meaning |
| --- | --- |
| Accepted | Decided for the project, consistent with `AGENTS.md` and the build spec. |
| Proposed | Recommended in this docs set; needs explicit owner approval before implementation. |
| Open | Needs a human decision; listed in [01-project-audit.md](01-project-audit.md). |
