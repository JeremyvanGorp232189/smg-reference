"""Cross-encoder rerank stage: reorders fused candidates, fails soft."""

from unittest.mock import patch

import pytest

from app import rerank
from app.retrieval import fusion
from app.retrieval.lanes import LaneHit
from tests.test_fusion import make_pool


@pytest.mark.asyncio
async def test_rerank_reorders_fused_candidates(monkeypatch):
    # fusion puts chunk 1 first; a reranker that prefers chunk 2 must move it up
    async def vector(pool, query):
        return [LaneHit(1, 0.9), LaneHit(2, 0.7)]

    async def fake_rerank(query, candidates):
        ids = [cid for cid, _ in candidates]
        return sorted(ids, reverse=True)  # prefer the highest id (chunk 2)

    monkeypatch.setattr(rerank, "rerank_enabled", lambda: True)
    monkeypatch.setattr(rerank, "rerank", fake_rerank)

    with patch.dict(fusion.LANES, {"vector": vector}, clear=True):
        hits = await fusion.search(
            make_pool({1: "a", 2: "b"}), "q", top_k=5, lanes=["vector"], cosine_weight=0.0
        )
    assert hits[0].chunk_id == 2  # reranker's choice is now first


@pytest.mark.asyncio
async def test_rerank_failure_keeps_fusion_order(monkeypatch):
    # a reranker outage (returns None) must leave the fusion order intact
    async def vector(pool, query):
        return [LaneHit(1, 0.9), LaneHit(2, 0.7)]

    async def broken_rerank(query, candidates):
        return None

    monkeypatch.setattr(rerank, "rerank_enabled", lambda: True)
    monkeypatch.setattr(rerank, "rerank", broken_rerank)

    from unittest.mock import patch

    with patch.dict(fusion.LANES, {"vector": vector}, clear=True):
        hits = await fusion.search(
            make_pool({1: "a", 2: "b"}), "q", top_k=5, lanes=["vector"],
            cosine_weight=0.0,
        )
    assert hits[0].chunk_id == 1  # unchanged


def test_rerank_disabled_without_key(monkeypatch):
    from app.config import settings

    settings.cache_clear()
    monkeypatch.setenv("RERANK_ENABLED", "true")
    monkeypatch.setenv("VOYAGE_API_KEY", "")
    settings.cache_clear()
    assert rerank.rerank_enabled() is False
    settings.cache_clear()


@pytest.mark.asyncio
async def test_confidence_gate_skips_rerank_when_top_cosine_high(monkeypatch):
    # when fusion is already confident (top cosine high), the expensive
    # reranker is not called; the fusion order stands
    calls = {"n": 0}

    async def vector(pool, query):
        return [LaneHit(1, 0.95), LaneHit(2, 0.60)]  # top cosine 0.95

    async def counting_rerank(query, candidates):
        calls["n"] += 1
        return list(reversed([cid for cid, _ in candidates]))

    monkeypatch.setattr(rerank, "rerank_enabled", lambda: True)
    monkeypatch.setattr(rerank, "rerank", counting_rerank)

    with patch.dict(fusion.LANES, {"vector": vector}, clear=True):
        hits = await fusion.search(
            make_pool({1: "a", 2: "b"}), "q", top_k=5, lanes=["vector"],
            cosine_weight=0.0, rerank_skip_above_cosine=0.7,
        )
    assert calls["n"] == 0  # skipped: 0.95 >= 0.7
    assert hits[0].chunk_id == 1  # fusion order kept
