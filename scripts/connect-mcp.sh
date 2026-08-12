#!/usr/bin/env bash
# One command from your workstation to a connected MCP server in Claude Code:
#   bash scripts/connect-mcp.sh [vps-host]
#
# Fetches the current quick-tunnel URL and token from the VPS, replaces any
# stale registration, registers the server, and verifies the connection.
# Rerun any time the tunnel URL rotates. For Claude Desktop, paste the
# printed ?token= URL as a custom connector instead.
set -euo pipefail

# Target host as an argument or via SMG_VPS_HOST; no production host is baked
# into this reference repo (keep infrastructure out of the codebase).
HOST="${1:-${SMG_VPS_HOST:-}}"
if [ -z "$HOST" ]; then
  echo "usage: bash scripts/connect-mcp.sh <user@host>   (or set SMG_VPS_HOST)" >&2
  exit 2
fi

echo "== huidige tunnel-URL ophalen van $HOST =="
OUTPUT=$(ssh "$HOST" 'bash /opt/smg/scripts/tunnel-url.sh')
URL=$(echo "$OUTPUT" | grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' | head -1)
TOKEN=$(ssh "$HOST" "grep '^ROOT_TOKEN=' /opt/smg/.env | cut -d= -f2")
[ -n "$URL" ] && [ -n "$TOKEN" ] || { echo "kon URL of token niet ophalen" >&2; exit 1; }
echo "URL: $URL"

echo "== registreren in Claude Code =="
claude mcp remove smg > /dev/null 2>&1 || true
claude mcp remove smg-vps > /dev/null 2>&1 || true
claude mcp add smg --transport http "$URL/mcp" --header "Authorization: Bearer $TOKEN"

echo "== verifieren =="
claude mcp list 2>&1 | grep smg

echo
echo "Claude Desktop (custom connector, geen headers):"
echo "  $URL/mcp?token=$TOKEN"
echo "Dashboard:"
echo "  $URL/admin/dashboard#token=$TOKEN"
