"""The five retrieval lanes. Each returns a ranked list of (chunk_id, score).

Why five lanes (carried over 1:1 from the original):
- vector:  semantic queries; fails on tokenised identifiers.
- lexical: exact-word queries via Postgres FTS; fails on synonyms.
- fuzzy:   typos and near-matches via pg_trgm; punishes long identifiers.
- graph:   entity-centric queries via AGE ("everything about X").
- literal: raw ILIKE scan; the only lane that finds `InsertCancellation`,
           which FTS stems into neither "insert" nor "cancellation".
"""

import os
import re
from dataclasses import dataclass

import asyncpg

from app import embeddings
from app.retrieval.query_prep import extract_tech_entities

LANE_LIMIT = 30


@dataclass
class LaneHit:
    chunk_id: int
    score: float


# Two-stage nearest-neighbour: the halfvec HNSW index is fast but 16-bit, so
# its ordering near the top is approximate - the "small details" the exact
# neighbours get wrong. Fetch a wider candidate pool with the index, then
# re-rank that pool by full-precision cosine (the column keeps float32) and
# return the top LANE_LIMIT. The rank handed to fusion is then exact, not
# quantized. ef_search must cover the pool so the graph yields enough
# candidates to re-rank. Both env-tunable.
VECTOR_RERANK_POOL = int(os.environ.get("VECTOR_RERANK_POOL", "120"))
VECTOR_EF_SEARCH = int(os.environ.get("VECTOR_EF_SEARCH", str(max(200, VECTOR_RERANK_POOL))))


async def vector_lane(pool: asyncpg.Pool, query: str) -> list[LaneHit]:
    if not embeddings.embeddings_enabled():
        return []
    qvec = await embeddings.embed_query(query)
    vec_literal = "[" + ",".join(f"{x:.6f}" for x in qvec) + "]"
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute(f"SET LOCAL hnsw.ef_search = {VECTOR_EF_SEARCH}")
        rows = await conn.fetch(
            """
            SELECT id, 1 - (embedding <=> $1::vector) AS score
            FROM (
                SELECT id, embedding
                FROM chunks
                ORDER BY embedding::halfvec(1024) <=> $1::halfvec(1024)
                LIMIT $2
            ) pool
            ORDER BY embedding <=> $1::vector
            LIMIT $3
            """,
            vec_literal,
            VECTOR_RERANK_POOL,
            LANE_LIMIT,
        )
    return [LaneHit(r["id"], float(r["score"])) for r in rows]


LEXICAL_MAX_TERMS = 40  # a full-text query of thousands of terms builds a
# pathological tsquery that scans for minutes; real queries are short, so cap


async def lexical_lane(pool: asyncpg.Pool, query: str) -> list[LaneHit]:
    # cap the term count fed to websearch_to_tsquery: a 3000-term query (e.g. a
    # pasted document) otherwise hangs the FTS match for tens of seconds
    terms = query.split()
    if len(terms) > LEXICAL_MAX_TERMS:
        query = " ".join(terms[:LEXICAL_MAX_TERMS])
    rows = await pool.fetch(
        """
        SELECT id, ts_rank_cd(tsv, q) AS score
        FROM chunks, websearch_to_tsquery('english', $1) q
        WHERE tsv @@ q
        ORDER BY score DESC
        LIMIT $2
        """,
        query,
        LANE_LIMIT,
    )
    return [LaneHit(r["id"], float(r["score"])) for r in rows]


FUZZY_TIMEOUT_MS = 700
FUZZY_SIM_THRESHOLD = 0.45
FUZZY_CORRECTIONS_PER_TERM = 3
FUZZY_MAX_TERMS = 3
_FUZZY_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_-]{4,}")


def fuzzy_terms(query: str) -> list[str]:
    """Distinctive terms worth typo-matching: tech entities first, then long
    words, deduplicated case-insensitively, at most FUZZY_MAX_TERMS."""
    terms: list[str] = []
    seen: set[str] = set()
    for candidate in extract_tech_entities(query) + _FUZZY_WORD.findall(query):
        lowered = candidate.lower()
        if lowered in seen or lowered in _FUZZY_STOP:
            continue
        seen.add(lowered)
        terms.append(candidate)
        if len(terms) == FUZZY_MAX_TERMS:
            break
    return terms


_FUZZY_STOP = frozenset(
    "about which where there their would could should these those between "
    "because during before after under against contain contains".split()
)


