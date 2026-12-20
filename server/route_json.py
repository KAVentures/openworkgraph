"""Shared bounded JSON reader for local HTTP adapters, without feature imports."""
from __future__ import annotations

import json
from typing import Any

from fastapi import HTTPException, Request


async def read_json_body(request: Request, what: str, *, strict: bool = False, limit: int = 65536) -> Any:
    if not str(request.headers.get("content-type") or "").startswith("application/json"):
        raise HTTPException(415, f"{what} must be JSON")
    body = bytearray()
    async for chunk in request.stream():
        if len(chunk) > limit - len(body):
            raise HTTPException(413, f"{what} is too large")
        body.extend(chunk)
    try:
        if strict:
            def pairs(items):
                result = {}
                for key, value in items:
                    if key in result:
                        raise ValueError("Repeated JSON key")
                    result[key] = value
                return result
            def constant(_):
                raise ValueError("Non-finite JSON value")
            return json.loads(body, object_pairs_hook=pairs, parse_constant=constant)
        return json.loads(body)
    except (ValueError, UnicodeError, RecursionError):
        raise HTTPException(422, f"{what} is not valid JSON") from None
