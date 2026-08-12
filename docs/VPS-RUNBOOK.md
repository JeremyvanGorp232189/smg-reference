# VPS runbook

How the deployed stack is put together, how to operate it, and the failure
modes that have actually happened on it. Written against the state as it stands
after the July 2026 corpus rebuild, not against the original deployment.

## The host

| | |
|---|---|
| Provider | Hostinger KVM |
| Host | `srv1808491.hstgr.cloud`, `187.127.68.64` |
| OS | Ubuntu 24.04 |
| Resources | 8 GB RAM, 96 GB disk, no swap |
| Access | `ssh root@187.127.68.64`, key authentication |
| Stack location | `/opt/smg` |

There is a second Hostinger box on this account running an unrelated project.
Check the hostname before running anything destructive.

**No swap is configured.** Under memory pressure the OOM killer acts
immediately rather than degrading, which is why the heavy index builds below
are tuned rather than left to defaults.

## Containers

| Container | Role | Port |
|---|---|---|
| `smg-db-1` | Postgres 16, pgvector, Apache AGE | 55433, bound to 127.0.0.1 |
| `smg-memory-api-1` | FastAPI retrieval service | 8080, bound to 127.0.0.1 |
| `smg-tunnel-quick-1` | Cloudflare quick tunnel for temporary ingress | none |
| `traefik-traefik-1` | reverse proxy | 80, 443 |

Ports are bound to the loopback interface deliberately. Docker publishes
straight past `ufw`, so a rule in the firewall would not have protected an
exposed port; binding to `127.0.0.1` does.

To reach the API from a workstation, forward it rather than exposing it:

```
ssh -f -N -L 18080:127.0.0.1:8080 root@187.127.68.64
curl -s localhost:18080/health
```

## Current corpus

| Topic | Chunks | Purpose |
|---|---|---|
| `ostraveen` | 316,014 | invented company, closed-world benchmark |
| `msmarco` | 201,817 | public benchmark with relevance judgements |
| `motivation` | 171,722 | mixed prose |
| `motivation-web` | 844 | mixed prose |
| `default` | 1 | smoke-test placeholder |

Indexes on `chunks`, all of which must report `indisvalid = true`:

| Index | Size | Serves |
|---|---|---|
| `chunks_embedding_hnsw` | 1798 MB | vector lane, halfvec HNSW |
| `chunks_content_trgm` | 380 MB | fuzzy and literal lanes |
| `chunks_tsv_gin` | 139 MB | lexical lane |
| `chunks_document_id_ord_key` | 30 MB | uniqueness |
| `chunks_pkey` | 21 MB | primary key |

```sql
SELECT c.relname, pg_size_pretty(pg_relation_size(c.oid)), i.indisvalid
FROM pg_class c JOIN pg_index i ON i.indexrelid = c.oid
WHERE i.indrelid = 'chunks'::regclass ORDER BY pg_relation_size(c.oid) DESC;
```

An index left behind by a failed build stays in the catalogue with
`indisvalid = false` and is silently ignored by the planner, so check the flag
rather than the name.

## Deploying a code change

The stack builds from source on the box.

```
scp memory-service/app/<file>.py root@187.127.68.64:/tmp/
ssh root@187.127.68.64
cd /opt/smg
cp /tmp/<file>.py memory-service/app/<file>.py
sed -i 's/\r$//' memory-service/app/<file>.py
docker compose build memory-api && docker compose up -d memory-api
curl -s -o /dev/null -w '%{http_code}\n' localhost:8080/health
```

The `sed` is not optional. Files copied from Windows carry CRLF, and a stray
`\r` in an environment value produces errors as unhelpful as
`role "smg\r" does not exist`.

## Bulk loading

Index maintenance dominates bulk insert cost, so drop the search indexes first
and rebuild them afterwards.

```
docker exec smg-db-1 psql -U smg -d smg -c \
  'DROP INDEX IF EXISTS chunks_embedding_hnsw;
   DROP INDEX IF EXISTS chunks_content_trgm;
   DROP INDEX IF EXISTS chunks_tsv_gin;'
```

Then ingest, then rebuild everything in one pass:

```
setsid nohup bash /root/finalize_vps.sh > /root/finalize.log 2>&1 < /dev/null &
```

