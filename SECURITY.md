# Security

Design notes for reviewers. The original ran against confidential company
data; this reference build keeps the same posture on an open corpus so every
control can be inspected and tested.

## Authentication and transport

- Every data endpoint (REST, MCP, dashboard API calls) requires a bearer
  token, compared constant-time (`hmac.compare_digest`).
- The HTML shell (`/admin/dashboard`; `/portal` redirects to it) contains no
  data; the browser stores the token in localStorage and sends it per request.
- A `?token=` query-param fallback exists for header-less MCP connectors (e.g.
  Claude Desktop). Because that puts the token in a URL, three controls stop it
  leaking: `Referrer-Policy: no-referrer` (no Referer to third parties), and
  redaction of `token`/`key`/`password` query params in both the DB audit log
  and the uvicorn access log.
- Response hardening headers on every request, independent of the proxy so they
  hold on local/tunnel deploys too: `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, plus a
  `Content-Security-Policy` scoped to the dashboard (self + the webfont host).
- Rotation: `scripts/rotate-api-key.{sh,ps1,bat}` generates a fresh token,
  rewrites `.env` with a backup, and restarts the API.
- Ingress options keep inbound surface minimal: Caddy terminates TLS (adding
  HSTS on top of the app headers), or a Cloudflare tunnel removes open inbound
  ports entirely; Cloudflare Access adds a PIN/email-allowlist gate as in the
  original portal.

## Database

- Parameterized queries only (asyncpg `$n` placeholders); no string-built SQL
  with user input anywhere in the request path.
- Postgres initialized with `scram-sha-256` host auth; credentials live in
  `.env`, never in code or images.
- In production compose the database port is not published.

## Application

- Containers run as non-root users (`smg`, uid 10001).
- The dashboard renders retrieved content exclusively via `textContent`, never
  `innerHTML` - corpus content cannot inject DOM (stored-XSS safe by
  construction).
- Claude extraction frames chunk text as data inside `<chunk>` tags with an
  instruction that it is never to be followed - prompt-injection resistant by
  prompt design, and extraction failures never block ingest.
- The Voyage token budget guard aborts runaway embedding runs before they
  spend past `VOYAGE_MAX_TOKENS_PER_RUN`.

## Accountability

- One `audit_log` row per API call: caller, method, path, query, status,
  duration (GDPR Art. 5(2) accountability). Inspectable via `/admin/audit`
  and the dashboard. Secret query params (`token`/`key`/`password`) are redacted
  before the row is written, so the log the endpoint serves back cannot leak a
  token.
- Provenance per chunk (`/admin/provenance/{id}`): source document, content
  hash, facts, entities - answers "why was this returned".

## Reporting

This is a private reference repository; report anything you find via a GitHub
issue in this repo.
