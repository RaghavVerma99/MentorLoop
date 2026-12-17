# 11 — Deployment and Operations

## 1. Topology

One small Linux server runs Docker Compose behind Caddy:

| Service | Purpose | Notes |
| --- | --- | --- |
| `caddy` | TLS termination, reverse proxy | Auto HTTPS via Let's Encrypt; only `/tg/webhook` and admin routes public; `/metrics`, `/healthz`, `/readyz` restricted to internal network/scrape. |
| `api` | FastAPI webhook + admin/mentor UI | Uvicorn; no Telegram/model/embedding calls in request path. |
| `worker` | Queue consumer, scheduler, outbox delivery | Same image as api, different entry point; heartbeat/delivery loops; failpoints disabled in prod. |
| `postgres` | PostgreSQL 16 + pgvector | Named volume; tuned for small server; `pg_dump` backup source. |
| `redis` | Rate limits/cache | Not a source of truth; persistent volume optional (loss acceptable). |
| `ollama` | Local bge-m3 + Qwen dev | Dev/staging or optional embedding in prod; production generation uses hosted paid provider. |
| `prometheus`, `grafana`, `otel-collector` | Metrics, dashboards, traces | Optional profile in Compose; internal network only. |

Hardware baseline to verify before pilot (OQ-09): 2 vCPU / 4 GB RAM minimum for
api+worker+Postgres+Redis alone; 4 vCPU / 8–16 GB if running bge-m3 and a dev Qwen
locally alongside everything. Measure with load/chaos reports and record hardware with
latency numbers.

Health endpoints: `/healthz` = process alive (no dependency calls); `/readyz` = DB
reachable and migrations at head (Redis down does not make it unready, since Redis is
non-durable; show warning metric); `/metrics` internal-only.

Environments:

- **local**: Compose with long polling or fake Telegram; Ollama dev models; eval fixtures.
- **staging**: staging bot + staging domain + webhook; synthetic/test data only.
- **production**: production bot + production domain + webhook; real consented cohort;
  paid model provider; chaos env forbidden (startup check fails if `ENV=production` and
  `MENTORLOOP_CHAOS=1`).

## 2. Configuration (names only, no secret values)

| Variable | Purpose |
| --- | --- |
| `ENV` | `local`/`staging`/`production`; gates chaos and secure cookies. |
| `DATABASE_URL` | Postgres async DSN (secret). |
| `REDIS_URL` | Redis URL. |
| `TELEGRAM_MODE` | `longpoll` (local) or `webhook` (staging/prod). |
| `TELEGRAM_BOT_TOKEN` | Bot token (secret). |
| `TELEGRAM_WEBHOOK_SECRET` | Webhook secret token (secret; also set via `setWebhook`). |
| `TELEGRAM_API_BASE_URL` | Default Telegram API; fake server URL in tests. |
| `MODEL_PROVIDER`, `MODEL_NAME`, `MODEL_BASE_URL`, `MODEL_API_KEY` | Provider abstraction config (key secret). |
| `OLLAMA_URL`, `EMBEDDING_MODEL`, `RERANKER_URL`, `RERANKER_MODEL` | Local models; reranker disabled if URL empty. |
| `DAILY_TOKEN_BUDGET_PER_USER`, `DAILY_SPEND_CAP_USD`, price table JSON | Budgets/cost. |
| `QUIET_FROM_DEFAULT`, `QUIET_TO_DEFAULT`, `DEFAULT_TIMEZONE` | Onboarding defaults. |
| `SESSION_ACCESS_TTL`, `SESSION_REFRESH_TTL`, `COOKIE_SECURE` | Admin auth. |
| `ADMIN_BOOTSTRAP_*` / CLI secret | First admin provisioning, rotated after setup. |
| `INVITE_CODE_PEPPER` | Hash/validate invite codes (secret). |
| `LOG_LEVEL`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `METRICS_ENABLED` | Observability. |
| `MENTORLOOP_CHAOS`, `FAILPOINT` | Chaos only; startup assertion blocks production. |
| `BACKUP_RECIPIENT` | Public key/recipient for encrypted backup. |
| `CRISIS_ALERT_CHAT_IDS` / responder config | Named human alert sink per OQ-03 (secret-ish). |

Secrets live in env/secret store on the server; `.env` is git-ignored; images contain
no secrets. Rotate bot token/webhook secret/model key/DB password on leak or suspicion.

Initial bot setup (production): set webhook URL + `secret_token` via a script/Make
target; verify `getWebhookInfo`; local uses long polling (`getUpdates` loop) without
public webhook.

## 3. Deploy, migrations and rollback

1. Backup before schema-changing deploy (runbook below).
2. Build/tag image; CI passes `make check`, smoke eval; staging deploy first when
   schema changes.
3. Run `alembic upgrade head` with owner role using expand/contract migrations
   (backward compatible with previous image where possible).
4. Start/restart `api` then `worker` (or rolling if multiple workers); check
   `/healthz`, `/readyz`, queue metrics, fake-free smoke (admin login, webhook secret
   rejection, one test user message on staging).
