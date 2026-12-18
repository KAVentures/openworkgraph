"""Write-only native monitoring producer HTTP boundary.

The secure application routes this exact path to scoped credential
authentication before reading its body. No dashboard/MCP grant is accepted.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from . import agent_procurement_monitor_journal as journal
from . import agent_procurement_monitor_telemetry as telemetry
from .agent_procurement_http import _envelope

router = APIRouter()


@router.post("/v1/process-catalog/procurement-producer/ingest")
async def ingest_monitor_producer(request: Request):
    # Separate write-only capability, never accepted by dashboard or MCP.
    try:
        if request.headers.get("origin"):
            raise HTTPException(403,"Native producer requests only")
        credential=await run_in_threadpool(telemetry.authenticate,request.headers.get("authorization"))
        payload=await _envelope(request,max_bytes=512*1024)
        result=await run_in_threadpool(telemetry.ingest,credential,payload)
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except journal.JournalError as exc:
        raise HTTPException(exc.status,str(exc)) from None
    except sqlite3.Error:
        raise HTTPException(503,"Local procurement storage temporarily unavailable") from None
    except (ValueError,TypeError,KeyError,RecursionError,OverflowError):
        raise HTTPException(422,"Invalid monitoring producer evidence") from None
