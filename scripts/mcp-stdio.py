"""Local stdio MCP server for smg-reference.

The service already speaks MCP over HTTP (POST /mcp). This is the same MCP over
stdio, so a desktop client (Claude Desktop, Cursor) can spawn it as a local
process - no HTTP server, no tunnel, no token-in-URL. It connects straight to
Postgres and reuses the exact HTTP dispatch (the JSONResponse body is unwrapped,
so there is one source of truth for the tool logic).

Claude Desktop config (claude_desktop_config.json):
  "mcpServers": {
    "smg": { "command": "python", "args": ["/abs/path/scripts/mcp-stdio.py"] }
  }

Needs a reachable Postgres: run it from the repo root with the stack up so it
picks up .env (POSTGRES_HOST=localhost, the published port).
"""

import asyncio
import json
import os
import sys
from pathlib import Path


def _load_env(path: str = ".env") -> None:
    env = Path(__file__).resolve().parents[1] / path
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


# env before importing app: settings() is cached on first read
_load_env()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "memory-service"))

from app.db import close_pool, get_pool  # noqa: E402
from app.mcp_server import dispatch  # noqa: E402


async def _serve() -> None:
    await get_pool()  # warm the pool before the first request
    loop = asyncio.get_event_loop()
    out = sys.stdout
    while True:
        # MCP stdio framing is newline-delimited JSON, one message per line
        line = await loop.run_in_executor(None, sys.stdin.readline)
        if not line:  # EOF: client closed the pipe
            break
        line = line.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            out.write(json.dumps(
                {"jsonrpc": "2.0", "id": None,
                 "error": {"code": -32700, "message": "parse error"}}
            ) + "\n")
            out.flush()
            continue
        response = await dispatch(payload)
        # notifications (no id) get a 202 with an empty body -> emit nothing
        if getattr(response, "status_code", 200) == 202:
            continue
        body = getattr(response, "body", b"")
        if body:
            out.write(body.decode() + "\n")
            out.flush()


def main() -> int:
    try:
        asyncio.run(_serve())
    except KeyboardInterrupt:
        pass
    finally:
        with __import__("contextlib").suppress(Exception):
            asyncio.run(close_pool())
    return 0


if __name__ == "__main__":
    sys.exit(main())
