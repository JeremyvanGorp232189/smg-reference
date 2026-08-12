#!/usr/bin/env bash
# Temporary public URL via Cloudflare quick tunnel - no domain, no account
# coupling. Run ON the VPS (or any host running the stack):
#
#   bash scripts/tunnel-url.sh          print the current URL + ready links
#   bash scripts/tunnel-url.sh --new    restart the tunnel for a FRESH URL
#                                       (old link stops working immediately)
#
# The URL changes whenever the tunnel container restarts; rerun this script
# any time to get the current one.
set -euo pipefail

cd "$(dirname "$0")/.."

if [ "${1:-}" = "--new" ]; then
  docker compose --profile quicktunnel rm -sf tunnel-quick > /dev/null 2>&1 || true
fi

# ensure the quick tunnel is running
docker compose --profile quicktunnel up -d tunnel-quick > /dev/null 2>&1

# wait for the URL to appear in the logs; recent cloudflared versions run
# 30-60s of connectivity prechecks before the URL prints, so poll up to 2 min
URL=""
for _ in $(seq 1 60); do
  URL=$(docker compose logs tunnel-quick 2>&1 | grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' | tail -1)
  [ -n "$URL" ] && break
  sleep 2
done
[ -n "$URL" ] || { echo "geen tunnel-URL gevonden; check: docker compose logs tunnel-quick" >&2; exit 1; }

TOKEN=$(grep '^ROOT_TOKEN=' .env | cut -d= -f2)

echo "Publieke basis-URL : $URL"
echo
echo "Dashboard (één klik, token inbegrepen; upload zit erin, /portal redirect hierheen):"
echo "  $URL/admin/dashboard#token=$TOKEN"
echo
echo "MCP voor Claude Code:"
echo "  claude mcp add smg --transport http $URL/mcp --header \"Authorization: Bearer $TOKEN\""
echo
echo "MCP voor Claude Desktop (custom connector, geen headers nodig):"
echo "  $URL/mcp?token=$TOKEN"
