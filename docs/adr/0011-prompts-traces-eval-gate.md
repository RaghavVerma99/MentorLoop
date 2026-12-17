# ADR-0011: Versioned prompts, trace store and eval gate

- Status: Accepted
- Date: 2026-12-17
- Source: build spec S3/S5/S8; `AGENTS.md` sections 8–10.

## Context

We need to know why an answer was generated, link a thumbs-down to exactly one trace,
change prompts safely, and fail CI when retrieval quality drops. Application logs must
not contain message text, so traces are a separate, access-controlled, expiring store.

## Decision

- Every prompt is a versioned file under `app/agent/prompts/` with an embedded
  version string; no inline prompt strings in code. Every trace records
  `prompt_version` and model name. Prompt changes are code changes with eval runs.
- `traces` stores user/cohort, outcome, prompt version, tokens, cost, timestamps and
  `expires_at`; `spans` stores per-step kind, duration and redacted-to-trace data
  (query, retrieved chunk keys/scores, tool calls, model latency, delivery ids).
  Trace data is for the admin-only trace viewer and expires with message retention
  (90 days by default). Every admin view writes an audit row.
- Each assistant message has at most one `trace_id`; feedback references the message,
  so each thumbs-down links to exactly one trace (enforced by schema/tests). S3 viewer
  opens the trace in one click.
- Evals: `evals/cases.jsonl` with `{id, question, lang, relevant_chunk_keys,
  answerable}`, 100+ real questions including at least 20 unanswerable and tagged
  Hinglish cases. Metrics: recall@5, MRR, citation accuracy, refusal accuracy; reported
  separately for answerable, unanswerable and Hinglish. `baseline.json` stores
  thresholds per metric; CI fails if any drops more than 2 points. Baseline changes
  need their own commit with a written reason.
- Evals use synthetic or consented anonymised questions only; no real student data in
  git, fixtures, CI or a free model tier.

## Consequences

- Trace viewer is admin-only; spans include enough data to debug retrieval/model/tool
  steps without scanning app logs.
- Retention purge deletes traces/spans with messages; storage is bounded.
- A deliberately broken chunker/retriever must fail CI, proving the gate works.

## Alternatives rejected

- Logging query/answer text in application logs: violates invariant 9 and retention.
- Storing prompt text only in code without version on trace: cannot attribute quality
  changes to prompt versions.
- Warn-only eval reporting: wouldn't catch regressions; spec requires CI failure.
