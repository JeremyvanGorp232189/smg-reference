# MMR ablation run: 200k corpus, 200 judged queries, 7 configurations

Same corpus and query set as the baseline (20260706-002205), plus the
fused_no_mmr configuration. Drift gate passed (fused nDCG 0.7597 vs
baseline 0.7599).

Finding: MMR is essentially free here - fused_no_mmr scores within noise
of fused (nDCG 0.7614 vs 0.7597, identical Recall@10 0.9342). MS MARCO
qrels carry ~1 relevant passage per query, so diversification rarely
displaces a relevant hit; its value shows on corpora with redundant
near-duplicate content (the internal-documentation case the original
served).

Implication for the vector-vs-fused nDCG gap (0.832 vs 0.760): the gap
comes from RRF mixing itself - weak lanes dilute the vector ranking
while buying recall robustness for query types dense retrieval misses
(tokenised identifiers, exact phrases). Weighted RRF per lane is the
natural next experiment; noted as future work rather than tuned to this
benchmark.
