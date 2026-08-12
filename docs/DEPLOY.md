# VPS deployment

Target: a small Linux VPS (2 vCPU / 4 GB is enough - all ML runs via the
Voyage and Anthropic APIs, so no GPU and no local model memory).

## 1. Provision

- Ubuntu 24.04, Docker + Docker Compose plugin
- Open ports 80/443 only; the API stays internal behind the reverse proxy
- Create a deploy user; disable root SSH password login

## 2. Deploy

```bash
git clone <repo-url> /opt/smg && cd /opt/smg
cp .env.example .env   # strong POSTGRES_PASSWORD + ROOT_TOKEN, real API keys, SMG_DOMAIN
docker login ghcr.io   # PAT with read:packages
docker compose -f docker-compose.yml -f docker-compose.prod.yml pull
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

CI publishes both images to GHCR on every green main build, so the VPS never
compiles Apache AGE - first deploy is a pull, updates are
`pull && up -d`. (Building on the VPS still works: drop the prod overlay.)

`docker-compose.prod.yml` removes the public Postgres port and adds a Caddy
reverse proxy with automatic HTTPS on your domain.

## 3. Assessor access

- Share the HTTPS endpoint plus a dedicated token (rotate afterwards with
  `scripts/rotate-api-key.sh` / `.ps1`).
- Read-only exploration: `GET /admin/audit`, `GET /admin/provenance/{id}`,
  `POST /search`.

## 4. Cloudflare ingress (as in the original)

Instead of (or next to) Caddy, expose the API through a Cloudflare tunnel -
no open inbound ports at all:

```bash
# named tunnel (production): create one in Zero Trust, put the token in .env
docker compose --profile tunnel up -d

# quick tunnel (demo): prints a trycloudflare.com URL
docker compose --profile quicktunnel up -d && docker compose logs -f tunnel-quick
```

The dashboard (`/admin/dashboard`, with upload folded in; `/portal` redirects
to it) and the MCP endpoint (`/mcp`) all ride the same tunnel. Add Cloudflare
Access in front of the hostname for the PIN + email-allowlist gate the
original portal had.

## 5. Corpus freshness (github-sync)

```bash
# cron on the VPS, mirroring the original github-sync Worker
*/15 * * * *  cd /opt/smg && ROOT_TOKEN=... python3 scripts/github_sync.py \
  --repo https://<token>@github.com/org/docs --topic docs
```

Only files whose content hash changed are re-ingested; `external_id` is
stable per path so updates replace instead of duplicate.

## 6. Operations

- Backups: `scripts/backup.sh` (pg_dump + gzip, 7-day rotation); cron line in
  the script header. The corpus is also regenerable from raw sources, so a
  nightly cadence is ample.
- Logs: `docker compose logs -f memory-api`
- Log retention: `audit_log` and `search_log` grow one row per request. Both
  are indexed on `created_at`, so a periodic prune is cheap - cron alongside the
  backup, e.g. keep 90 days:
  ```
  docker compose exec -T db psql -U smg -d smg -c \
    "DELETE FROM audit_log  WHERE created_at < now() - interval '90 days'; \
     DELETE FROM search_log WHERE created_at < now() - interval '90 days';"
  ```
- The corpus is regenerable: `source_documents.raw_content` is canonical, so a
  re-embed is `scripts/ingest_msmarco.py` away; the budget guard caps cost.
