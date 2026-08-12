-- Extensions: vector search, trigram fuzzy matching, property graph.
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS age;

LOAD 'age';
SET search_path = ag_catalog, "$user", public;

-- One graph holds entities and their relations, built during ingest.
SELECT create_graph('smg');
