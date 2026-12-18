"""Shared local SAP source HTTP session and response mapping."""
from __future__ import annotations

from typing import Any
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from . import sap_o2c_sync as sync
from .local_auth import dashboard_session_valid


def _require_dashboard(request: Request) -> None:
    auth = str(request.headers.get("authorization") or "")
    if not auth.lower().startswith("owg-session ") or not dashboard_session_valid(auth[len("owg-session "):].strip()):
        raise HTTPException(403, "Local dashboard session required for the SAP source")


def _call(operation, *args: Any, **kwargs: Any) -> JSONResponse:
    try:
        return JSONResponse(operation(*args, **kwargs), headers={"Cache-Control": "no-store"})
    except sync.SyncError as exc:
        raise HTTPException(exc.status, {"code": exc.code, "message": str(exc)}) from None
