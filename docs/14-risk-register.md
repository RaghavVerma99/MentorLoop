# 14 — Risk Register

Status key: Open / Mitigated by design / Blocked on human decision.

| ID | Risk | Impact | Likelihood | Status | Mitigation / owner |
| --- | --- | --- | --- | --- | --- |
| R-01 | Students stop using bot after week 1 | Pilot fails product goal | Medium-High | Open | Week-0 interviews; ship 3 core slices first; measure WAU; reduce nudges if noisy. Owner: Raghav. |
| R-02 | Duplicate reminder sent after crash | Trust loss | Medium | Mitigated by design | Outbox leases/reaper/unknown policy; chaos gate S4. Must be implemented and tested. |
| R-03 | Lost reminder/job | Missed deadline support | Medium | Mitigated by design | Durable Postgres jobs/outbox; 503 on undurable webhook; reaper; alerts. |
| R-04 | Cross-user/cohort data leak | Severe privacy incident | Low-Med | Mitigated by design | Scope in all repo/tool methods; SEC matrix; no model-supplied ids. |
| R-05 | Prompt injection causes unauthorized action | Data leak / wrong action | Medium | Mitigated by design | Untrusted-data prompts, strict tool schemas, scoped handlers, no dangerous tools, injection corpus CI. |
| R-06 | Model outage blocks core flows | Bot feels broken | Medium | Mitigated by design | Commands/buttons deterministic; deferred answers on separate partition; circuit breaker. |
| R-07 | Free-tier model used with real data | Privacy/compliance violation | Medium | Blocked | OQ-06: select paid no-training provider; config guardrails; never real data in CI. |
| R-08 | College permission missing for docs | Legal/trust issue | Unknown | Blocked | OQ-02 written permission before pilot ingestion. |
| R-09 | Crisis alert has no human owner | Safety failure | High if unowned | Blocked | OQ-03 named contact and response expectation before pilot. |
| R-10 | Under-18 participant enrolled | DPDP/consent risk | Medium | Mitigated by design | Adults-only attestation + invite-only; remove discovered minor; residual risk documented. |
| R-11 | Budget overrun from model usage | Cost surprise | Medium | Partially mitigated | OQ-04 budget cap; token/spend caps; per-trace cost; alerts. |
| R-12 | Reranker dependency adds ops/latency | Miss latency target | Medium | Open | ADR-0009 fallback to RRF; benchmark on target hardware (OQ-09). |
| R-13 | Retrieval quality poor for Hinglish | Wrong/refused answers | Medium | Mitigated by design | bge-m3, FTS benchmark, separate Hinglish eval slice, S8. |
| R-14 | Queue partition mistake blocks commands | Bad UX during outages | Medium | Mitigated by design | ADR-0003 partition rules; integration tests. |
| R-15 | Backup exists but restore fails/privacy wrong | Data loss / deletion breach | Medium | Open | Monthly restore drill; deletion re-apply after restore; OQ-08 key owner. |
| R-16 | Admin auth bug exposes traces/data | Severe privacy incident | Low-Med | Mitigated by design | Argon2id, rotating refresh tokens, CSRF, RBAC, audit, SEC tests. |
| R-17 | Schema/migration blocks deploy | Downtime | Medium | Mitigated by design | Expand/contract migrations, backup before deploy, image rollback first. |
| R-18 | Scope creep delays pilot | No measurable pilot | High | Open | Slice gates; stop after week 9; S1/S2/S6-S9 post-pilot where possible. |

## Review cadence

- Revisit before Slice 1 (scaffold), Slice 3 (RAG/provider), Slice 4 (pilot launch), and
  after pilot week 4 metrics.
- Any incident creates/updates a risk entry and a test/runbook action.
