# Build context is the repo root (see docker-compose.yml) so this multi-stage
# build can compile the Astro dashboard and bundle it into the API image. The
# whole product still ships in one `docker compose up`.

# --- stage 1: build the Astro 5 dashboard to static files ---
FROM node:22-slim AS dashboard
WORKDIR /app
COPY dashboard/package.json dashboard/package-lock.json* ./
RUN npm install --no-audit --no-fund
COPY dashboard/ ./
RUN npm run build

# --- stage 2: the Python API, serving the built dashboard ---
FROM python:3.12-slim

WORKDIR /srv
COPY memory-service/pyproject.toml ./
RUN pip install --no-cache-dir .

COPY memory-service/app/ ./app/
# the compiled dashboard, served by FastAPI at /admin/dashboard
COPY --from=dashboard /app/dist ./app/static/dashboard

# non-root
RUN useradd -r -u 10001 smg
USER smg

EXPOSE 8080

# readiness: /health checks DB connectivity and is excluded from the audit log,
# so this lets `docker compose up` and orchestration wait for a ready API
# (Python's urllib avoids adding curl to the slim image)
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8080/health', timeout=4).status==200 else 1)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
