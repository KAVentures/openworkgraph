"""Optional manual SAP order-to-cash source configuration and reads.

Retained connection status and disconnect remain in the management router.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from . import sap_o2c_sync as sync
from .sap_o2c_http import _require_dashboard, _call

router = APIRouter()


@router.put("/v1/sources/sap-o2c")
async def sap_o2c_configure(request: Request):
    _require_dashboard(request)
    body = bytearray()
    async for chunk in request.stream():
        if len(chunk) > 4096 - len(body):
            raise HTTPException(413, "configuration is too large")
        body.extend(chunk)
    try:
        payload = json.loads(body)
    except ValueError:
        raise HTTPException(422, "configuration must be JSON") from None
    _require_dashboard(request)
    result = _call(sync.configure, payload)
    _require_dashboard(request)
    return result


@router.post("/v1/sources/sap-o2c/run")
async def sap_o2c_run(request: Request):
    _require_dashboard(request)
    if request.headers.get("x-owg-source-read-confirmed") != "true":
        raise HTTPException(403, "Confirm this read from SAP and the local event-log write first")
    result = await run_in_threadpool(_call, sync.run)
    _require_dashboard(request)
    return result
