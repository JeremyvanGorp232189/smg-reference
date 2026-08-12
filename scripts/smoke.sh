#!/usr/bin/env bash
# Smoke test: proves the full stack works end to end. Run it straight after
# `docker compose up` - it loads .env itself, so no manual export is needed.
set -u

# load .env from the repo root if the credentials are not already exported, so
# `bash scripts/smoke.sh` works on its own (the runbook's second step)
_here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -z "${ROOT_TOKEN:-}" ] && [ -f "$_here/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  . "$_here/.env"
  set +a
fi

API="${SMG_API:-http://localhost:8080}"
ROOT_TOKEN="${ROOT_TOKEN:-}"
PGPORT="${POSTGRES_PORT:-55433}"
PGUSER="${POSTGRES_USER:-smg}"
PGDB="${POSTGRES_DB:-smg}"
PASS=0
FAIL=0

check() {
  local name="$1"; shift
  if "$@" > /dev/null 2>&1; then
    echo "ok   $name"; PASS=$((PASS+1))
  else
    echo "FAIL $name"; FAIL=$((FAIL+1))
  fi
}

psql_c() { docker compose exec -T db psql -U "$PGUSER" -d "$PGDB" -tAc "$1"; }
psql_ok() { docker compose exec -T db psql -U "$PGUSER" -d "$PGDB" -tAc "$1" | grep -q "$2"; }

# 1-5: database layer
check "db reachable"          docker compose exec -T db pg_isready -U "$PGUSER" -d "$PGDB"
check "pgvector loaded"       psql_ok "SELECT count(*) FROM pg_extension WHERE extname='vector'" 1
check "pg_trgm loaded"        psql_ok "SELECT count(*) FROM pg_extension WHERE extname='pg_trgm'" 1
check "age loaded"            psql_ok "SELECT count(*) FROM pg_extension WHERE extname='age'" 1
check "graph exists"          psql_ok "SELECT count(*) FROM ag_catalog.ag_graph WHERE name='smg'" 1

# 6-8: schema
check "chunks table"          psql_ok "SELECT count(*) FROM information_schema.tables WHERE table_name='chunks'" 1
check "audit_log table"       psql_ok "SELECT count(*) FROM information_schema.tables WHERE table_name='audit_log'" 1
check "hnsw index"            psql_ok "SELECT count(*) FROM pg_indexes WHERE indexname='chunks_embedding_hnsw'" 1

# 9-11: api layer
check "health endpoint"       curl -sf "$API/health"
check "auth gate (401/403)"   bash -c "code=\$(curl -s -o /dev/null -w '%{http_code}' -X POST $API/search -H 'Content-Type: application/json' -d '{\"query\":\"x\"}'); [ \"\$code\" = 401 ] || [ \"\$code\" = 403 ]"
check "auth accepts token"    bash -c "curl -sf -X POST $API/search -H 'Authorization: Bearer $ROOT_TOKEN' -H 'Content-Type: application/json' -d '{\"query\":\"smoke\",\"lanes\":[\"lexical\"]}'"

# 12-14: round trip (lexical lane needs no API keys)
check "ingest round-trip"     bash -c "curl -sf -X POST $API/ingest -H 'Authorization: Bearer $ROOT_TOKEN' -H 'Content-Type: application/json' -d '{\"filename\":\"smoke.txt\",\"content\":\"SmokeTestMarker InsertCancellation appears in this smoke document.\",\"external_id\":\"smoke:1\",\"extract\":false}'" || true
check "literal lane finds id" bash -c "curl -sf -X POST $API/search -H 'Authorization: Bearer $ROOT_TOKEN' -H 'Content-Type: application/json' -d '{\"query\":\"InsertCancellation\",\"lanes\":[\"literal\"]}' | grep -q SmokeTestMarker"
check "lexical lane works"    bash -c "curl -sf -X POST $API/search -H 'Authorization: Bearer $ROOT_TOKEN' -H 'Content-Type: application/json' -d '{\"query\":\"smoke document\",\"lanes\":[\"lexical\"]}' | grep -q hits"

# 15-16: audit
check "audit rows written"    bash -c "[ \"\$(docker compose exec -T db psql -U $PGUSER -d $PGDB -tAc 'SELECT count(*) FROM audit_log')\" -gt 0 ]"
check "provenance endpoint"   bash -c "curl -sf $API/admin/audit?limit=1 -H 'Authorization: Bearer $ROOT_TOKEN'"
# out-of-range list limits must be rejected as 422, never crash into a 500
check "limit bounds (422)"    bash -c "code=\$(curl -s -o /dev/null -w '%{http_code}' '$API/admin/audit?limit=-5' -H 'Authorization: Bearer $ROOT_TOKEN'); [ \"\$code\" = 422 ]"
# the ?token= auth fallback must never persist the token into the audit log
check "audit redacts token"   bash -c "curl -s -o /dev/null '$API/admin/audit?limit=1&token=$ROOT_TOKEN'; [ \"\$(docker compose exec -T db psql -U $PGUSER -d $PGDB -tAc \"SELECT count(*) FROM audit_log WHERE query LIKE '%token=$ROOT_TOKEN%'\")\" = 0 ]"

# 17-18: mcp + ui surfaces
check "mcp initialize"        bash -c "curl -sf -X POST $API/mcp -H 'Authorization: Bearer $ROOT_TOKEN' -H 'Content-Type: application/json' -d '{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"initialize\",\"params\":{}}' | grep -q protocolVersion"
check "dashboard and portal"  bash -c "curl -sf $API/admin/dashboard > /dev/null && curl -sf $API/portal > /dev/null"
check "security headers"      bash -c "curl -s -D - -o /dev/null $API/admin/dashboard/ | grep -qi 'x-frame-options: DENY' && curl -s -D - -o /dev/null $API/admin/dashboard/ | grep -qi 'referrer-policy: no-referrer'"
check "hnsw memory-resident"  bash -c "curl -sf $API/admin/index/status -H 'Authorization: Bearer $ROOT_TOKEN' | grep -q '\"fits_in_shared_buffers\": *true'"

echo
echo "passed: $PASS  failed: $FAIL"
[ "$FAIL" -eq 0 ]
