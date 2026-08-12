"""Lane-level guards, tested without a database."""

import pytest

from app.retrieval import lanes


class _CapturingPool:
    """Records the query string passed to fetch so the term cap is testable
    without a live database."""

    def __init__(self) -> None:
        self.seen_query: str | None = None

    async def fetch(self, sql: str, query: str, limit: int) -> list:
        self.seen_query = query
        return []


@pytest.mark.asyncio
async def test_lexical_lane_caps_term_count():
    # a multi-thousand-term query otherwise builds a pathological tsquery that
    # scans the FTS index for tens of seconds
    pool = _CapturingPool()
    huge = " ".join(f"term{i}" for i in range(3000))
    await lanes.lexical_lane(pool, huge)
    assert pool.seen_query is not None
    assert len(pool.seen_query.split()) == lanes.LEXICAL_MAX_TERMS


@pytest.mark.asyncio
async def test_lexical_lane_leaves_short_queries_untouched():
    pool = _CapturingPool()
    await lanes.lexical_lane(pool, "vitamin d deficiency")
    assert pool.seen_query == "vitamin d deficiency"


class _VectorPool:
    """Captures the pool/limit params the vector lane passes so the two-stage
    fetch-wide-then-rerank structure is asserted without a database."""

    def __init__(self) -> None:
        self.params: tuple = ()

    def acquire(self):  # async context manager returning a connection
        pool = self

        class _Conn:
            async def execute(self, *a):
                return None

            async def fetch(self, sql, *args):
                pool.params = args
                pool.sql = sql
                return []

            def transaction(self):
                return _Ctx()

        class _Ctx:
            async def __aenter__(self):
                return None

            async def __aexit__(self, *a):
                return False

        class _Outer:
            async def __aenter__(self):
                return _Conn()

            async def __aexit__(self, *a):
                return False

        return _Outer()


@pytest.mark.asyncio
async def test_vector_lane_fetches_wide_pool_then_reranks(monkeypatch):
    # the candidate pool must be wider than the returned limit, and the final
    # ORDER BY must be on the full-precision vector, not the halfvec cast
    monkeypatch.setattr(lanes.embeddings, "embeddings_enabled", lambda: True)

    async def fake_embed(q):
        return [0.1] * 1024

    monkeypatch.setattr(lanes.embeddings, "embed_query", fake_embed)
    pool = _VectorPool()
    await lanes.vector_lane(pool, "q")
    # params are (vec_literal, VECTOR_RERANK_POOL, LANE_LIMIT)
    assert pool.params[1] == lanes.VECTOR_RERANK_POOL
    assert pool.params[2] == lanes.LANE_LIMIT
    assert lanes.VECTOR_RERANK_POOL > lanes.LANE_LIMIT
    # exact re-rank: outer ordering is on the full vector, inner on halfvec
    assert "ORDER BY embedding <=> $1::vector" in pool.sql
    assert "halfvec(1024) <=> $1::halfvec(1024)" in pool.sql


class _GraphPool:
    """Mock pool that records the fetched SQL/args so the graph lane's query
    structure (seed match + hop expansion) is testable without a database."""

    def __init__(self, rows):
        self.rows = rows
        self.seen_args = ()
        self.seen_sql = ""

    async def fetch(self, sql, *args):
        self.seen_sql = sql
        self.seen_args = args
        return self.rows


@pytest.mark.asyncio
async def test_graph_lane_multihop_query_structure(monkeypatch):
    from app.retrieval import lanes as lanes_mod
    from app.retrieval.lanes import GRAPH_SEED_LIMIT, LANE_LIMIT, LaneHit, graph_lane

    monkeypatch.setattr(lanes_mod, "GRAPH_HOPS", 2)
    pool = _GraphPool([{"id": 7, "score": 0.9}, {"id": 3, "score": 0.4}])
    hits = await graph_lane(pool, "what did fahrenheit invent")
    assert hits == [LaneHit(7, 0.9), LaneHit(3, 0.4)]
    # a seed match plus edge expansion over entity_edges = graph traversal,
    # and at depth 2 a second hop is present
    assert "seeds" in pool.seen_sql
    assert "entity_edges" in pool.seen_sql
    assert "hop2" in pool.seen_sql
    assert pool.seen_args == ("what did fahrenheit invent", GRAPH_SEED_LIMIT, LANE_LIMIT)


