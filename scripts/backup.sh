#!/usr/bin/env bash
# Nightly Postgres backup with 7-day rotation. Cron on the VPS:
#   15 3 * * *  cd /opt/smg && bash scripts/backup.sh >> data/backup.log 2>&1
#
# Restore (into a FRESH database, never the live one - a plain pg_dump has no
# DROP statements, so restoring over existing tables errors on conflicts):
#   docker compose exec -T db psql -U smg -d postgres -c 'CREATE DATABASE smg_restore'
#   gunzip -c backups/smg-<date>.sql.gz | docker compose exec -T db psql -U smg -d smg_restore
# The relational corpus (chunks, entities, relations, entity_edges) restores
# fully; the graph lane reads those tables directly. Apache AGE's own graph
# registration in ag_catalog is not carried by pg_dump, but nothing queries it
# at runtime (no cypher() calls), so retrieval works after a restore.
set -euo pipefail

BACKUP_DIR="${1:-backups}"
KEEP="${BACKUP_KEEP:-3}"
# Require free space proportional to the database rather than a fixed figure.
# A gzipped dump of this corpus lands near a third of pg_database_size, so half
# leaves a comfortable margin, and the requirement shrinks automatically when
# the corpus does. A fixed threshold cannot do that: it is either too low to
# protect a large database or too high to ever allow a small one.
NEED_RATIO="${BACKUP_NEED_RATIO:-50}"   # percent of database size
MIN_FREE_FLOOR_MB="${BACKUP_MIN_FREE_MB:-2000}"
mkdir -p "$BACKUP_DIR"

log() { echo "$(date -Iseconds) $*"; }

# Empty files are failed runs, not backups. Left in place they are counted by
# rotation, so a week of failures silently evicts the last good backup.
find "$BACKUP_DIR" -maxdepth 1 -name 'smg-*.sql.gz' -size 0 -print -delete |
  while read -r empty; do log "removed empty backup: $empty"; done
rm -f "$BACKUP_DIR"/smg-*.sql.gz.partial

DB_MB=$(docker compose exec -T db psql -U "${POSTGRES_USER:-smg}" \
  -d "${POSTGRES_DB:-smg}" -tAc \
  "SELECT pg_database_size(current_database())/1024/1024" 2>/dev/null | tr -d '\r' || echo 0)
[ -n "$DB_MB" ] || DB_MB=0

NEED_MB=$((DB_MB * NEED_RATIO / 100))
[ "$NEED_MB" -lt "$MIN_FREE_FLOOR_MB" ] && NEED_MB="$MIN_FREE_FLOOR_MB"

FREE_MB=$(df -Pm "$BACKUP_DIR" | awk 'NR==2 {print $4}')
if [ "$FREE_MB" -lt "$NEED_MB" ]; then
  log "ABORT: ${FREE_MB}MB free, need ${NEED_MB}MB for a ${DB_MB}MB database."
  log "No backup was taken. Shrink the database or add disk."
  exit 1
fi

STAMP=$(date +%Y%m%d-%H%M%S)
OUT="$BACKUP_DIR/smg-$STAMP.sql.gz"
TMP="$OUT.partial"

# Write to a .partial name and rename only after a clean exit, so an interrupted
# or out-of-disk dump can never be mistaken for a usable backup.
if ! docker compose exec -T db pg_dump -U "${POSTGRES_USER:-smg}" "${POSTGRES_DB:-smg}" \
     | gzip > "$TMP"; then
  log "ABORT: pg_dump failed, discarding partial file"
  rm -f "$TMP"
  exit 1
fi

if [ ! -s "$TMP" ]; then
  log "ABORT: dump produced an empty file, discarding"
  rm -f "$TMP"
  exit 1
fi

mv "$TMP" "$OUT"
log "backup written: $OUT ($(du -h "$OUT" | cut -f1))"

# rotate: keep the newest $KEEP
ls -1t "$BACKUP_DIR"/smg-*.sql.gz 2>/dev/null | tail -n +$((KEEP + 1)) | while read -r old; do
  rm -f "$old"
  log "rotated out: $old"
done
