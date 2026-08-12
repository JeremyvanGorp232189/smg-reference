"""Fusion pipeline (carried over 1:1 from the original knowledge.py):

    5 lanes in parallel -> RRF merge -> 2nd-query RRF merge
    -> entity boost (+0.05 per query-entity match) -> MMR diversify top-k

RRF (Cormack et al., 2009) needs no score calibration across lanes: only ranks
matter. score(d) = sum over lanes of 1 / (k + rank_d_in_lane), k = 60 default.
Lane attribution answers the provenance question "why was this chunk returned".
MMR diversification uses token Jaccard similarity so it also works when
embeddings are disabled.
"""

import asyncio
import os
import re
from dataclasses import dataclass, field

import asyncpg

from app import rerank
from app.config import settings
from app.retrieval.lanes import LANES, LaneHit
from app.retrieval.query_prep import K_FLOOR, extract_tech_entities, secondary_query

ENTITY_BOOST = 0.05
MMR_LAMBDA = 0.7
SNIPPET_CHARS = 2000
# Cosine rerank: RRF rewards a chunk found by many lanes over a chunk that is
# a STRONG single-lane semantic match, so the best cosine hit can rank below
# weaker multi-lane hits (measured: the top-cosine passage for a query sat at
# rank 13 behind 12 lower-cosine hits). Blending the calibrated vector cosine
# into the fused score lifts strong semantic matches. The 0.40 default is the
# swept optimum: a weight sweep (0-0.6 over the 200-query eval) showed Recall@5
# peaks at 0.40 (0.944) while nDCG keeps climbing; 0.40 balances top-rank
# precision against the multi-lane robustness that protects identifier/exact
# queries the semantic benchmark does not cover. Env-tunable; 0 = pure RRF.
COSINE_RERANK_WEIGHT = float(os.environ.get("COSINE_RERANK_WEIGHT", "0.40"))


@dataclass
class FusedHit:
    chunk_id: int
    rrf_score: float
    lanes: dict[str, int] = field(default_factory=dict)  # lane -> rank (1-based)
    raw: dict[str, float] = field(default_factory=dict)  # lane -> raw lane score
    entity_matches: list[str] = field(default_factory=list)

    @property
    def vector_cosine(self) -> float | None:
        """Raw semantic similarity from the vector lane (0-1). The honest
        relevance signal: RRF score only encodes rank, so it cannot tell a
        strong match from a weak one - cosine can."""
        return self.raw.get("vector")


async def _run_lanes(
    pool: asyncpg.Pool, query: str, enabled: list[str]
) -> list[tuple[str, list[LaneHit]]]:
    async def run_lane(name: str) -> tuple[str, list[LaneHit]]:
        try:
            return name, await LANES[name](pool, query)
        except Exception:  # noqa: BLE001 - one broken lane must not kill the query
            return name, []

    return list(await asyncio.gather(*(run_lane(n) for n in enabled if n in LANES)))


def _rrf_merge(
    fused: dict[int, FusedHit],
    lane_results: list[tuple[str, list[LaneHit]]],
    k: int,
    lane_prefix: str = "",
) -> None:
    is_primary = not lane_prefix
    for lane_name, hits in lane_results:
        for rank, hit in enumerate(hits, start=1):
            entry = fused.setdefault(hit.chunk_id, FusedHit(hit.chunk_id, 0.0))
            entry.rrf_score += 1.0 / (k + rank)
            entry.lanes[f"{lane_prefix}{lane_name}"] = rank
            # Record the raw lane score only for the PRIMARY query. The vector
            # lane's raw score is cosine similarity, which drives the relevance
            # floor and the displayed vector_cosine - that must mean similarity
            # to the user's actual query. The secondary query is a different
            # (stopword-stripped) vector, so mixing its cosine in via max()
            # would report relevance to a query the user did not ask.
            if is_primary and hit.score > entry.raw.get(lane_name, float("-inf")):
                entry.raw[lane_name] = hit.score


def _tokens(text: str) -> frozenset[str]:
    return frozenset(re.findall(r"[a-z0-9]+", text.lower()))