@pytest.mark.asyncio
async def test_extract_graph_returns_relations(monkeypatch):
    # extract_graph must surface typed (subject, predicate, object) triples,
    # parsed from the model's JSON, capped and cleaned
    from app import extraction

    class _Block:
        type = "text"
        text = (
            '{"facts":["f"],"entities":[{"name":"Ada","kind":"person"}],'
            '"relations":[{"subject":"Ada","predicate":"invented","object":"Bee"},'
            '{"subject":"","predicate":"x","object":"y"}]}'
        )

    class _Msg:
        content = [_Block()]

    class _Client:
        class messages:
            @staticmethod
            async def create(**kw):
                return _Msg()

    monkeypatch.setattr(extraction, "_get_client", lambda: _Client())
    monkeypatch.setattr(
        extraction, "settings",
        lambda: type("S", (), {"extraction_enabled": True, "anthropic_api_key": "k",
                               "claude_model": "m"})(),
    )
    facts, entities, relations = await extraction.extract_graph("chunk")
    assert relations == [{"subject": "Ada", "predicate": "invented", "object": "Bee"}]
    assert entities[0]["name"] == "Ada"


@pytest.mark.asyncio
async def test_connect_entities_builds_typed_path(monkeypatch):
    # connect_entities returns a step-by-step path annotated with the relation
    # at each hop - the "how are X and Y connected" capability
    from app import graph

    class _P:
        async def fetchrow(self, sql, *a):
            if "RECURSIVE" in sql:
                return {"path": [1, 2]}
            if "relations" in sql:
                return {"predicate": "prevents_release_of"}
            return None

        async def fetch(self, sql, *a):
            return [{"id": 1, "name": "Botulinum toxin", "kind": "system"},
                    {"id": 2, "name": "acetylcholine", "kind": "system"}]

    async def fake_resolve(pool, name):
        return {"id": 1 if "toxin" in name.lower() else 2, "name": name,
                "kind": "system", "mentions": 3}

    monkeypatch.setattr(graph, "resolve_entity", fake_resolve)
    out = await graph.connect_entities(_P(), "Botulinum toxin", "acetylcholine")
    assert out["connected"] is True
    assert out["path"][0]["predicate"] == "prevents_release_of"


@pytest.mark.asyncio
async def test_connect_entities_no_path(monkeypatch):
    from app import graph

    class _P:
        async def fetchrow(self, sql, *a):
            return None  # BFS finds no path
        async def fetch(self, sql, *a):
            return []

    async def fake_resolve(pool, name):
        return {"id": 1 if name == "a" else 2, "name": name, "kind": "x", "mentions": 1}

    monkeypatch.setattr(graph, "resolve_entity", fake_resolve)
    out = await graph.connect_entities(_P(), "a", "b", max_hops=2)
    assert out["connected"] is False


@pytest.mark.asyncio
async def test_connect_entities_missing_entity(monkeypatch):
    from app import graph

    async def fake_resolve(pool, name):
        return None  # neither resolves

    monkeypatch.setattr(graph, "resolve_entity", fake_resolve)
    out = await graph.connect_entities(object(), "nope", "nada")
    assert "error" in out


@pytest.mark.asyncio
async def test_explore_entity_missing(monkeypatch):
    from app import graph

    async def fake_resolve(pool, name):
        return None

    monkeypatch.setattr(graph, "resolve_entity", fake_resolve)
    out = await graph.explore_entity(object(), "ghost")
    assert "error" in out


def test_identifier_outranks_a_same_length_word():
    """The token the user named must win the lane's top slot.

    Ranking tokens by length alone left ties to set iteration order, which
    Python randomises per process. In "what was decided in ADR-100" the word
    "decided" is exactly as long as the identifier, so on roughly half of all
    runs it took the top slot, filled the lane with matches for a common word,
    and pushed the identifier out of the results.
    """
    from app.retrieval.lanes import _token_priority

    tokens = sorted({"What", "decided", "ADR-100"}, key=_token_priority)
    assert tokens[0] == "ADR-100"

    # the order is total, so repeated runs cannot disagree
    assert sorted({"OP-101", "policy", "owns"}, key=_token_priority)[0] == "OP-101"


def test_boundary_rejects_a_hyphenated_extension():
    """SALTMARSH must not match SALTMARSH-16.

    Postgres does not treat a hyphen as a word character, so the usual \m and
    \M anchors are satisfied right before one. On the real corpus that made a
    project code match its own 202 numbered variants, and the plain document
    ranked behind them by chance.
    """
    import re

    from app.retrieval.lanes import _word_bounded

    pattern = _word_bounded("SALTMARSH")
    assert re.search(pattern, "# Project SALTMARSH")
    assert not re.search(pattern, "# Project SALTMARSH-16")
    assert not re.search(pattern, "# Project XSALTMARSH")

    dotted = _word_bounded("INC-2024-1000")
    assert re.search(dotted, "Postmortem INC-2024-1000: severity 2")
    assert not re.search(dotted, "Postmortem INC-2024-10000: severity 2")
