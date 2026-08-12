# Graph-lane-active baseline

The graph lane, previously dormant (no entities extracted), is now a real
contributor after building the entity knowledge graph (Claude extraction ->
10,229 typed entities, 19,312 co-occurrence edges over ~3,900 chunks).

graph_only: 0.000 -> nDCG@10 0.400, Recall@10 0.590.
Fused with the graph lane active: Recall@10 0.977, MRR@10 0.898,
nDCG@10 0.916 (95% CI [0.884, 0.944]) - up from 0.868 without it, +4.8pp
nDCG / +6.4pp MRR. With the optional cross-encoder rerank on top, fused
reaches Recall@10 0.999, nDCG@10 0.919. Rerank off in this default baseline.
