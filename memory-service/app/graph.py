"""Knowledge-graph exploration over the entity co-occurrence graph.

Powers the 'what is connected to X' capability - given an entity, return its
typed neighbours ranked by how strongly they co-occur, plus the chunks that
sit on those edges. This is the graph-native affordance a flat vector store
cannot offer: an agent can walk the memory graph, not only search it.
"""

import asyncpg


async def resolve_entity(pool: asyncpg.Pool, name: str) -> dict | None:
    """Best entity match for a name: exact first, then trigram-nearest."""
    row = await pool.fetchrow(
        """
        SELECT id, name, kind,
               (SELECT count(*) FROM chunk_entities ce WHERE ce.entity_id = e.id) AS mentions
        FROM entities e
        WHERE lower(name) = lower($1) OR name % $1
        ORDER BY (lower(name) = lower($1)) DESC, similarity(name, $1) DESC
        LIMIT 1
        """,
        name,
    )
    return dict(row) if row else None


async def explore_entity(pool: asyncpg.Pool, name: str, limit: int = 15) -> dict:
    """Return an entity, its strongest-connected neighbours, and the chunks on
    those connections. The edge weight is the number of chunks the two entities
    share - the strength of their relationship in the corpus."""
    entity = await resolve_entity(pool, name)
    if entity is None:
        return {"error": f"no entity matches '{name}'"}
    eid = entity["id"]

    neighbours = await pool.fetch(
        """
        SELECT e.id, e.name, e.kind, ee.weight
        FROM entity_edges ee
        JOIN entities e ON e.id = CASE WHEN ee.src_id = $1 THEN ee.dst_id ELSE ee.src_id END
        WHERE ee.src_id = $1 OR ee.dst_id = $1
        ORDER BY ee.weight DESC, e.name
        LIMIT $2
        """,
        eid,
        limit,
    )
    # typed relationships: the semantic edges, directional, in both directions
    relations = await pool.fetch(
        """
        SELECT s.name AS subject, r.predicate, o.name AS object
        FROM relations r
        JOIN entities s ON s.id = r.subject_id
        JOIN entities o ON o.id = r.object_id
        WHERE r.subject_id = $1 OR r.object_id = $1
        LIMIT $2
        """,
        eid,
        limit,
    )
    # a few representative chunks where this entity appears
    chunks = await pool.fetch(
        """
        SELECT c.id, left(c.content, 200) AS snippet, d.external_id
        FROM chunk_entities ce
        JOIN chunks c ON c.id = ce.chunk_id
        JOIN source_documents d ON d.id = c.document_id
        WHERE ce.entity_id = $1
        LIMIT 5
        """,
        eid,
    )
    return {
        "entity": {"name": entity["name"], "kind": entity["kind"],
                   "mentions": entity["mentions"]},
        "relations": [dict(r) for r in relations],
        "neighbours": [dict(n) for n in neighbours],
        "chunks": [dict(c) for c in chunks],
    }


async def connect_entities(
    pool: asyncpg.Pool, name_a: str, name_b: str, max_hops: int = 3
) -> dict:
    """Find how two entities relate: the shortest path between them through the
    co-occurrence graph, annotated with any typed relations along each step.
    Bounded BFS (max_hops, frontier-limited) so it stays fast. This is the
    multi-hop reasoning a flat store cannot do - 'how are X and Y connected'."""
    a = await resolve_entity(pool, name_a)
    b = await resolve_entity(pool, name_b)
    if a is None or b is None:
        missing = name_a if a is None else name_b
        return {"error": f"no entity matches '{missing}'"}
    if a["id"] == b["id"]:
        return {"error": "both names resolve to the same entity"}

    # bounded bidirectional-ish BFS via a recursive CTE over the undirected
    # edge set; path array carries the node sequence, capped at max_hops
    path = await pool.fetchrow(
        """
        WITH RECURSIVE walk AS (
            SELECT $1::bigint AS node, ARRAY[$1::bigint] AS path, 0 AS hops
            UNION ALL
            SELECT nb.id, w.path || nb.id, w.hops + 1
            FROM walk w
            JOIN LATERAL (
                SELECT CASE WHEN ee.src_id = w.node THEN ee.dst_id ELSE ee.src_id END AS id,
                       ee.weight
                FROM entity_edges ee
                WHERE (ee.src_id = w.node OR ee.dst_id = w.node)
                ORDER BY ee.weight DESC
                LIMIT 40
            ) nb ON NOT nb.id = ANY(w.path)
            WHERE w.hops < $3 AND w.node <> $2
        )
        SELECT path FROM walk WHERE node = $2 ORDER BY hops LIMIT 1
        """,
        a["id"],
        b["id"],
        max_hops,
    )
    if path is None:
        return {"from": a["name"], "to": b["name"],
                "connected": False, "note": f"no path within {max_hops} hops"}

    ids = list(path["path"])
    names = {
        r["id"]: {"name": r["name"], "kind": r["kind"]}
        for r in await pool.fetch("SELECT id, name, kind FROM entities WHERE id = ANY($1)", ids)
    }
    steps = []
    for src, dst in zip(ids, ids[1:], strict=False):
        rel = await pool.fetchrow(
            """
            SELECT predicate FROM relations
            WHERE (subject_id = $1 AND object_id = $2)
               OR (subject_id = $2 AND object_id = $1)
            LIMIT 1
            """,
            src,
            dst,
        )
        steps.append({
            "from": names[src]["name"],
            "to": names[dst]["name"],
            "predicate": rel["predicate"] if rel else "co-occurs_with",
        })
    return {"from": a["name"], "to": b["name"], "connected": True,
            "hops": len(steps), "path": steps}


async def graph_stats(pool: asyncpg.Pool) -> dict:
    """Headline numbers for the knowledge graph."""
    row = await pool.fetchrow(
        """
        SELECT
            (SELECT count(*) FROM entities) AS entities,
            (SELECT count(*) FROM entity_edges) AS edges,
            (SELECT count(*) FROM relations) AS typed_relations,
            (SELECT count(DISTINCT chunk_id) FROM chunk_entities) AS chunks_with_entities,
            (SELECT count(*) FROM facts) AS facts
        """
    )
    by_kind = await pool.fetch(
        "SELECT kind, count(*) AS n FROM entities GROUP BY kind ORDER BY n DESC"
    )
    return {**dict(row), "entities_by_kind": [dict(k) for k in by_kind]}
