#!/usr/bin/env bash
# Rebuild every search index after a bulk load, on the deployed stack.
#
# The Python equivalent (finalize_after_bulk.py) needs httpx, which the VPS
# host does not have; everything here goes through curl and psql, both of
# which are already present. Run detached: the vector index build is the long
# pole and must outlive the shell that started it.
set -uo pipefail

cd /opt/smg
TOKEN=$(grep '^ROOT_TOKEN=' .env | cut -d= -f2- | tr -d '\r')
DB="${SMG_DB_CONTAINER:-smg-db-1}"
API="${SMG_API:-http://localhost:8080}"

log() { echo "$(date +%T) $*"; }
psql_c() { docker exec "$DB" psql -U smg -d smg -c "$1"; }

t0=$(date +%s)

log "1/4 vector index (HNSW)"
curl -s -X POST -H "Authorization: Bearer $TOKEN" -H 'x-caller: finalize' \
  "$API/admin/index/rebuild" | head -c 500
echo
log "    done after $(( $(date +%s) - t0 ))s"

log "2/4 lexical index (GIN on tsv)"
psql_c "SET maintenance_work_mem='1GB'; SET max_parallel_maintenance_workers=2;
        CREATE INDEX IF NOT EXISTS chunks_tsv_gin ON chunks USING gin (tsv);"

log "3/4 fuzzy and literal index (GIN trigram on content)"
psql_c "SET maintenance_work_mem='1GB'; SET max_parallel_maintenance_workers=2;
        CREATE INDEX IF NOT EXISTS chunks_content_trgm ON chunks USING gin (content gin_trgm_ops);"

log "4/4 vocabulary (spelling correction for the fuzzy lane)"
curl -s -X POST -H "Authorization: Bearer $TOKEN" -H 'x-caller: finalize' \
  "$API/admin/vocabulary/rebuild" | head -c 300
echo

log "index sizes:"
psql_c "SELECT c.relname, pg_size_pretty(pg_relation_size(c.oid)) AS size, i.indisvalid
        FROM pg_class c JOIN pg_index i ON i.indexrelid = c.oid
        WHERE i.indrelid = 'chunks'::regclass ORDER BY pg_relation_size(c.oid) DESC;"
df -h / | tail -1
log "FINALIZE DONE in $(( $(date +%s) - t0 ))s"
