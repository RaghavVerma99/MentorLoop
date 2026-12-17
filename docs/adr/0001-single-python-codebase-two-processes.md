# ADR-0001: One Python codebase, two processes

- Status: Accepted
- Date: 2026-12-17
- Source: build spec ("Stack and architecture"), `AGENTS.md` layout.

## Context

The pilot serves 25–40 students. We need a webhook/API process that responds quickly,
and a worker that does slow model, embedding, ingestion and delivery work. Splitting
into services or languages would add operational cost without proving anything new.

## Decision

- One Python 3.12 codebase, packaged once, run as two entry points: `api` (FastAPI,
  admin UI) and `worker` (queue consumer + scheduler + outbox sender).
- Import direction strictly `api, queue -> agent, delivery -> rag, repo -> domain`;
  `domain` imports nothing from the app.
- No microservices, no separate frontend framework; admin UI is Jinja + HTMX served by
  the API process.
- Deployment is Docker Compose on one small server behind Caddy.

## Consequences

- Shared types, repositories and tests; simple local development.
- A worker crash does not kill the webhook; webhook writes survive in Postgres.
- Scaling is vertical plus more worker processes on the same Postgres queue, with DB
  per-chat exclusion protecting delivery ordering.
- The API must never hold transactions open while calling Telegram, Redis or models;
  all slow work is enqueued.

## Alternatives rejected

- FastAPI + separate Node/Express frontend: splits codebase for little benefit.
- Separate ingestion/delivery microservices: operational overhead for a 40-user pilot.
- Celery/Kafka: hides the queue mechanics we want to demonstrate; `AGENTS.md` forbids
  them without an ADR and the build spec explicitly wants an own Postgres queue.