def _mmr_diversify(
    candidates: list[FusedHit], contents: dict[int, str], top_k: int
) -> list[FusedHit]:
    """Maximal Marginal Relevance on token Jaccard: relevance from RRF score,
    redundancy penalised against already-selected chunks."""
    if len(candidates) <= top_k:
        return candidates
    token_sets = {h.chunk_id: _tokens(contents.get(h.chunk_id, "")) for h in candidates}
    max_score = max(h.rrf_score for h in candidates) or 1.0

    selected: list[FusedHit] = []
    remaining = list(candidates)
    while remaining and len(selected) < top_k:
        best, best_value = None, float("-inf")
        for hit in remaining:
            relevance = hit.rrf_score / max_score
            redundancy = max(
                (_jaccard(token_sets[hit.chunk_id], token_sets[s.chunk_id]) for s in selected),
                default=0.0,
            )
            value = MMR_LAMBDA * relevance - (1 - MMR_LAMBDA) * redundancy
            if value > best_value:
                best, best_value = hit, value
        assert best is not None
        selected.append(best)
        remaining.remove(best)
    return selected


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


async def search(
    pool: asyncpg.Pool,
    query: str,
    top_k: int = 15,
    lanes: list[str] | None = None,
    diversify: bool = True,
    min_cosine: float = 0.0,
    cosine_weight: float | None = None,
    rerank_top_n: int | None = None,
    rerank_skip_above_cosine: float | None = None,
) -> list[FusedHit]:
    enabled = lanes if lanes is not None else settings().enabled_lanes
    rerank_weight = COSINE_RERANK_WEIGHT if cosine_weight is None else cosine_weight
    k = settings().rrf_k
    pool_size = max(top_k, K_FLOOR)

    # primary query across all lanes
    fused: dict[int, FusedHit] = {}
    _rrf_merge(fused, await _run_lanes(pool, query, enabled), k)

    # 2nd-query RRF merge: keyword-only variant, attributed with a q2: prefix
    second = secondary_query(query)
    if second:
        _rrf_merge(fused, await _run_lanes(pool, second, enabled), k, lane_prefix="q2:")

    if not fused:
        return []

    candidates = sorted(fused.values(), key=lambda h: h.rrf_score, reverse=True)
    # keep enough candidates for the widest downstream consumer: MMR needs
    # pool_size*2, and the cross-encoder rerank needs its full top_n so it can
    # pull a chunk fusion buried at rank 31-N up into the results
    effective_top_n = (
        (settings().rerank_top_n if rerank_top_n is None else rerank_top_n)
        if rerank.rerank_enabled() else 0
    )
    candidates = candidates[: max(pool_size * 2, effective_top_n)]

    # relevance floor: RRF score only encodes rank, so it presents weak
    # matches as confidently as strong ones ("often misses"). The raw vector
    # cosine is the honest relevance signal (measured: real matches 0.5-1.0,
    # random 0.11-0.12). With min_cosine set and the vector lane active, drop
    # hits below the floor so the system returns fewer or no results instead
    # of noise. Hits without a vector score (lexical/literal only) are kept.
    if min_cosine > 0.0:
        candidates = [
            h for h in candidates
            if h.vector_cosine is None or h.vector_cosine >= min_cosine
        ]

    contents = await _fetch_contents(pool, [h.chunk_id for h in candidates])

    # entity boost: +0.05 per query tech-entity present in the chunk
    entities = extract_tech_entities(query)
    if entities:
        for hit in candidates:
            content_lower = contents.get(hit.chunk_id, "").lower()
            hit.entity_matches = [e for e in entities if e.lower() in content_lower]
            hit.rrf_score += ENTITY_BOOST * len(hit.entity_matches)

    # cosine rerank: lift chunks that are strong semantic matches but were
    # buried by RRF's multi-lane preference (the "often misses" cause).
    #
    # A missing cosine means the vector lane did not return this chunk, which
    # is not the same as it being a poor semantic match - it is unknown. Adding
    # the bonus only to hits that have one made absence a penalty, and since
    # RRF scores span roughly 0.016-0.07 while the bonus reaches 0.4 * 0.5, any
    # vector hit outranked every chunk the vector lane missed no matter how
    # many other lanes agreed. That silently disabled the exact-match lanes:
    # an identifier query would find its chunk at rank 1 in the literal and
    # lexical lanes, with the highest RRF score in the candidate set, and still
    # be pushed off the results by semantically-similar but wrong chunks.
    #
    # Scoring the unknowns at the mean of the known cosines keeps them
    # comparable instead of penalised. Ordering among hits that do have a
    # cosine is unchanged, because a constant shifts them all equally.
    if rerank_weight > 0.0:
        known = [h.vector_cosine for h in candidates if h.vector_cosine is not None]
        neutral = sum(known) / len(known) if known else 0.0
        for hit in candidates:
            cosine = hit.vector_cosine if hit.vector_cosine is not None else neutral
            hit.rrf_score += rerank_weight * cosine

    candidates.sort(key=lambda h: h.rrf_score, reverse=True)

    # cross-encoder rerank: reorder the top-N fused candidates by direct
    # query-document relevance (the fine ranking cosine blurs). Fails soft -
    # None keeps the fusion order. Runs before MMR so diversity is applied to
    # the reranked relevance order.
    skip_above = (
        settings().rerank_skip_above_cosine
        if rerank_skip_above_cosine is None else rerank_skip_above_cosine
    )
    top_cosine = candidates[0].vector_cosine if candidates else None
    confident = skip_above > 0.0 and top_cosine is not None and top_cosine >= skip_above
    if rerank.rerank_enabled() and not confident:
        top_n = settings().rerank_top_n if rerank_top_n is None else rerank_top_n
        head = candidates[:top_n]
        order = await rerank.rerank(
            query, [(h.chunk_id, contents.get(h.chunk_id, "")) for h in head]
        )
        if order is not None:
            by_id = {h.chunk_id: h for h in head}
            reranked = [by_id[cid] for cid in order if cid in by_id]
            # anchor the rerank order in the score, strictly above the tail, so
            # a later MMR pass (top_k < K_FLOOR) preserves it instead of
            # re-sorting by the stale fusion score
            base = max((h.rrf_score for h in candidates), default=1.0) + 1.0
            for i, hit in enumerate(reranked):
                hit.rrf_score = base + (len(reranked) - i)
            candidates = reranked + candidates[top_n:]

    if not diversify:
        return candidates[:top_k]
    return _mmr_diversify(candidates[:pool_size], contents, top_k)


