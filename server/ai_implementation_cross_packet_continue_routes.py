"""Authenticated read-only current saved opportunity continuation."""
from contextlib import closing
from pathlib import Path
import sqlite3

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from shared import ai_implementation_cross_packet_portfolio as core
from shared import ai_implementation_cross_packet_continue as continuation
from shared import ai_implementation_review as contract
from . import ai_implementation_batch_routes as batch

router = APIRouter()
SCRIPT = Path(__file__).resolve().parents[1] / "dashboard" / "ai_implementation_cross_packet_continue.js"
FIELDS = {"items", "expected_inventory_sha256", "expected_reconciliation_sha256", "candidate_id", "purpose", "confirmed"}


def operation(request, payload):
    core.exact(payload, FIELDS, "cross-packet continuation request")
    core.require(payload["confirmed"] is True, "Explicit selected continuation required")
    from . import automation_pipeline as pipe
    batch.require_dashboard(request)
    with pipe._LOCK, closing(pipe._connect()) as conn, conn:
        conn.execute("BEGIN")
        batch.require_dashboard(request)
        ideas = [pipe._public(row) for row in conn.execute("SELECT * FROM ideas ORDER BY idea_id").fetchall()]
        receipt, checkpoint, packet = continuation.prepare(payload["items"], payload["expected_inventory_sha256"],
            payload["expected_reconciliation_sha256"], payload["candidate_id"], payload["purpose"], ideas, True)
        batch.require_dashboard(request)
    return {
        "format": "openworkgraph.implementation-cross-packet-continuation-response.v1",
        "continuation_sha256": receipt["continuation_sha256"], "receipt_json": contract._json(receipt).decode("utf-8"),
        "checkpoint_json": None if checkpoint is None else contract._json(checkpoint).decode("utf-8"),
        "packet_preview": packet, "portfolio_written": False, "execution_authorized": False,
        "external_model_invoked": False, "external_sharing_authorized": False,
    }


@router.post("/v1/ai-opportunity-handoff/cross-packet-continue")
async def resume(request: Request):
    payload = await batch.body(request)
    try:
        result = await run_in_threadpool(operation, request, payload)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError, sqlite3.Error):
        raise HTTPException(422, "Opportunity continuation refused; reconcile the current portfolio and inspect the exact selected saved lineage") from None
    batch.require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.get("/ai-implementation-cross-packet-continue.js", include_in_schema=False)
def script():
    return FileResponse(SCRIPT, media_type="application/javascript", headers={"Cache-Control": "no-store"})
