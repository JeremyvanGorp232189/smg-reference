# Fuzzy redesign run (clean benchmark) - NEW BASELINE

Same 200-query clean benchmark as 20260706-002205, after the fuzzy lane
redesign (vocabulary spell-correction, typo-only activation).

- fused improves past the original baseline: R@10 0.9342 -> 0.9442,
  nDCG@10 0.7599 -> 0.7669 (gate passed; this run is now baseline.json)
- fuzzy_only scores 0.0 here BY DESIGN: every clean-query term exists in
  the corpus vocabulary, so the lane stays dormant (57ms mean, ~0 tokens)
- the redesign cycle itself is evidence: the first vocabulary version
  fired on every query and the drift gate caught the RRF dilution
  (fused nDCG 0.715, run not kept); typo-only activation both restored
  and improved the baseline.