async def fuzzy_lane(pool: asyncpg.Pool, query: str) -> list[LaneHit]:
    """Typo-tolerant lane as spell-correction + lexical lookup (classic IR
    candidate generation):

      1. match each distinctive query term against the corpus VOCABULARY
         (short strings, trigram-indexed: milliseconds), yielding the closest
         corpus lexemes with their similarity
      2. run an indexed FTS query for those corrected lexemes, scoring
         ts_rank weighted by correction similarity

    Direct trigram matching against full chunk content does not scale: even
    index-assisted, one term produced 15k candidate rechecks over 1500-char
    texts (~3.6s) on the 200k corpus. The vocabulary detour keeps both steps
    on small indexed data. Timeout kept as a belt; RRF degrades gracefully."""
    terms = fuzzy_terms(query)
    if not terms:
        return []
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(f"SET LOCAL statement_timeout = {FUZZY_TIMEOUT_MS}")
            await conn.execute(
                f"SET LOCAL pg_trgm.similarity_threshold = {FUZZY_SIM_THRESHOLD}"
            )
            try:
                hits: dict[int, float] = {}
                for term in terms:
                    # a term whose own lexeme exists in the vocabulary is
                    # spelled correctly: the lexical lane already covers it,
                    # and firing fuzzy anyway dilutes RRF (measured: fused
                    # nDCG 0.760 -> 0.715). Fuzzy activates on typos only.
                    known = await conn.fetchval(
                        """
                        SELECT EXISTS(
                            SELECT 1 FROM vocabulary
                            WHERE word = ANY(tsvector_to_array(to_tsvector('english', lower($1))))
                        )
                        """,
                        term,
                    )
                    if known:
                        continue
                    corrections = await conn.fetch(
                        """
                        SELECT word, similarity(word, lower($1)) AS sim
                        FROM vocabulary
                        WHERE word % lower($1)
                        ORDER BY sim DESC, ndoc DESC
                        LIMIT $2
                        """,
                        term,
                        FUZZY_CORRECTIONS_PER_TERM,
                    )
                    if not corrections:
                        continue
                    tsquery = " | ".join(f"'{r['word']}'" for r in corrections)
                    best_sim = float(corrections[0]["sim"])
                    rows = await conn.fetch(
                        """
                        SELECT id, ts_rank_cd(tsv, q) * $2 AS score
                        FROM chunks, to_tsquery('english', $1) q
                        WHERE tsv @@ q
                        ORDER BY score DESC
                        LIMIT $3
                        """,
                        tsquery,
                        best_sim,
                        LANE_LIMIT,
                    )
                    for r in rows:
                        hits[r["id"]] = max(hits.get(r["id"], 0.0), float(r["score"]))
            except asyncpg.QueryCanceledError:
                return []
    ranked = sorted(hits.items(), key=lambda kv: kv[1], reverse=True)[:LANE_LIMIT]
    return [LaneHit(chunk_id, score) for chunk_id, score in ranked]


_IDENTIFIER = re.compile(r"[A-Za-z0-9_./-]{4,}")


_REGEX_SPECIAL = re.compile(r"([.^$*+?()\[\]{}|\\])")


def _word_bounded(token: str) -> str:
    """A POSIX pattern matching `token` only as a complete identifier.

    A plain substring match makes an identifier match its own extensions:
    INC-2024-1000 is contained in INC-2024-10000, and since every hit on the
    same token scores identically, which one ranked first was down to chance.

    The obvious anchors \\m and \\M are not enough, because a hyphen is not a
    word character to Postgres: \\mSALTMARSH\\M happily matches the SALTMARSH
    in SALTMARSH-16. The boundary therefore has to reject a neighbouring
    hyphen as well as a neighbouring alphanumeric.
    """
    escaped = _REGEX_SPECIAL.sub(r"\\\1", token)
    return r"(?<![A-Za-z0-9_-])" + escaped + r"(?![A-Za-z0-9_-])"


_HAS_DIGIT_OR_SEP = re.compile(r"[0-9_./-]")


def _token_priority(token: str) -> tuple[int, int, str]:
    """Rank query tokens by how identifier-like they are.

    Ranking on length alone leaves ties to set iteration order, which Python
    randomises per process: in "what was decided in ADR-100", the word
    "decided" is the same length as the identifier and would win the top slot
    on roughly half of all runs, flooding the lane with matches for a common
    word and pushing the identifier out of the results entirely.

    A token carrying a digit or a separator is the one the user is naming, so
    it sorts first; length breaks the next tie and the token itself breaks the
    last one, which makes the order total and reproducible.
    """
    return (0 if _HAS_DIGIT_OR_SEP.search(token) else 1, -len(token), token)


async def literal_lane(pool: asyncpg.Pool, query: str) -> list[LaneHit]:
    """Whole-word scan over identifier-shaped tokens in the query."""
    tokens = _IDENTIFIER.findall(query)
    if not tokens:
        return []
    tokens = sorted(set(tokens), key=_token_priority)[:3]
    hits: dict[int, float] = {}
    for weight, token in enumerate(tokens):
        rows = await pool.fetch(
            """
            SELECT id FROM chunks
            WHERE content ILIKE '%' || $1 || '%'
              AND content ~* $2
            ORDER BY position(lower($1) in lower(content)), ord, id
            LIMIT $3
            """,
            token,
            _word_bounded(token),
            LANE_LIMIT,
        )
        for r in rows:
            hits[r["id"]] = max(hits.get(r["id"], 0.0), 1.0 / (1 + weight))
    ranked = sorted(hits.items(), key=lambda kv: kv[1], reverse=True)[:LANE_LIMIT]
    return [LaneHit(cid, score) for cid, score in ranked]


