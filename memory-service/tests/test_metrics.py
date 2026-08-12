import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "eval"))
from metrics import mrr_at_k, ndcg_at_k, recall_at_k  # noqa: E402


def test_recall():
    assert recall_at_k(["a", "b", "c"], {"a", "z"}, 3) == 0.5
    assert recall_at_k(["a", "b"], {"a", "b"}, 2) == 1.0
    assert recall_at_k([], {"a"}, 5) == 0.0


def test_mrr():
    assert mrr_at_k(["x", "a"], {"a"}) == 0.5
    assert mrr_at_k(["a"], {"a"}) == 1.0
    assert mrr_at_k(["x", "y"], {"a"}) == 0.0


def test_ndcg_perfect_ranking_is_one():
    assert ndcg_at_k(["a", "b"], {"a", "b"}, 10) == 1.0


def test_ndcg_worse_ranking_is_lower():
    perfect = ndcg_at_k(["a", "x", "y"], {"a"}, 10)
    late = ndcg_at_k(["x", "y", "a"], {"a"}, 10)
    assert perfect > late > 0


def test_bootstrap_ci_brackets_the_mean():
    from metrics import bootstrap_ci

    values = [1.0, 1.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0, 1.0, 1.0]  # mean 0.8
    lo, hi = bootstrap_ci(values)
    assert lo <= 0.8 <= hi
    assert 0.0 <= lo <= hi <= 1.0


def test_bootstrap_ci_deterministic():
    from metrics import bootstrap_ci

    v = [0.5, 0.7, 0.9, 0.3, 0.6, 0.8]
    assert bootstrap_ci(v) == bootstrap_ci(v)  # seeded, reproducible


def test_bootstrap_ci_tightens_with_more_data():
    from metrics import bootstrap_ci

    small = bootstrap_ci([1.0, 0.0] * 5)
    large = bootstrap_ci([1.0, 0.0] * 200)
    assert (large[1] - large[0]) < (small[1] - small[0])