5. Rollback: if bad image, redeploy previous image tag. Migrations are backward
   compatible, so image rollback is the first action; `alembic downgrade` only for
   explicitly reversible migrations with owner approval. Never edit an applied migration.
6. Restore drill monthly from last night's backup; record duration and checks.

Scheduler: periodic jobs are enqueued by a scheduler loop in the worker; duplicate
scheduling is harmless because of unique idempotency keys (`scan:*`, `report:*`,
`purge:*`), and a Postgres advisory lock can elect one scheduler for cleanliness.

## 4. Backups and restore

- Nightly encrypted logical dump (`pg_dump` custom/compressed) plus needed config
  (not secrets in plaintext), checksummed, copied off the server; encrypted with a key
  whose private part is not on the server (OQ-08 for recipient; default: pause real-data
  pilot until key is set).
- Retention: e.g. 14 daily + 4 weekly (document actual policy in runbook); backup
  failure alerts and a missed-backup check job.
- Restore procedure: provision clean Postgres, decrypt with offline key, restore dump,
  run migrations check, verify row counts/health, re-apply any pending user deletions
  recorded after backup timestamp so withdrawn users are not resurrected, then switch
  app traffic. Test monthly and record result.
- Redis needs no backup (rates/cache only).

## 5. Runbooks

| Situation | Steps |
| --- | --- |
| **Model provider down / 429** | Circuit breaker opens automatically; commands/reminders keep running; deferred answers queue on `user:{id}:deferred` with bounded retries. Check `model_errors_total`, breaker state, provider status/keys. If prolonged, notify cohort via admin broadcast (preview/approve) or pause deferred jobs; do not switch real data to free tier. |
| **Embedding service down** | Retrieval falls back to keyword-only and labels limited; ingestion pauses/retries. Restart Ollama/service; confirm `/readyz`/metrics; failed ingestion can be retried by admin. |
| **Reranker down** | RRF fallback with `rerank_fell_back_total`; no action unless persistent (consider disabling via config; rerun eval if changing). |
| **Redis down** | Rate limiter falls back to conservative in-process limits; queues/outbox unaffected. Restart Redis; confirm fallback metric returns to normal; no data restore needed. |
| **Postgres down** | Webhook returns 503 so Telegram retries; alert fires. Restore service; if corruption, restore from backup per section 4; verify queue/outbox recover via leases/reaper; drain with fake Telegram first if testing. |
| **Queue lag > 5 min / dead jobs** | Check worker health, leases, DB connections. Admin dead-letter view shows failures; fix cause then retry dead row (audit logged). Do not bulk-retry unknown broadcasts. |
| **Outbox unknown / broadcast held** | Review admin hold queue: inspect kind/attempts/error (no message text in logs—use outbox row in admin). For broadcasts, explicitly resend only after verifying recipients/dedup; log decision. For stuck `sending`, reaper moves to `unknown`. |
| **403 wave (students blocked bot)** | Check `outbox_delivery_total{outcome=403}`; users marked inactive, reminders cancelled; no retry. Comms/admin can reach them outside bot; investigate bot token/webhook compromise. |
| **Disk >80%** | Alerts fire; rotate/compress logs; stop uploads first (reject new ingestion), prune old backups/volumes per retention, expand disk. Never delete Postgres WAL/volume blindly. |
| **Bad deploy / migration** | Roll back image; if migration issue, stop worker, restore backup if downgrade unsafe, verify queue/outbox state, communicate. |
| **Bot token or webhook secret leak** | Rotate token via BotFather immediately, update secret store, call `setWebhook` with new secret, restart api/worker, revoke old token; audit logs/admin sessions; review outbox/audit for abuse; note incident. |
| **Consent withdrawal / deletion request** | Verify user identity via admin process; set status `deleting`, cancel reminders/stop processing, run purge (or wait nightly), confirm owned rows removed/anonymised, keep only anonymous counts; log ticket/audit without content. Backups expire per retention; record pending deletion for restore drill. |
| **Crisis/harassment alert** | Follow escalation policy to named human (OQ-03); fixed response already sent by safety gate; no model-generated advice; document incident per policy with minimum data. |
| **Eval gate regression** | Inspect report by slice (answerable/unanswerable/Hinglish), compare prompt/chunking changes; fix regression; changing baseline requires its own commit with reason. |

## 6. Cost model

Monthly cost = server + (students × questions/day × 30 × tokens/question × price/token)
+ any reranker/embedding local compute included in server.

At 40 students, 3 questions/day, ~4,000 tokens each:
`40 × 3 × 30 × 4,000 = 14,400,000` tokens/month (~14.4M). Price against the chosen
provider's current rate card, add a hard monthly cap with alerts at 80%/100%, and track
cost per trace (tokens in/out from provider response). Local embeddings/reranker cost
is server CPU/RAM, not per-token. Dev/local uses Ollama; no real data on free tiers.
Publish measured token/cost numbers only after the pilot runs.
