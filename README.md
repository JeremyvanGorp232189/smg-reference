# Stage Memory Graph

Reference implementation of **Stage Memory Graph**: a self-hosted retrieval memory layer
(Postgres 16 + pgvector + Apache AGE) exposed to AI assistants through FastAPI and MCP.

This repository exists to make every claim about the original internship project
**independently verifiable**. The production system and corpus at Basic-Fit are company
property and cannot be shared, so the identical architecture is rebuilt here on an open,
labelled dataset (MS MARCO passage ranking) with a reproducible evaluation harness.

## Verify it yourself (10 minutes)

```bash
git clone <this repo> && cd smg-reference
cp .env.example .env          # add VOYAGE_API_KEY and ANTHROPIC_API_KEY
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e "memory-service[dev,eval]"      # host-side harness: eval + scripts
docker compose up -d --build  # Postgres 16 + pgvector + AGE, then the API
make dataset                  # download MS MARCO passages + queries + qrels (~1 GB compressed)
make ingest                   # embed a bounded, judged subcorpus via Voyage
make extract                  # build the graph lane via Claude (needs ANTHROPIC_API_KEY);
                              #   skip to reproduce without the graph lane's contribution
make eval                     # Recall@k, MRR, nDCG@10 per lane + fused, written to eval/results/
make figures                  # render the report figures from the latest eval run
```

Every number in the accompanying report is produced by `make eval` and committed with
the exact command, dataset slice, and git SHA that generated it.

## Architecture

```
MCP client (Claude Code / Desktop / Cursor)
        |
        v  Streamable HTTP + Bearer token
+-------------------- memory-service (FastAPI, Python 3.12) --------------------+
|  ingest: header-aware chunker -> Voyage embeddings -> Claude fact/entity      |
|  search: 5 parallel lanes -> RRF fusion (k=60) -> per-hit lane attribution    |
|    1. vector   pgvector cosine (voyage-4, 1024-dim)                           |
|    2. lexical  Postgres FTS (websearch_to_tsquery)                            |
|    3. fuzzy    pg_trgm similarity                                             |
|    4. graph    Apache AGE Cypher entity expansion                             |
|    5. literal  parallel ILIKE scan (tokenised identifiers, e.g. camelCase)    |
+--------------------------------------------------------------------------------+
        |
        v
PostgreSQL 16  (pgvector HNSW + FTS GIN + pg_trgm GIN + AGE property graph + audit_log)
```

## Design decisions carried over 1:1 from the original

- **Five lanes, not one.** Pure vector search fails on tokenised identifiers
  (`InsertCancellation` stems to neither "insert" nor "cancellation"); the literal lane
  fixes that class of query. FTS-only fails on semantic queries; the vector lane fixes
  those. RRF (Cormack et al., 2009) fuses without score calibration.
- **One database.** Vectors, full-text, trigram, and the property graph share one query
  plan and one backup story.
- **Audit log per call.** Who, what, when, status, duration - GDPR Art. 5(2)
  accountability.
- **Cloud embeddings as an explicit choice.** This reference build defaults to Voyage
  (`voyage-4`) because the corpus is public; the original defaulted to local Ollama
  because the corpus was confidential. The switch is a single environment variable.

## Evaluation

MS MARCO provides real relevance judgements (qrels), so retrieval quality is measured -
not asserted:

- **Metrics:** Recall@5, Recall@10, MRR@10, nDCG@10
- **Ablation:** vector-only vs lexical-only vs fuzzy-only vs literal-only vs fused, MMR on/off
- **Cost/latency:** tokens returned and wall-clock per query, before/after, as CSV + figures
- **Drift gate:** `make eval-gate` fails when fused nDCG@10 drops below the
  committed baseline. It runs locally against the full judged corpus before a
  deploy (CI has no corpus to embed, so it lints, type-checks, tests and
  smoke-tests every push, but the quality gate is the pre-deploy step)

### Results (200k corpus baseline)

199,921 passages, 200 judged dev queries, voyage-4 1024-dim. Every number
reproduces with `make eval`; raw per-query rows and figures live in
[eval/results/](eval/results/).

| configuration | Recall@5 | Recall@10 | MRR@10 | nDCG@10 | mean ms |
|---|---|---|---|---|---|
| vector_only | 0.939 | 0.957 | 0.826 | 0.858 | 62 |
| lexical_only | 0.454 | 0.469 | 0.415 | 0.422 | 70 |
| fuzzy_only | 0.000* | 0.000* | 0.000* | 0.000* | 64 |
| literal_only | 0.115 | 0.195 | 0.097 | 0.120 | 92 |
| graph_only | 0.575 | 0.674 | 0.381 | 0.450 | 162 |
| **fused** | 0.964 | **0.984** | 0.909 | **0.927** | 217 |

\* dormant by design on clean queries: fuzzy is spell-correction against the
corpus vocabulary and activates only when a query term's lexeme is absent
(a genuine typo). See the typo benchmark below.

Readings, documented per run in `eval/results/*/README.md`:

- **Fusion wins recall at scale** - fused beats every single lane, including
  dense retrieval, while staying robust on identifier queries that dense
  retrieval misses.
- **The graph lane lifts precision, not just recall** - adding typed-relation
  and co-occurrence retrieval takes fused nDCG@10 to 0.927, above vector-only's
  0.858; the standalone graph lane scores 0.450 nDCG@10, and RRF mixing carries
  that signal into the fused ranking rather than any per-lane weight tuning.
- **Typo robustness is measured** (`--typo` misspells the longest word of
  every query): fused holds 0.884 Recall@10 under systematic misspelling.
  Dense retrieval and FTS stemming absorb most of the damage; fuzzy's
  isolated delta on this natural-language corpus is within noise, and its
  identifier-corpus value case is documented rather than claimed.
- **Three scale bugs were caught by this harness** (Docker /dev/shm vs 200k
  HNSW builds; whole-content trigram search at corpus scale; RRF dilution
  from an always-on fuzzy lane, caught by the drift gate) - fixed in the
  commits that reference them.
- `graph_only` is active here: Claude-extracted entities, co-occurrence edges
  and typed relations populate the lane (the row above; details in the
  verification chapter). Bulk ingest can skip extraction to save cost, in which
  case the lane is empty until a pass with extraction enabled populates it.

## Repository layout

```
db/                 Postgres image (pgvector + AGE) and init SQL
memory-service/     FastAPI application
eval/               golden set, metrics, ablation runner, results
scripts/            dataset download, ingest, smoke test, key rotation
docs/               RUNBOOK.md (assessor guide), DEPLOY.md (VPS)
.github/workflows/  CI: lint, type-check, tests, smoke
```
