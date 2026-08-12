# Cross-encoder rerank run (RERANK_ENABLED=true)

Fused with the optional Voyage rerank-2.5 stage on the top-30. The committed
source for the rerank figures in report 6.6:
- fused Recall@10 0.984, MRR@10 0.890, nDCG@10 0.910 (95% CI [0.881, 0.939])

Versus the default (no rerank, baseline 20260707-083241): +4pp nDCG, +5pp MRR.
Cost is a per-query rerank API call (~1.3s mean from a consumer connection),
so the stage is opt-in; the committed baseline stays the fast default config.
