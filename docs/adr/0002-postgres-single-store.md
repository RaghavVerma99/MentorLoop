# ADR-0002: PostgreSQL as the single durable store

- Status: Accepted
- Date: 2026-12-17
- Source: build spec stack table and data model; `AGENTS.md` stack.

## Context

MentorLoop needs relational data (users, consent, goals, reminders, jobs, outbox,
audit), vector search over cohort documents, and keyword search. At pilot scale the
dataset is small (tens of students, tens to low hundreds of documents).

## Decision

- PostgreSQL 16 with `pgvector` stores all durable state: rows, `vector(1024)` embeddings,
  `tsvector` full-text indexes, `jobs`, `outbox`, traces.
- Vector search uses HNSW (cosine) with exact-search comparison tests and filtered
  recall checks. Full-text uses Postgres `tsvector`/GIN; the `simple` vs `english`
  configuration is chosen by benchmark on Hinglish eval cases.
- Every chunk stores `embedding_model`; queries only compare vectors with the active
  model. Switching embedding models re-embeds live documents into new chunks before a
  single-transaction live switch.
- Redis is used only for ephemeral rate limits/cache; Postgres remains the source of
  truth for queues, dedup and outbox.

## Consequences

- One backup/restore path and transactional guarantees across state + jobs/outbox.
- Retrieval filters (`cohort_id`, `status`, validity, model) happen in SQL, never in
  prompts.
- Memory/CPU for Postgres increases modestly; HNSW index build must be benchmarked at
  pilot document size; selective-filter recall is tested against exact search.

## Alternatives rejected

- Separate vector database: extra operational dependency and sync/consistency risk.
- Redis-backed queue or cache-only state: violates "Redis never the only copy" and
  complicates atomic state + job commits.
- SQLite for dev: Testcontainers runs real Postgres to avoid dialect drift.
