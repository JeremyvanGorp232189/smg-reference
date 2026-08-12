# Cosine-rerank baseline: RRF misranking fixed

New baseline after the cosine rerank. A miss analysis (scripts/analyze_misses.py)
found that 6 of 9 Recall@10 misses were near-misses at rank 11-30, and traced
the cause: RRF rewards a chunk found by many lanes over a chunk that is a
strong single-lane semantic match, so the highest-cosine passage for a query
sat at rank 13 behind 12 lower-cosine hits. Blending 0.05x the vector cosine
into the fused score lifts strong semantic matches.

Measured effect across the full 200-query eval versus the previous baseline
(20260706-201050):
- fused Recall@5   0.857 -> 0.892
- fused Recall@10  0.944 -> 0.950
- fused MRR@10     0.716 -> 0.752
- fused nDCG@10    0.767 -> 0.798

The gain is broad, not tuned to the 9 misses: ranking strong semantic matches
higher helps every query where RRF had buried the best cosine hit. COSINE_RERANK_WEIGHT
is env-tunable (default 0.05); 0 restores pure RRF.
