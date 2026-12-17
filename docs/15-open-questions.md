# 15 — Open Questions Tracker

Canonical tracker for unresolved decisions. Update status when answered; link the
resulting ADR/doc change or issue.

| ID | Question | Blocks | Owner | Suggested default / note | Status |
| --- | --- | --- | --- | --- | --- |
| OQ-01 | Which cohort, and who is the second human admin? | Pilot onboarding, admin coverage | Raghav | No pilot launch without named admins. | Open |
| OQ-02 | Does the college allow its documents/name to be used? | Document ingestion, branding | Raghav | Use only self-authored/synthetic docs until written permission. | Open |
| OQ-03 | Who receives crisis and harassment alerts, and with what response expectation? | Safety gate production | Raghav + college | No pilot launch; staging uses test sink only. | Open |
| OQ-04 | Monthly budget cap for server and model? | Provider setup, spend caps | Raghav | Do not enable paid provider without cap; local/dev only. | Open |
| OQ-05 | What data may mentors see by default? | Mentor views, S2 | Raghav + college | Goals/check-ins for assigned mentors with core consent; risk flags opt-in only. | Open |
| OQ-06 | Which hosted model provider, and is no-training/data-processing confirmed? | Production model calls | Raghav | No real student data on any free tier. | Open |
| OQ-07 | Accept reranker dependency (ADR-0009) or ship hybrid RRF only? | Retrieval ablation/S5 | Raghav | Ship hybrid RRF first; add reranker only after approval/benchmark. | Open |
| OQ-08 | Backup encryption recipient/key ownership? | Nightly backup runbook | Raghav | No real-data backups without off-server key ownership. | Open |
| OQ-09 | Server sizing/host (CPU/RAM, especially if local embeddings/reranker)? | Compose deploy, latency | Raghav | Verify 4 vCPU/8-16 GB if local bge-m3 + reranker; record hardware with p95. | Open |
| OQ-10 | Consent notice text/version and grievance contact? | Onboarding launch | Raghav + college | Draft required before production consent. | Open |

## Decision log

| Date | ID | Decision | Evidence/commit |
| --- | --- | --- | --- |
| 2026-12-17 | — | Initial docs baseline created (no code). | Docs commit series. |
