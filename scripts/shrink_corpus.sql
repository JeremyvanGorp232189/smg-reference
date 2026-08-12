-- Shrink the corpus by rebuilding, not by deleting.
--
-- Removing the contaminated topics means discarding 94% of the rows. A DELETE
-- of that size has to visit every dead tuple and its TOAST entries, which on
-- this hardware measured about 220 rows per second: roughly ten hours, and a
-- table left needing a full VACUUM afterwards to hand the space back.
--
-- Copying the 6% that survives is the same work in the opposite direction:
-- a few gigabytes written sequentially, then DROP TABLE unlinks the old files
-- in one step. Minutes instead of hours, and the space returns immediately.
--
-- Phase 1 only writes new tables. Nothing existing is touched, so it can be
-- interrupted and repeated safely.

\set ON_ERROR_STOP on
\timing on

DROP TABLE IF EXISTS chunks_keep;
DROP TABLE IF EXISTS source_documents_keep;

CREATE TABLE source_documents_keep (
    id           BIGINT NOT NULL,
    external_id  TEXT,
    filename     TEXT NOT NULL,
    topic        TEXT NOT NULL DEFAULT 'default',
    raw_content  TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO source_documents_keep
    (id, external_id, filename, topic, raw_content, content_hash, created_at)
SELECT id, external_id, filename, topic, raw_content, content_hash, created_at
FROM source_documents
WHERE topic NOT IN ('archief', 'bulk');

-- tsv is generated, so it is recomputed on insert and must not be listed.
CREATE TABLE chunks_keep (
    id          BIGINT NOT NULL,
    document_id BIGINT NOT NULL,
    ord         INT NOT NULL,
    content     TEXT NOT NULL,
    topic       TEXT NOT NULL DEFAULT 'default',
    embedding   vector(1024),
    tsv         tsvector GENERATED ALWAYS AS (to_tsvector('english'::regconfig, content)) STORED,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO chunks_keep
    (id, document_id, ord, content, topic, embedding, created_at)
SELECT id, document_id, ord, content, topic, embedding, created_at
FROM chunks
WHERE topic NOT IN ('archief', 'bulk');

SELECT 'copied documents' AS what, count(*) FROM source_documents_keep
UNION ALL
SELECT 'copied chunks', count(*) FROM chunks_keep;