async def _fetch_contents(pool: asyncpg.Pool, ids: list[int]) -> dict[int, str]:
    rows = await pool.fetch("SELECT id, content FROM chunks WHERE id = ANY($1::bigint[])", ids)
    return {r["id"]: r["content"] for r in rows}


async def hydrate(pool: asyncpg.Pool, hits: list[FusedHit]) -> list[dict]:
    """Attach 2000-char snippets and document metadata, preserving order."""
    if not hits:
        return []
    ids = [h.chunk_id for h in hits]
    rows = await pool.fetch(
        """
        SELECT c.id, c.content, c.topic, d.filename, d.external_id
        FROM chunks c JOIN source_documents d ON d.id = c.document_id
        WHERE c.id = ANY($1::bigint[])
        """,
        ids,
    )
    by_id = {r["id"]: r for r in rows}
    out = []
    for hit in hits:
        row = by_id.get(hit.chunk_id)
        if row is None:
            continue
        content = row["content"]
        out.append(
            {
                "chunk_id": hit.chunk_id,
                "score": round(hit.rrf_score, 6),
                "vector_cosine": (
                    round(hit.vector_cosine, 4) if hit.vector_cosine is not None else None
                ),
                "lanes": hit.lanes,
                "entity_matches": hit.entity_matches,
                "content": content[:SNIPPET_CHARS],
                "truncated": len(content) > SNIPPET_CHARS,
                "topic": row["topic"],
                "filename": row["filename"],
                "external_id": row["external_id"],
            }
        )
    return out
