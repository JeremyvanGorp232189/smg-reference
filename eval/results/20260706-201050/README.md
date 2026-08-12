# halfvec HNSW baseline - faster and more accurate

New baseline after the advanced HNSW work (halfvec quantization,
memory-resident index, ef_search=80). Full 7-config ablation.

Versus the previous full-precision baseline (20260706-113107):
- fused mean latency 1023ms -> ~105ms (index resident in RAM, no disk reads)
- vector_only Recall@10 0.927 -> 0.947, nDCG 0.832 -> 0.850: ef_search=80
  (up from the default 40) examines more candidates, which the 3x smaller
  in-memory index makes affordable
- fused Recall@10 0.944 -> 0.949, nDCG 0.767 (gate held)
- index 1577MB -> ~526MB (16-bit halfvec cast); DB-side vector query
  505ms -> 14ms measured by EXPLAIN ANALYZE

Quantization did not cost recall - it enabled the ef_search headroom that
raised it. Rationale and sources in the commit that references this run.
