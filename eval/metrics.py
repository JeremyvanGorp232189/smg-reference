"""Standard IR metrics over ranked external_ids vs qrels."""

import math
import random
import statistics


def bootstrap_ci(
    values: list[float], confidence: float = 0.95, resamples: int = 2000, seed: int = 42
) -> tuple[float, float]:
    """Percentile bootstrap confidence interval for the mean of per-query
    scores. Turns a point estimate (e.g. nDCG 0.858) into an interval so the
    reported number carries its uncertainty instead of implying false
    precision over a finite query set. Deterministic via the fixed seed, so
    the interval is reproducible and citable."""
    if not values:
        return (0.0, 0.0)
    rng = random.Random(seed)  # noqa: S311 - statistical bootstrap, not crypto
    n = len(values)
    means = sorted(
        statistics.fmean(rng.choices(values, k=n)) for _ in range(resamples)
    )
    lo = means[int((1 - confidence) / 2 * resamples)]
    hi = means[int((1 + confidence) / 2 * resamples) - 1]
    return (round(lo, 4), round(hi, 4))


def recall_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    hits = sum(1 for pid in ranked[:k] if pid in relevant)
    return hits / len(relevant)


def mrr_at_k(ranked: list[str], relevant: set[str], k: int = 10) -> float:
    for rank, pid in enumerate(ranked[:k], start=1):
        if pid in relevant:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(ranked: list[str], relevant: set[str], k: int = 10) -> float:
    dcg = sum(
        1.0 / math.log2(rank + 1)
        for rank, pid in enumerate(ranked[:k], start=1)
        if pid in relevant
    )
    ideal = sum(1.0 / math.log2(rank + 1) for rank in range(1, min(len(relevant), k) + 1))
    return dcg / ideal if ideal > 0 else 0.0
