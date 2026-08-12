"""Fusion pipeline: RRF math, lane attribution, entity boost, MMR - no database."""

from unittest.mock import AsyncMock, patch

import pytest

from app.retrieval import fusion
from app.retrieval.lanes import LaneHit


def make_pool(contents: dict[int, str] | None = None):
    pool = AsyncMock()
    rows = [{"id": cid, "content": text} for cid, text in (contents or {}).items()]
    pool.fetch.return_value = rows
    return pool


@pytest.mark.asyncio
async def test_rrf_fuses_and_attributes_lanes(monkeypatch):
    # pure RRF math: disable the cosine rerank blend so the score is only RRF
    monkeypatch.setattr(fusion, "COSINE_RERANK_WEIGHT", 0.0)
    lane_results = {
        "vector": [LaneHit(1, 0.9), LaneHit(2, 0.8)],
        "lexical": [LaneHit(2, 5.0), LaneHit(3, 4.0)],
    }

    def make_fake(name):
        async def fake_lane(pool, query):
            return lane_results[name]

        return fake_lane

    fakes = {name: make_fake(name) for name in lane_results}
    with patch.dict(fusion.LANES, fakes, clear=True):
        hits = await fusion.search(make_pool(), "q", top_k=10, lanes=["vector", "lexical"])

    by_id = {h.chunk_id: h for h in hits}
    k = 60
    # chunk 2 appears in both lanes: rank 2 in vector, rank 1 in lexical
    assert by_id[2].rrf_score == pytest.approx(1 / (k + 2) + 1 / (k + 1))
    assert by_id[2].lanes == {"vector": 2, "lexical": 1}
    assert hits[0].chunk_id == 2


@pytest.mark.asyncio
async def test_broken_lane_does_not_kill_query():
    async def good(pool, query):
        return [LaneHit(1, 1.0)]

    async def broken(pool, query):
        raise RuntimeError("lane down")

    with patch.dict(fusion.LANES, {"vector": good, "lexical": broken}, clear=True):
        hits = await fusion.search(make_pool(), "q", top_k=5, lanes=["vector", "lexical"])
    assert [h.chunk_id for h in hits] == [1]


@pytest.mark.asyncio
async def test_secondary_query_merges_with_q2_prefix():
    calls: list[str] = []

    async def lane(pool, query):
        calls.append(query)
        return [LaneHit(1, 1.0)]

    with patch.dict(fusion.LANES, {"lexical": lane}, clear=True):
        hits = await fusion.search(
            make_pool(), "Hi Jake, can you find the deployment runbook?", top_k=5,
            lanes=["lexical"],
        )
    assert len(calls) == 2  # primary + keyword-only secondary
    assert "Hi Jake" not in calls[1]
    assert hits[0].lanes.keys() >= {"lexical", "q2:lexical"}


@pytest.mark.asyncio
async def test_entity_boost_reorders():
    async def lane(pool, query):
        return [LaneHit(1, 1.0), LaneHit(2, 0.9)]

    contents = {
        1: "general text about cancellations",
        2: "the InsertCancellation endpoint handles this",
    }
    with patch.dict(fusion.LANES, {"lexical": lane}, clear=True):
        hits = await fusion.search(
            make_pool(contents), "how does InsertCancellation work", top_k=5,
            lanes=["lexical"],
        )
    # chunk 2 contains the query entity and gets +0.05, overtaking chunk 1
    assert hits[0].chunk_id == 2
    assert hits[0].entity_matches == ["InsertCancellation"]


@pytest.mark.asyncio
async def test_diversify_off_returns_pure_ranking():
    async def lane(pool, query):
        return [LaneHit(i, 1.0 - i * 0.01) for i in range(1, 16)]

    contents = {i: "identical repeated boilerplate text" for i in range(1, 15)}
    contents[15] = "completely different unique subject matter"
    with patch.dict(fusion.LANES, {"lexical": lane}, clear=True):
        hits = await fusion.search(
            make_pool(contents), "q", top_k=3, lanes=["lexical"], diversify=False
        )
    # without MMR the top-k is the raw RRF order
    assert [h.chunk_id for h in hits] == [1, 2, 3]


