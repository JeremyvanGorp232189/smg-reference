-- Entity co-occurrence graph: two entities that appear in the same chunk are
-- related, weighted by how many chunks they share. This is the edge set the
-- graph lane traverses for multi-hop expansion ("everything about X and what
-- it connects to"), turning the flat entity->chunk map into a real graph.
-- src_id < dst_id keeps each undirected pair once.

CREATE TABLE IF NOT EXISTS entity_edges (
    src_id BIGINT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    dst_id BIGINT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    weight INT NOT NULL DEFAULT 1,
    PRIMARY KEY (src_id, dst_id),
    CHECK (src_id < dst_id)
);

-- traverse from either endpoint quickly
CREATE INDEX IF NOT EXISTS entity_edges_src ON entity_edges (src_id);
CREATE INDEX IF NOT EXISTS entity_edges_dst ON entity_edges (dst_id);

-- Typed relationships: the semantic edges (subject -predicate-> object) that
-- turn the co-occurrence graph into a knowledge graph. (Also created at startup
-- by app.db._migrate_extensions for volumes predating this file - keep the two
-- definitions in sync.)
CREATE TABLE IF NOT EXISTS relations (
    id         BIGSERIAL PRIMARY KEY,
    subject_id BIGINT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    predicate  TEXT NOT NULL,
    object_id  BIGINT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    chunk_id   BIGINT REFERENCES chunks(id) ON DELETE SET NULL,
    UNIQUE (subject_id, predicate, object_id)
);
CREATE INDEX IF NOT EXISTS relations_subject ON relations (subject_id);
CREATE INDEX IF NOT EXISTS relations_object ON relations (object_id);
