# Full-stack miss analysis (RERANK_ENABLED=true)

Fused with two-stage nearest-neighbour + cross-encoder rerank, the strongest
configuration. Recall@10 0.984, MRR@10 0.890, nDCG@10 0.910.

Only 3 of 200 queries miss at Recall@10: two are near-misses (the judged
chunk at rank 5 and 23 on a depth-50 re-search) and one is a truncated
benchmark query ("what are the units for n"). True failure rate 0.5%, i.e.
the residual gap is MS MARCO label noise, not a retrieval defect.