@pytest.mark.asyncio
async def test_raw_vector_cosine_carried_and_floored():
    async def vector(pool, query):
        # chunk 1 strong (0.8), chunk 2 weak (0.2)
        return [LaneHit(1, 0.8), LaneHit(2, 0.2)]

    async def lexical(pool, query):
        return [LaneHit(1, 5.0), LaneHit(2, 4.0)]

    contents = {1: "strong match", 2: "weak match"}
    with patch.dict(fusion.LANES, {"vector": vector, "lexical": lexical}, clear=True):
        # no floor: both survive, raw cosine carried
        hits = await fusion.search(
            make_pool(contents), "q", top_k=5, lanes=["vector", "lexical"]
        )
        by_id = {h.chunk_id: h for h in hits}
        assert by_id[1].vector_cosine == 0.8
        assert by_id[2].vector_cosine == 0.2

        # floor 0.5: the weak chunk is dropped
        floored = await fusion.search(
            make_pool(contents), "q", top_k=5, lanes=["vector", "lexical"],
            min_cosine=0.5,
        )
        assert {h.chunk_id for h in floored} == {1}


@pytest.mark.asyncio
async def test_vector_cosine_is_primary_query_only(monkeypatch):
    # a chunk found by both the primary and the secondary (stopword-stripped)
    # query must report the PRIMARY query's cosine, not the secondary's, so
    # the relevance signal means similarity to what the user actually asked
    monkeypatch.setattr(fusion, "COSINE_RERANK_WEIGHT", 0.0)
    monkeypatch.setattr(
        fusion, "secondary_query", lambda q: "stripped variant"
    )

    async def vector(pool, query):
        # primary query gives chunk 1 cosine 0.5; secondary gives it 0.9
        return [LaneHit(1, 0.9 if query == "stripped variant" else 0.5)]

    with patch.dict(fusion.LANES, {"vector": vector}, clear=True):
        hits = await fusion.search(
            make_pool({1: "c"}), "the real query", top_k=5, lanes=["vector"]
        )
    assert hits[0].vector_cosine == 0.5  # primary, not the secondary's 0.9


@pytest.mark.asyncio
async def test_floor_keeps_lexical_only_hits():
    # a hit found only by lexical (no vector cosine) is kept under a floor,
    # so exact-term matches are never lost to a semantic threshold
    async def lexical(pool, query):
        return [LaneHit(3, 5.0)]

    with patch.dict(fusion.LANES, {"lexical": lexical}, clear=True):
        hits = await fusion.search(
            make_pool({3: "exact term"}), "q", top_k=5, lanes=["lexical"],
            min_cosine=0.9,
        )
    assert [h.chunk_id for h in hits] == [3]


@pytest.mark.asyncio
async def test_exact_match_survives_the_cosine_rerank(monkeypatch):
    """A chunk every exact-match lane agrees on must not lose to a weaker
    chunk that merely happens to be in the vector lane.

    The rerank used to add its bonus only to hits that carried a cosine, which
    turned a missing cosine into a penalty. Because RRF scores are around 0.02
    and the bonus reaches 0.4 * cosine, any vector hit then outranked every
    chunk the vector lane had missed. Identifier queries were the visible
    casualty: the right chunk ranked first in both the literal and lexical
    lanes and still never appeared in the results.
    """
    monkeypatch.setattr(fusion, "COSINE_RERANK_WEIGHT", 0.4)

    # chunk 1: found by two exact-match lanes, invisible to the vector lane
    # chunk 2: mediocre semantic match, found by the vector lane alone
    async def literal(pool, query):
        return [LaneHit(1, 1.0)]

    async def lexical(pool, query):
        return [LaneHit(1, 1.0)]

    async def vector(pool, query):
        return [LaneHit(2, 0.40)]

    lanes = {"literal": literal, "lexical": lexical, "vector": vector}
    with patch.dict(fusion.LANES, lanes, clear=True):
        hits = await fusion.search(
            make_pool({1: "postmortem INC-2025-1092", 2: "postmortem INC-2025-7922"}),
            "INC-2025-1092", top_k=5, lanes=list(lanes), diversify=False,
        )

    assert hits[0].chunk_id == 1, "exact match lost to a semantic near-miss"


@pytest.mark.asyncio
async def test_mmr_prefers_diverse_results():
    async def lane(pool, query):
        return [LaneHit(i, 1.0 - i * 0.01) for i in range(1, 16)]

    # chunks 1..14 identical, chunk 15 different but ranked last in the pool
    contents = {i: "identical repeated boilerplate text" for i in range(1, 15)}
    contents[15] = "completely different unique subject matter"
    with patch.dict(fusion.LANES, {"lexical": lane}, clear=True):
        hits = await fusion.search(make_pool(contents), "q", top_k=3, lanes=["lexical"])
    assert len(hits) == 3
    # the diverse chunk is pulled up despite its lower RRF rank
    assert 15 in {h.chunk_id for h in hits}
