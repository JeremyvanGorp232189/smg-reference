# Runbook: verify this system yourself in 10 minutes

Audience: assessor. Requirements: Docker, Python 3.12, a Voyage AI key
(free tier suffices for the sample flow), git.

## 1. Start the stack (3 min)

```bash
git clone <repo-url> && cd smg-reference
cp .env.example .env
# edit .env: set POSTGRES_PASSWORD, ROOT_TOKEN, VOYAGE_API_KEY
docker compose up -d --build
curl http://localhost:8080/health
```

## 2. Prove the stack works without any dataset (1 min)

```bash
bash scripts/smoke.sh
```

21 checks: extensions loaded, schema present, auth gating, ingest round-trip,
the literal lane finding the tokenised identifier `InsertCancellation` (the
exact failure class that motivated the five-lane design), out-of-range list
limits rejected as 422 rather than 500, query-param secrets redacted from the
audit log, and the HNSW index being memory-resident. The script loads `.env`
itself, so no manual export is needed.

## 3. Reproduce the retrieval metrics (5 min against a pre-ingested corpus)

```bash
python scripts/download_dataset.py         # MS MARCO, ~1 GB download
python scripts/ingest_msmarco.py           # bounded judged subcorpus
python eval/run_eval.py --limit 200        # ablation + fused metrics
cat eval/results/<timestamp>/summary.md
```

Every metrics table in the report maps to one committed
`eval/results/<timestamp>/` directory: the JSON, the per-query CSV, and the
git SHA are all in this repository. `eval/results/baseline.json` is the
reference `make eval-gate` checks each candidate run against before a deploy;
CI cannot run it (it has no corpus to embed), so CI covers lint, types, tests
and smoke, and the quality gate is the pre-deploy step.

## 4. Connect an MCP client (1 min)

The same MCP surface the original exposed, reachable from Claude Code:

```bash
claude mcp add smg --transport http http://localhost:8080/mcp \
  --header "Authorization: Bearer <ROOT_TOKEN>"
```

Tools: `search_memory` (full five-lane pipeline), `get_memory_item`
(provenance per chunk), `list_topics`, `explore_entity` (an entity's typed
relations and neighbours) and `connect_entities` (the relation path between
two entities). Or verify with curl:

```bash
curl -X POST http://localhost:8080/mcp \
  -H "Authorization: Bearer $ROOT_TOKEN" -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

## 5. Walk the knowledge graph (1 min, needs an extracted graph)

The graph lane is not a keyword index; it is a real entity graph. With a graph
built (entity extraction run, or the provided dump loaded):

```bash
curl "http://localhost:8080/graph/stats" -H "Authorization: Bearer $ROOT_TOKEN"
curl "http://localhost:8080/graph/entity/Botulinum%20toxin" -H "Authorization: Bearer $ROOT_TOKEN"
curl "http://localhost:8080/graph/connect?a=Botulinum%20toxin&b=botulism" -H "Authorization: Bearer $ROOT_TOKEN"
```

The first returns the graph size and entity types; the second an entity's
typed relations ("-treats->", "-causes->") and neighbours; the third the
relation path between two entities. A fresh clone with no extraction run shows
an empty graph here, which is expected.

## 6. What maps to what in the report

| Report claim | Where to verify |
|---|---|
| Five-lane fusion architecture | `memory-service/app/retrieval/lanes.py`, `fusion.py` |
| RRF k=60, lane attribution | `fusion.py` + `lanes` field in every /search hit |
| 2nd-query merge, entity boost, MMR | `fusion.py`, `query_prep.py` + tests |
| MCP server (10-tool surface in original) | `mcp_server.py`, live via `claude mcp add` |
| Retrieval quality | `eval/results/*/summary.md`, reproduce with `make eval` |
| CI, lint, tests | `.github/workflows/ci.yml` + Actions tab |
| Audit log per call (GDPR 5(2)) | `GET /admin/audit`, `db/init/02-schema.sql` |
| Token budget guard | `memory-service/app/embeddings.py` (`_Budget`) |
| Embedder migration claim (hours vs ~90s) | `docs/report/figures/embedder-benchmark.md`, reproduce with `scripts/benchmark_embedders.py` |
| Chunking 200-1500 chars, header-aware, overlap | `memory-service/app/chunker.py` + tests (overlap, no-mid-word) |
| Atomic facts (max 5 / 300 chars) | `memory-service/app/extraction.py` |
| HNSW index memory-resident (§6.6) | `GET /admin/index/status` returns `fits_in_shared_buffers`; smoke asserts it |
| HNSW index recall 0.999 vs exact (§6.5) | `scripts/index_recall.py`, `docs/report/figures/index-recall.md` |
| Cosine rerank + 0.40 weight sweep (§6.6) | `fusion.py` (`COSINE_RERANK_WEIGHT`), eval `rerank_*` configs, run `20260706-233928` |
| Relevance floor / honest "no answer" | `min_cosine` param on `/search` and MCP; every hit's `vector_cosine` |
| Miss diagnostic, every miss inspected (§6.7) | `GET /admin/searches?misses=true`, `scripts/analyze_misses.py` |
| Adversarial input hardening | `query_prep.sanitize_query` (blank + length), lexical term cap, `test_search_request.py` |
| Cross-encoder rerank (optional, §6.6) | `memory-service/app/rerank.py` (Voyage rerank-2.5), `RERANK_ENABLED`; run `eval/results/20260707-085728` |
