"""Token auth. Constant-time comparison against ROOT_TOKEN.

Two presentation forms:
- Authorization: Bearer <token>  (preferred; Claude Code, curl, scripts)
- ?token=<token> query parameter (for MCP clients whose connector UI cannot
  send custom headers, e.g. Claude Desktop: use https://host/mcp?token=...)
"""

import hmac

from fastapi import HTTPException, Request

from app.config import settings


def require_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if header.startswith("Bearer "):
        token = header.removeprefix("Bearer ").strip()
    else:
        token = request.query_params.get("token", "")
    if not token:
        raise HTTPException(status_code=401, detail="missing bearer token")
    expected = settings().root_token
    if not expected or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=403, detail="invalid token")
    return "root"
