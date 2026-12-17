# MentorLoop

MentorLoop is a planned Telegram assistant for one adult student cohort (25-40 people).
It is designed as a **reliability-first accountability system with a chat front end**:
cited answers from cohort documents, goal tracking with reminders, admin/mentor
operations, and measured retrieval quality.

Status: **design/greenfield**. No application code has been implemented yet. The source
of truth for product intent is:

- [`AGENTS.md`](AGENTS.md) — implementation instructions and invariants for coding agents.
- [`MentorLoop build spec.md`](MentorLoop%20build%20spec.md) — product/build spec.
- [`docs/`](docs/README.md) — audited architecture, decisions, blueprint and operations.

## Core invariants

- `user_id` and `cohort_id` come from authenticated context, never model output.
- Every student-owned query is scoped in the repository layer.
- All outbound Telegram messages go through `outbox`; no direct `sendMessage` elsewhere.
- No network call inside an open DB transaction.
- State change and caused jobs/outbox rows commit in one transaction.
- Model output never writes directly to DB; validated handlers do.
- Confirmations are rendered from committed rows, not model text.
- Documents/forwarded messages/feedback are untrusted data.
- No message text/tokens/secrets in application logs.
- No real student data in git, fixtures, CI or free model tiers.

## Planned stack

Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 async + asyncpg, Alembic,
PostgreSQL 16 + pgvector, Redis, bge-m3 via Ollama (1024d), `ModelProvider` interface
(hosted paid tier in production, Qwen/Ollama dev), Jinja + HTMX, pytest + Testcontainers,
ruff, mypy --strict, Docker Compose, Caddy, OpenTelemetry, Prometheus.

## Planned commands

These are the target interface from `AGENTS.md` (to be created by the first scaffold
slice):

```bash
make up       # compose: postgres, redis, ollama
make migrate  # alembic upgrade head
make check    # ruff, mypy, unit + integration tests
make eval     # retrieval eval against baseline
make chaos    # failpoint suite
```

## Documentation

Start at [`docs/README.md`](docs/README.md). Key documents:

- [00 Executive summary](docs/00-executive-summary.md)
- [01 Project audit](docs/01-project-audit.md)
- [02 Architecture](docs/02-architecture.md)
- [10 Implementation blueprint](docs/10-blueprint-implementation-plan.md)
- [13 Glossary](docs/13-glossary.md)

## Current status

- Docs: available
- Code: not started
- Tests/evals/chaos: not run
- Pilot blockers: see open questions in [01-project-audit.md](docs/01-project-audit.md)
  and [14-risk-register.md](docs/14-risk-register.md)
