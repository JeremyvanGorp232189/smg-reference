#!/usr/bin/env bash
# One-shot VPS bootstrap for a fresh Ubuntu 24.04 box.
# Run as root:  bash <(curl -fsSL <raw-url>)  or copy this file over and run.
# After this script: fill /opt/smg/.env, docker login ghcr.io, then
#   cd /opt/smg && docker compose -f docker-compose.yml -f docker-compose.prod.yml pull && \
#   docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
set -euo pipefail

REPO_URL="${1:-}"  # https://<PAT>@github.com/jeremy-data-ai/smg-reference.git

echo "== system packages =="
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get upgrade -yq
apt-get install -yq ca-certificates curl git ufw

echo "== docker (official repo) =="
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update -q
apt-get install -yq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

echo "== firewall: ssh + http/https only =="
ufw default deny incoming
ufw default allow outgoing
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

echo "== clone =="
if [ -n "$REPO_URL" ] && [ ! -d /opt/smg ]; then
  git clone "$REPO_URL" /opt/smg
  cp /opt/smg/.env.example /opt/smg/.env
  echo "repo cloned to /opt/smg - edit /opt/smg/.env next"
fi

echo "== done =="
echo "next steps:"
echo "  1. edit /opt/smg/.env  (POSTGRES_PASSWORD, ROOT_TOKEN, VOYAGE_API_KEY, SMG_DOMAIN)"
echo "  2. docker login ghcr.io  (GitHub PAT with read:packages)"
echo "  3. cd /opt/smg && docker compose -f docker-compose.yml -f docker-compose.prod.yml pull"
echo "  4. docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d"
echo "  5. bash scripts/smoke.sh"
