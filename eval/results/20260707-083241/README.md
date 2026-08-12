# Two-stage nearest-neighbour baseline

New baseline after making the vector-lane ranking exact. The halfvec HNSW
index (16-bit) orders the top approximately; the lane now fetches a wider pool
(120) through the index and re-ranks it by full-precision cosine, so the rank
handed to fusion is exact.

Versus the previous baseline (20260706-233928):
- fused Recall@10 0.962 -> 0.972
- fused MRR@10     0.824 -> 0.836
- fused nDCG@10    0.858 -> 0.868 (95% CI [0.834, 0.902])

Added cost is single-digit ms (re-scoring 120 rows; the index still searches).
Reproduce: make eval. Tunable via VECTOR_RERANK_POOL / VECTOR_EF_SEARCH.
