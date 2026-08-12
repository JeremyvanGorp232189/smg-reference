# Typo benchmark (longest word of every query misspelled)

eval --typo: deterministic middle-letter swap in the longest word of all
200 queries. Compares full fused against fused without the fuzzy lane.

- The stack is typo-robust as a whole: fused R@10 drops only 0.944 -> 0.884
  under systematic misspelling; dense retrieval and FTS stemming absorb
  most of the damage.
- fuzzy's isolated contribution is within noise and slightly negative here
  (R@10 0.8838 vs 0.8888, nDCG 0.6814 vs 0.6934 without it): corrected-term
  FTS hits add RRF dilution comparable to what they recover on a natural-
  language corpus. Its value case remains identifier-heavy internal corpora
  where embeddings and stemming miss; gating fuzzy per query type is noted
  as future work.
- Latency difference between the rows is a query-embedding cache artifact
  (second config reuses the first's embeddings), not a lane property.
