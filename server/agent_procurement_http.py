"""Shared HTTP boundary for procurement review and scoped producer routes."""
from __future__ import annotations

import json

from fastapi import HTTPException

from shared import agent_procurement as single
from .local_auth import dashboard_session_valid


# Two 8 MiB input documents plus JSON string escaping. Limit the incoming
# stream and separately enforce each decoded document's original byte limit.
MAX_ENVELOPE = 2 * single.MAX_BYTES * 2 + 65536


def _require_dashboard(request):
    auth = str(request.headers.get("authorization") or "")
    if not auth.lower().startswith("owg-session ") or not dashboard_session_valid(auth[len("owg-session "):].strip()):
        raise HTTPException(403, "Local dashboard session required for agent procurement")


async def _envelope(request, max_bytes=MAX_ENVELOPE):
    if str(request.headers.get("content-type") or "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Procurement request must be JSON")
    body=bytearray()
    async for part in request.stream():
        if len(body)+len(part)>max_bytes:
            raise HTTPException(413, "Procurement request exceeds the supported size")
        body.extend(part)
    def unique(pairs):
        out={}
        for key,value in pairs:
            if key in out:raise ValueError("duplicate key")
            out[key]=value
        return out
    def invalid(_):
        raise ValueError("nonfinite number")
    try:
        return json.loads(body,object_pairs_hook=unique,parse_constant=invalid)
    except (ValueError,UnicodeError,RecursionError):
        raise HTTPException(422,"Invalid procurement request JSON") from None
