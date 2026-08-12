# HNSW index recall vs exact nearest neighbors (generated 2026-07-07T21:52:35+00:00)

100 query vectors sampled from the corpus, k=10. Exact
ground truth computed with index scans disabled (EXPLAIN-verified sequential
scan, so recall is never the misleading 1.0 of an index-served baseline).
The halfvec HNSW index is queried at each ef_search value.
Regenerate: python scripts/index_recall.py

| ef_search | recall@10 (mean) | recall@10 (min) | p95 latency |
|---|---|---|---|
| 40 | 0.987 | 0.000 | 354.90 ms |
| 80 | 0.990 | 0.000 | 99.42 ms |
| 120 | 1.000 | 1.000 | 57.45 ms |
| 200 | 1.000 | 1.000 | 58.95 ms |

Two-stage vector-lane recovery@10: **1.0000** (min 1.000).

This last figure is the one that matters for retrieval: it is the exact
recovery of the two-stage lane the system actually runs (fetch a wide
halfvec pool, re-rank by full-precision cosine). At ef_search=200 and a
120-candidate pool the lane returns essentially the exact nearest
neighbours; a pool/ef sweep was measured to plateau here, so the ranking
handed to fusion is at its practical ceiling and larger pools only add
cost. halfvec quantization does not visibly cost index recall at this
scale, and the full-precision re-rank removes what little it does.
