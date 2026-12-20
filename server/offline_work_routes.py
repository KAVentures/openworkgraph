"""Explicit owner-only dashboard declarations; never a capture or AI route."""
from __future__ import annotations

import json
from pathlib import Path
from zoneinfo import ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from shared.offline_work_log import MAX_BYTES, _unique_pairs
from . import offline_work_store as store
from .local_auth import dashboard_session_valid

router = APIRouter()
_SCRIPT = Path(__file__).resolve().parents[1] / "dashboard" / "offline_work_log.js"


def _owner(request: Request) -> None:
    raw = str(request.headers.get("authorization") or "")
    if not raw.lower().startswith("owg-session ") or not dashboard_session_valid(raw[12:].strip()):
        raise HTTPException(403, "Local dashboard session required")


def _reply(data: dict) -> JSONResponse:
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


@router.get("/offline-work-log.js")
def script() -> FileResponse:
    return FileResponse(_SCRIPT, media_type="application/javascript", headers={"Cache-Control": "no-store"})


@router.get("/v1/offline-work-log")
def list_days(request: Request):
    _owner(request)
    try:
        return _reply(store.list_days())
    except (OSError, ValueError):
        raise HTTPException(422, "Offline declaration store unavailable") from None


@router.post("/v1/offline-work-log")
async def save_day(request: Request):
    _owner(request)
    from asyncio import to_thread
    try:
        body = bytearray()
        async for chunk in request.stream():
            if len(chunk) > MAX_BYTES - len(body):
                raise HTTPException(413, "Offline declaration exceeds limit")
            body.extend(chunk)
        payload = json.loads(body, object_pairs_hook=_unique_pairs)
        if not isinstance(payload, dict) or set(payload) != {"day", "zone", "intervals", "confirm_self_report"}:
            raise ValueError("invalid payload")
        packet = await to_thread(store.save_day, **payload)
        return _reply(packet)
    except FileExistsError:
        raise HTTPException(409, "A day declaration already exists; delete it explicitly before replacing") from None
    except (OSError, ValueError, TypeError, OverflowError, RecursionError, ZoneInfoNotFoundError):
        raise HTTPException(422, "Invalid declaration, overlap, retention or deletion boundary") from None


@router.delete("/v1/offline-work-log/{day}")
def delete_day(day: str, request: Request):
    _owner(request)
    if request.headers.get("X-OWG-Confirm-Delete") != "offline-work-day":
        raise HTTPException(422, "Explicit deletion confirmation required")
    try:
        return _reply({"deleted_days": store.delete_day(day)})
    except (OSError, ValueError):
        raise HTTPException(422, "Offline declaration deletion unavailable") from None
