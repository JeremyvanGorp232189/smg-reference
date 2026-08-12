#!/usr/bin/env bash
# Remove pretraining-contaminated topics from the corpus.
#
# Why this exists: a retrieval benchmark built on Project Gutenberg texts or on
# machine-generated filler measures what the model already memorised, not what
# the retriever found. Those topics also dominate the table (96% of rows), which
# makes the vector index too large to fit on disk, so the vector lane falls back
# to a sequential scan over millions of rows and every search hangs.
#
# Deleting in small batches keeps each transaction short and lets WAL recycle
# between them. A single statement over millions of rows would hold one giant
# transaction open and can run the filesystem out of space.
#
# Usage: bash purge_topics.sh [topic ...]      (default: archief bulk)
set -uo pipefail

TOPICS=("$@")
[ ${#TOPICS[@]} -eq 0 ] && TOPICS=(archief bulk)

BATCH="${PURGE_BATCH:-20}"
CONTAINER="${PURGE_CONTAINER:-smg-db-1}"
DB_USER="${POSTGRES_USER:-smg}"
DB_NAME="${POSTGRES_DB:-smg}"

# Build a quoted SQL list: 'archief','bulk'
LIST=""
for t in "${TOPICS[@]}"; do
  [ -n "$LIST" ] && LIST="$LIST,"
  LIST="$LIST'$t'"
done

psql_q() { docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -tAc "$1"; }
log() { echo "$(date +%T) $*"; }

log "purging topics: ${TOPICS[*]}"
log "before:"
docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" \
  -c "SELECT topic, count(*) FROM chunks GROUP BY topic ORDER BY 2 DESC"

removed=0
while true; do
  n=$(psql_q "WITH doomed AS (
        SELECT id FROM source_documents WHERE topic IN ($LIST) ORDER BY id LIMIT $BATCH
      )
      DELETE FROM source_documents s USING doomed d WHERE s.id = d.id RETURNING 1" | grep -c 1)
  [ "$n" -eq 0 ] && break
  removed=$((removed + n))

  if [ $((removed % 200)) -lt "$BATCH" ]; then
    left=$(psql_q "SELECT count(*) FROM source_documents WHERE topic IN ($LIST)")
    free=$(df -Pm / | awk 'NR==2 {print $4}')
    log "removed $removed documents, $left to go, ${free}MB free"
    # Checkpoint so WAL from the finished batches can be recycled instead of
    # accumulating for the whole run.
    psql_q "CHECKPOINT" > /dev/null
  fi
done

psql_q "CHECKPOINT" > /dev/null
log "done, removed $removed documents"
log "after:"
docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" \
  -c "SELECT topic, count(*) FROM chunks GROUP BY topic ORDER BY 2 DESC"
df -h / | tail -1
