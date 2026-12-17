# ADR-0008: Hybrid retrieval, RRF, citation validation and eval-gated refusal

- Status: Accepted
- Date: 2026-12-17
- Source: build spec "RAG, agent loop and memory", S5/S8; `AGENTS.md` section 9.

## Context

Students ask questions in English and Hinglish about cohort documents. Vector search
alone misses exact codes/acronyms; keyword search alone misses paraphrases. The system
must refuse when evidence is weak instead of giving general-knowledge answers dressed
as official guidance.

## Decision

- Chunk by heading, 400–600 tokens with 60 overlap, tables kept whole. Stable chunk key
  is `{document_key}:{section_path}:{ordinal}` (not a database id). `document_key` is
  stable across document versions; retrieval always uses the live version.
- Candidates in SQL with filters `cohort_id`, `status='live'`, `valid_until IS NULL OR
  valid_until > now()`, active `embedding_model`: 20 vector (HNSW cosine) + 20
  full-text, fused by reciprocal rank (`k=60`), reranked to 5 if reranker is enabled.
- Embedding model is bge-m3 (1024-d), stored per chunk. Never compare vectors from
  different embedding models; model switch requires re-embedding into new chunks and a
  single-transaction live switch.
- Full-text configuration (`simple` vs `english`) is selected by a Hinglish benchmark
  before fixing the migration; the eval report records the chosen config.
- Evidence threshold is tuned on the eval set and stored in config with the eval
  baseline commit. Below threshold → `Refused`, offer mentor/escalation, and (S1) join
  nearest open gap in same cohort if cosine ≥ 0.82 else create one.
- Generation uses numbered sources. Every `[n]` citation is validated against the
  retrieved chunk set; citations to non-retrieved chunks are rejected. Invalid/empty
  citations trigger one repair attempt, then refusal/degraded fallback. Two conflicting
  documents: prefer the newer valid document and show both dates.

## Consequences

- Retrieval quality is measured with recall@5, MRR, citation accuracy and refusal
  accuracy on answerable, unanswerable and Hinglish slices separately.
- Selective filters can reduce HNSW results; tests compare filtered HNSW with exact
  search and tune `hnsw.ef_search`/iterative scan as needed.
- When embeddings are unavailable, keyword-only search runs, labelled limited; ingestion
  pauses. When reranker is unavailable, RRF order is used and a metric records it.

## Alternatives rejected

- Vector-only retrieval: misses codes and exact names.
- Putting filters in the prompt: cannot enforce cohort isolation or validity.
- Answering from general knowledge when evidence is weak: violates F2/trust.
