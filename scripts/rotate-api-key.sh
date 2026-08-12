#!/usr/bin/env bash
# Rotate the ROOT_TOKEN: generate a fresh token, rewrite .env, restart the API.
# Mirrors the original's rotation script. PowerShell twin: rotate-api-key.ps1
set -euo pipefail

ENV_FILE="${1:-.env}"
[ -f "$ENV_FILE" ] || { echo "no $ENV_FILE found" >&2; exit 1; }

# python3, not python: the host running this (a Debian/Ubuntu VPS) ships
# python3 but often no bare `python`, unlike the venv the Makefile targets
NEW_TOKEN=$(python3 - <<'EOF'
import secrets
print(secrets.token_urlsafe(32))
EOF
)

cp "$ENV_FILE" "$ENV_FILE.bak"
if grep -q '^ROOT_TOKEN=' "$ENV_FILE"; then
  sed -i.tmp "s|^ROOT_TOKEN=.*|ROOT_TOKEN=$NEW_TOKEN|" "$ENV_FILE" && rm -f "$ENV_FILE.tmp"
else
  echo "ROOT_TOKEN=$NEW_TOKEN" >> "$ENV_FILE"
fi

echo "ROOT_TOKEN rotated (backup in $ENV_FILE.bak)"
echo "new token: $NEW_TOKEN"
echo "restarting memory-api..."
docker compose up -d memory-api
echo "done - distribute the new token and delete the backup"
