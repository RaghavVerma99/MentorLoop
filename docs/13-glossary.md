# 13 — Glossary

| Term | Meaning |
| --- | --- |
| **Scope** | Server-side authorization context passed to every repository/tool handler: `user_id`, `cohort_id`, `role`, and assignment info for mentors. Never supplied by the model. |
| **Outbox** | DB table for all outbound Telegram messages. The only path to `sendMessage`. |
| **Job** | Durable background work row claimed by workers (`ready/leased/succeeded/dead`). |
| **Lease** | Time-limited claim on a job or outbox row (`lease_token`, `lease_until`). Lost lease means side effects must roll back. |
| **Reaper** | Process that recovers expired leases (requeue or dead/unknown). |
| **Partition key** | Job ordering key. Jobs in the same partition are processed in order; backoff can block later jobs in that partition. |
| **Idempotency key** | Unique key preventing duplicate side effects (Telegram update, reminder, report, outbox row, etc.). |
| **At-least-once delivery** | A message may be sent again after an uncertain crash; duplicates are controlled/logged, not silently ignored. |
| **Unknown delivery** | Telegram send outcome uncertain (timeout/5xx/crash after send). Not treated as sent or failed blindly. |
| **Pending action** | DB row representing a user-confirmed action waiting for button press (create goal, set reminder, escalate, etc.). |
| **Safety gate** | Deterministic pre-model check for crisis/harassment; returns fixed human-written response. |
| **RAG** | Retrieval-augmented generation: retrieve relevant cohort document chunks, then generate an answer constrained to them. |
| **Hybrid retrieval** | Vector + full-text candidate retrieval fused with RRF. |
| **RRF** | Reciprocal Rank Fusion (`k=60`) used to merge vector and keyword rankings. |
| **Chunk key** | Stable citation key `{document_key}:{section_path}:{ordinal}`; not a DB id. |
| **Trace** | Per-answer record of prompt version, outcome, tokens/cost, and debug spans. |
| **Span** | Timed sub-step inside a trace (retrieval, model, tool, delivery, etc.). |
| **Eval gate** | CI check that fails when retrieval metrics drop below baseline beyond tolerance. |
| **Failpoint** | Test-only crash hook (`after_claim`, `after_send`, etc.) used by chaos suite. |
| **Dead letter** | Job that exhausted attempts (`attempts >= 5`) or is invalid; requires alert/admin action. |
| **Hinglish** | Mixed Hindi/English text; evaluated as a separate slice. |
| **DPDP** | India's Digital Personal Data Protection framework; rules' main duties take effect May 2027. |
| **Mentor insights** | Opt-in consent purpose allowing risk flags/mentor visibility beyond core service. |
| **NeedsConfirmation** | Agent outcome where a write was proposed but not executed until button confirmation. |
| **Degraded** | Typed outcome when dependencies/budgets prevent full answer; commands/reminders may still work. |