`finalize_vps.sh` rebuilds the vector index through the API, both GIN indexes
through psql, and the fuzzy-lane vocabulary. It exists because the Python
equivalent needs `httpx`, which the host does not have; everything in the shell
version goes through `curl` and `psql`, both already present.

The vector index over 690k chunks takes roughly 15 to 20 minutes. Watch it
rather than guessing:

```sql
SELECT phase, round(100.0 * blocks_done / NULLIF(blocks_total, 0), 1)
FROM pg_stat_progress_create_index;
```

## Shrinking the corpus

Deleting a large fraction of the rows is the wrong operation. Measured on this
host, removing 8.7 million of 9.1 million chunks ran at roughly 220 rows per
second, which is about ten hours, and leaves a table that still needs a full
vacuum to return the space. The cost is retiring TOAST storage for the vectors
under random I/O, so attacking it from the delete side cannot win.

Copying the survivors is the same work in the opposite direction and took under
two minutes:

```
docker cp scripts/shrink_corpus.sql smg-db-1:/tmp/
docker exec smg-db-1 psql -U smg -d smg -f /tmp/shrink_corpus.sql        # copy
docker exec smg-db-1 psql -U smg -d smg -f /tmp/shrink_corpus_swap.sql   # swap
```

Phase one only writes new tables and can be repeated safely. Phase two runs as
a single transaction behind a guard that compares the copied row counts against
the source and aborts rather than dropping anything on a partial copy.

Two things that phase two must get right, both learned by getting them wrong:
index the copy before the graph-table cleanup probes it, or that cleanup
degrades into a nested loop that never finishes; and create the constraints
under temporary names, because index names are unique per schema and the old
table still holds the real ones until it is dropped.

After the swap, restart the API. Its connection pool caches prepared statements
against table OIDs that no longer exist.

## Backups

A cron entry at 03:15 runs `/opt/smg/scripts/backup.sh`. The script refuses to
start unless free space is at least half of `pg_database_size`, writes to a
`.partial` name and renames only on a clean exit, and deletes zero-byte files
before rotation counts anything.

Every one of those rules is there because its absence caused an outage. The
original script rotated on file count rather than bytes, so seven dumps of a
20 GB database were always going to exceed a 96 GB disk; it wrote under the
final name, so a partial dump was indistinguishable from a good one; and failed
runs left zero-byte files that rotation counted as valid backups, which quietly
evicted the last good backup after a week of failures.

Check that backups are actually happening, not just scheduled:

```
ls -lhS /opt/smg/backups/
```

A refusal is logged and is the correct behaviour, not a failure:

```
ABORT: 19828MB free, need 36007MB for a 72015MB database.
```

## Failure modes seen on this host

**Disk full.** Postgres keeps answering until it cannot write, then stops
abruptly. Recover by removing backups first, since they are the largest
disposable objects, then `docker builder prune -f`.

**Vector lane with no index.** With a valid embedding key and no vector index,
every search runs a sequential scan over the whole table and hangs for minutes.
`statement_timeout` is `0`, so nothing interrupts it. Diagnose with:

```sql
SELECT now() - query_start, left(query, 60) FROM pg_stat_activity
WHERE state = 'active' AND query LIKE '%embedding <=>%';
```

Cancel with `pg_cancel_backend(pid)`. Note the trap: a query containing that
pattern as a literal will match itself and cancel its own session.

**Invalid embedding key.** An empty `VOYAGE_API_KEY` makes the service skip
embedding and store null vectors, which degrades gracefully. An *invalid* key
raises on every call, so ingest fails hard while search silently drops to four
lanes. A broken key therefore behaves worse than no key at all. The tell is
`vector_cosine: null` on every hit.

**Long jobs dying with the shell.** Anything longer than a few minutes needs
`setsid nohup ... < /dev/null &`. A plain background job does not survive the
SSH session closing.

## Health check

```
ssh root@187.127.68.64 "
  df -h / | tail -1
  docker ps --format '{{.Names}}\t{{.Status}}'
  curl -s -o /dev/null -w 'api %{http_code}\n' localhost:8080/health
  docker exec smg-db-1 psql -U smg -d smg -tAc \
    \"SELECT count(*) FILTER (WHERE indisvalid) || '/' || count(*)
      FROM pg_index WHERE indrelid='chunks'::regclass\"
"
```

Healthy looks like: disk under 80 percent, four containers up, API 200, and
five of five indexes valid.