GRAPH_SEED_LIMIT = 10  # entities the query anchors on
GRAPH_HOP_DECAY = 0.5  # each hop counts this fraction of the previous level
GRAPH_EDGE_HALF = 5.0  # co-occurrence weight at which an edge is half-strength
GRAPH_HOPS = int(os.environ.get("GRAPH_HOPS", "2"))  # expansion depth (1 or 2)

# One expansion hop: for a set of scored entities, follow entity_edges to
# co-occurring entities, decayed by hop and edge strength. The edge is
# undirected but stored once (src < dst), so each direction is a separate
# index-served lookup (entity_edges_src / _dst) UNIONed - never the OR-join
# that forces a sequential scan of the whole edge table per frontier entity.
GRAPH_FRONTIER_LIMIT = 40  # top entities kept at each hop; bounds the expansion

_HOP_SQL = """
    SELECT id, max(score) AS score FROM (
        SELECT ee.dst_id AS id,
               f.score * {decay} * (ee.weight::float / (ee.weight + {half})) AS score
        FROM {frontier} f JOIN entity_edges ee ON ee.src_id = f.id
        UNION ALL
        SELECT ee.src_id AS id,
               f.score * {decay} * (ee.weight::float / (ee.weight + {half})) AS score
        FROM {frontier} f JOIN entity_edges ee ON ee.dst_id = f.id
    ) hop GROUP BY 1 ORDER BY 2 DESC LIMIT {limit}
"""


async def graph_lane(pool: asyncpg.Pool, query: str) -> list[LaneHit]:
    """Multi-hop entity expansion over the co-occurrence graph.

    1. anchor the query on entities it mentions (name contained in the query,
       else trigram-similar);
    2. expand up to GRAPH_HOPS hops along entity_edges to co-occurring
       entities, decayed by hop distance and edge strength;
    3. gather the chunks of the whole neighbourhood, scored by the strongest
       path that reaches them.

    Two hops reaches chunks connected through an intermediate entity - genuine
    graph reasoning ("A relates to B relates to C"), not a flat entity lookup."""
    hop1 = _HOP_SQL.format(
        decay=GRAPH_HOP_DECAY, half=GRAPH_EDGE_HALF, frontier="seeds",
        limit=GRAPH_FRONTIER_LIMIT,
    )
    hop2 = _HOP_SQL.format(
        decay=GRAPH_HOP_DECAY, half=GRAPH_EDGE_HALF, frontier="hop1",
        limit=GRAPH_FRONTIER_LIMIT,
    )
    levels = "SELECT id, score FROM seeds UNION ALL SELECT id, score FROM hop1"
    ctes = [
        # anchor on entities the query names: exact containment scores full,
        # trigram similarity catches fuzzy. A statement_timeout (below) bounds
        # the seq scan so it cannot hang; word-similarity was measured slower.
        """seeds AS (
            SELECT id,
                   CASE WHEN $1 ILIKE '%' || name || '%' AND length(name) >= 3
                        THEN 1.0 ELSE similarity(name, $1) END AS score
            FROM entities
            WHERE ($1 ILIKE '%' || name || '%' AND length(name) >= 3) OR name % $1
            ORDER BY score DESC LIMIT $2
        )""",
        f"hop1 AS ({hop1})",
    ]
    if GRAPH_HOPS >= 2:
        ctes.append(f"hop2 AS ({hop2})")
        levels += " UNION ALL SELECT id, score FROM hop2"
    # the assembled string interpolates only code-controlled constants (decay,
    # edge-half, hop count); the query text is the bound parameter $1
    cte_sql = ", ".join(ctes)
    sql = (
        f"WITH {cte_sql}, "  # noqa: S608 - no user input in the constructed SQL
        f"neighbourhood AS (SELECT id, max(score) AS score FROM ({levels}) u GROUP BY id) "
        "SELECT ce.chunk_id AS id, max(n.score) AS score "
        "FROM neighbourhood n JOIN chunk_entities ce ON ce.entity_id = n.id "
        "GROUP BY ce.chunk_id ORDER BY score DESC LIMIT $3"
    )
    rows = await pool.fetch(sql, query, GRAPH_SEED_LIMIT, LANE_LIMIT)
    return [LaneHit(r["id"], float(r["score"])) for r in rows]


LANES = {
    "vector": vector_lane,
    "lexical": lexical_lane,
    "fuzzy": fuzzy_lane,
    "graph": graph_lane,
    "literal": literal_lane,
}
