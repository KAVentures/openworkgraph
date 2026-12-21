"""Retained SAP connection status, disconnect and local dashboard asset."""
from __future__ import annotations

from fastapi import APIRouter, Request
from pathlib import Path

from fastapi.responses import FileResponse

from . import sap_o2c_sync as sync
from .sap_o2c_http import _require_dashboard, _call

router = APIRouter()
_SCRIPT = Path(__file__).resolve().parents[1] / "dashboard" / "sap_o2c.js"


@router.get("/sap-o2c.js")
def sap_o2c_script() -> FileResponse:
    return FileResponse(_SCRIPT, media_type="application/javascript")


@router.get("/v1/sources/sap-o2c")
async def sap_o2c_status(request: Request):
    _require_dashboard(request)
    return _call(sync.status)


@router.post("/v1/sources/sap-o2c/disconnect")
async def sap_o2c_disconnect(request: Request):
    _require_dashboard(request)
    return _call(sync.disconnect)
