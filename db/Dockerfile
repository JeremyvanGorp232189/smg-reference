# Postgres 16 with pgvector (base image) and Apache AGE (compiled, PG16 branch).
# Mirrors the original internship stack one-to-one.
# Floating pg16 tag = always the newest pgvector (forward-only on Docker Hub).
# A persistent volume can lag the image's pgvector version, which makes
# halfvec opclasses "does not exist" (pgvector#628, immich#18469); the app's
# ALTER EXTENSION vector UPDATE at startup pulls the volume forward to match.
FROM pgvector/pgvector:pg16

ARG AGE_REF=PG16

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential git ca-certificates \
        postgresql-server-dev-16 libreadline-dev zlib1g-dev flex bison \
    && git clone --depth 1 --branch "${AGE_REF}" https://github.com/apache/age.git /tmp/age \
    && cd /tmp/age \
    && make install \
    && rm -rf /tmp/age \
    && apt-get purge -y build-essential git postgresql-server-dev-16 flex bison \
    && apt-get autoremove -y \
    && rm -rf /var/lib/apt/lists/*

COPY init/ /docker-entrypoint-initdb.d/
