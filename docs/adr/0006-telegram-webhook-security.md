# ADR-0006: Telegram webhook verification, dedup and local long polling

- Status: Accepted
- Date: 2026-12-17
- Source: build spec HTTP API and security; `AGENTS.md` invariants and queue keys.

## Context

Telegram retries webhook deliveries and an attacker can POST to the public webhook.
The webhook must return 200 fast, deduplicate updates, verify authenticity, and never
lose an accepted update if the process crashes mid-handling.

## Decision

- Production uses `setWebhook` with `secret_token`; `POST /tg/webhook` verifies
  `X-Telegram-Bot-Api-Secret-Token` using constant-time comparison and rejects missing
  or wrong tokens with 401/403. Request body size is capped (Telegram updates are
  small; cap 1 MiB) and parsed with Pydantic.
- Local development uses long polling against Telegram (or fake Telegram server),
  behind a config switch; no webhook tunnel is required.
- Post-consent dedup and enqueue are atomic: in one transaction insert
  `telegram_updates(update_id PK)` with `ON CONFLICT DO NOTHING`; if conflict, commit
  and return 200 no-op. For messages also insert inbound `messages` with unique
  `telegram_update_id`; insert `jobs(type, payload, partition_key='user:{id}',
  idempotency_key='tg:{update_id}')`. Commit, then return 200.
- If Postgres is unavailable or the transaction fails, return 503 so Telegram retries.
  Never return 200 for an update that was not durably recorded.
- Callback queries and edited messages are also deduplicated in `telegram_updates`.
  Edited messages: ignore edits in v1 (edge case table) because acting on an edited
  message could change an action already taken.
- Telegram client sends via outbox only; webhook never calls `sendMessage`.
- Bot token, webhook secret and update bodies are never logged. Only update id hash,
  kind and outcome metrics are logged.

## Consequences

- Duplicate webhook delivery is a no-op for consented users.
- Pre-consent updates use the lighter idempotent path from ADR-0005.
- A forged webhook without the secret token is rejected before any DB work.
- Edited-message support is explicitly out of scope for v1.

## Alternatives rejected

- Dedup only in Redis: Redis loss or failover would allow replayed side effects.
- Processing synchronously in the webhook: violates fast-return and makes model
  latency/failure block Telegram deliveries.
