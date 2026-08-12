-- Phase 2: swap the rebuilt tables in. Everything here is one transaction, so
-- either the corpus is fully swapped or nothing changed at all.
--
-- Run only after shrink_corpus.sql has completed.

\set ON_ERROR_STOP on
\timing on

BEGIN;

-- Refuse to drop anything unless the copy is provably complete. Without this
-- guard, an interrupted phase 1 would silently discard the difference.
DO $$
DECLARE expected BIGINT; copied BIGINT;
BEGIN
    SELECT count(*) INTO expected FROM chunks WHERE topic NOT IN ('archief', 'bulk');
    SELECT count(*) INTO copied FROM chunks_keep;
    IF expected <> copied THEN
        RAISE EXCEPTION 'chunk copy incomplete: expected %, copied %', expected, copied;
    END IF;

    SELECT count(*) INTO expected FROM source_documents WHERE topic NOT IN ('archief', 'bulk');
    SELECT count(*) INTO copied FROM source_documents_keep;
    IF expected <> copied THEN
        RAISE EXCEPTION 'document copy incomplete: expected %, copied %', expected, copied;
    END IF;

    IF copied = 0 THEN
        RAISE EXCEPTION 'refusing to swap in an empty corpus';
    END IF;
END $$;

-- Index the copy before anything looks rows up in it. The copy is created bare
-- so the bulk insert stays fast, but that leaves the graph cleanup below with
-- no index to probe: it degrades into a nested loop of tens of billions of
-- comparisons and never finishes.
-- Temporary names: the originals are still held by the tables being replaced,
-- and index names have to be unique within the schema. They are renamed to the
-- final names further down, once the old tables are gone.
ALTER TABLE chunks_keep ADD CONSTRAINT chunks_keep_pkey PRIMARY KEY (id);
ALTER TABLE chunks_keep ADD CONSTRAINT chunks_keep_document_id_ord_key UNIQUE (document_id, ord);
ALTER TABLE source_documents_keep ADD CONSTRAINT source_documents_keep_pkey PRIMARY KEY (id);
ALTER TABLE source_documents_keep ADD CONSTRAINT source_documents_keep_external_id_key UNIQUE (external_id);

-- Graph rows referencing chunks that are about to disappear. These would block
-- the foreign keys from being recreated. NOT EXISTS gives a hash anti-join;
-- NOT IN cannot, because the planner must allow for NULLs in the subquery.
DELETE FROM facts f
 WHERE NOT EXISTS (SELECT 1 FROM chunks_keep k WHERE k.id = f.chunk_id);
DELETE FROM chunk_entities ce
 WHERE NOT EXISTS (SELECT 1 FROM chunks_keep k WHERE k.id = ce.chunk_id);
UPDATE relations r SET chunk_id = NULL
 WHERE r.chunk_id IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM chunks_keep k WHERE k.id = r.chunk_id);

-- A sequence owned by a column is dropped along with its table, so detach both
-- before the drop and reattach them afterwards.
ALTER SEQUENCE chunks_id_seq OWNED BY NONE;
ALTER SEQUENCE source_documents_id_seq OWNED BY NONE;

DROP TABLE chunks CASCADE;
DROP TABLE source_documents CASCADE;

ALTER TABLE chunks_keep RENAME TO chunks;
ALTER TABLE source_documents_keep RENAME TO source_documents;

ALTER TABLE chunks RENAME CONSTRAINT chunks_keep_pkey TO chunks_pkey;
ALTER TABLE chunks RENAME CONSTRAINT chunks_keep_document_id_ord_key TO chunks_document_id_ord_key;
ALTER TABLE source_documents RENAME CONSTRAINT source_documents_keep_pkey TO source_documents_pkey;
ALTER TABLE source_documents
    RENAME CONSTRAINT source_documents_keep_external_id_key TO source_documents_external_id_key;

ALTER TABLE chunks ADD CONSTRAINT chunks_document_id_fkey
    FOREIGN KEY (document_id) REFERENCES source_documents(id) ON DELETE CASCADE;

ALTER TABLE facts ADD CONSTRAINT facts_chunk_id_fkey
    FOREIGN KEY (chunk_id) REFERENCES chunks(id) ON DELETE CASCADE;
ALTER TABLE chunk_entities ADD CONSTRAINT chunk_entities_chunk_id_fkey
    FOREIGN KEY (chunk_id) REFERENCES chunks(id) ON DELETE CASCADE;
ALTER TABLE relations ADD CONSTRAINT relations_chunk_id_fkey
    FOREIGN KEY (chunk_id) REFERENCES chunks(id) ON DELETE SET NULL;

ALTER SEQUENCE chunks_id_seq OWNED BY chunks.id;
ALTER SEQUENCE source_documents_id_seq OWNED BY source_documents.id;
ALTER TABLE chunks ALTER COLUMN id SET DEFAULT nextval('chunks_id_seq');
ALTER TABLE source_documents ALTER COLUMN id SET DEFAULT nextval('source_documents_id_seq');

SELECT setval('chunks_id_seq', GREATEST((SELECT max(id) FROM chunks), 1));
SELECT setval('source_documents_id_seq', GREATEST((SELECT max(id) FROM source_documents), 1));

COMMIT;

SELECT topic, count(*) FROM chunks GROUP BY topic ORDER BY 2 DESC;
