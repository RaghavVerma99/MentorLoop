# ADR-0009: Reranker model and runtime

- Status: Proposed — needs owner approval (OQ-07)
- Date: 2026-12-17
- Source: build spec "Query" step 3 ("rerank to 5"), stack table (no reranker named);
  `AGENTS.md` dependency rule and failure cases (model/embedding down).

## Context

The retrieval pipeline and S5 ablation require comparing vector-only, hybrid RRF and
hybrid + rerank. No reranker is named in the stack, and adding a Python ML dependency
or extra service requires approval. The pilot server is small; latency p95 target is
8 s and rerank must fit in the retrieval budget.

## Decision (recommended)

- Add a `Reranker` interface with `rerank(query, candidates, top_k) -> scored list`.
- Preferred implementation: `BAAI/bge-reranker-v2-m3` served by a small local
  inference endpoint/service (outside Postgres transactions, timeout 800 ms), called
  over HTTP so the main app does not import a heavy ML stack. Fallback on timeout/error:
  keep RRF order, mark span `rerank_failed`, continue.
- If the owner does not approve the dependency, ship hybrid RRF only (`rerank` disabled
  and clearly configured), report the ablation with "rerank not run", and do not claim
  rerank results. The code path and tests for the interface stay ready.
- Reranker version is stored in trace spans with scores; changing the reranker triggers
  an eval run before enabling.

## Consequences

- Eval/ablation table can include the rerank row as specified.
- Extra local service adds memory/ops on the single server; must be measured against
  the server sizing (OQ-09) and latency budget.
- If disabled, refusal threshold is tuned on RRF scores, not rerank scores; thresholds
  are not portable across reranker changes and must be re-tuned with the eval set.

## Alternatives rejected

- LLM listwise rerank via the hosted provider: adds tokens/cost/latency per query and
  makes retrieval depend on the generation provider being up.
- Adding `sentence-transformers` directly into worker image: violates dependency
  approval rule and bloats the image/process memory.
- Ignoring rerank: contradicts the spec's ablation, but remains the safe fallback.
