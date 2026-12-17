# ADR-0007: ModelProvider boundary, paid production tier, degraded behaviour

- Status: Accepted (interface and paid-tier rule); provider choice Open (OQ-06)
- Date: 2026-12-17
- Source: build spec stack, agent limits, failure cases; `AGENTS.md` invariant 10.

## Context

The app needs chat generation, intent routing, memory extraction, report narration and
feedback classification. A small server cannot serve a good generation model to 40
users at acceptable latency, and free model tiers may use submitted content to improve
products, which is forbidden for real student data.

## Decision

- Define a `ModelProvider` protocol with: chat completion (messages, system prompt,
  optional tool schemas, structured/JSON mode), token usage, latency, request id, and
  typed errors (timeout, rate-limited, auth, invalid-output, provider-down).
- Dev uses Qwen via Ollama (local, fake provider in tests); production uses a hosted
  paid tier with a DPA/no-training confirmation (OQ-06). No real student data goes to
  any free tier. The provider name/model/price are config, not code.
- Prompt files are versioned and loaded by version string; every trace records
  `prompt_version`, model name, tokens_in/out and computed cost from a config price
  table. Per-user daily token budget and global daily spend cap are checked before
  generation; exceeding returns typed `Degraded`/budget message, no provider call.
- Circuit breaker per provider: consecutive timeouts/errors open the circuit; fail fast
  with `Degraded`. Commands/reminders/buttons never call a model. Questions during an
  outage get a short notice and enqueue `answer_deferred` on `user:{id}:deferred`
  partition with bounded attempts; the user is told the answer will arrive later and
  can retry with `/ask`.
- Per-request timeout ≤ 12 s and agent wall ≤ 20 s, max 4 tool calls, one repair for
  invalid tool args; then deterministic fallback.
- Output is always parsed/validated by code (JSON schema/Pydantic); invalid output
  gets one repair or falls back. Model text never writes to the database directly.

## Consequences

- Provider swap requires config and an eval run, not app rewrites.
- Costs are observable per trace and capped globally; pricing changes are config
  changes with audit.
- Model outage degrades Q&A only; cron/commands/nudges keep working.

## Alternatives rejected

- Calling provider SDKs directly across modules: lock-in and inconsistent error
  handling.
- Using a free hosted tier for the pilot: data-use risk and invariant violation.
- Letting the model write memory/goals directly: invariant 6 violation.
