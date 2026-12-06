"""Authenticated, read-only cross-packet discovery portfolio bridge."""
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from shared import ai_implementation_cross_packet_portfolio as core
from shared import ai_implementation_review as contract
from . import ai_implementation_batch_routes as batch
from . import ai_implementation_portfolio_routes as portfolio

router = APIRouter()
SCRIPT = Path(__file__).resolve().parents[1] / "dashboard" / "ai_implementation_cross_packet.js"
BASE = {"items", "confirmed"}
WITH_INVENTORY = BASE | {"expected_inventory_sha256"}
FIELDS = {
    "inventory": BASE,
    "worklist": WITH_INVENTORY | {"currency"},
    "compare": WITH_INVENTORY | {"worklist_json"},
    "reconcile": WITH_INVENTORY,
    "select": WITH_INVENTORY | {"candidate_id"},
}


def documents(payload, operation):
    core.require(operation in FIELDS, "Unknown cross-packet operation")
    core.exact(payload, FIELDS[operation], "cross-packet request")
    core.require(payload["confirmed"] is True, "Explicit local operation required")
    items = payload["items"]
    checkpoint = packet = None
    if operation == "inventory":
        value = core.inventory(items, True)
        field = "inventory_sha256"
    else:
        expected = payload["expected_inventory_sha256"]
        if operation == "worklist":
            value = core.worklist(items, expected, payload["currency"], True)
            field = "inventory_sha256"
        elif operation == "compare":
            plan = core.decode(payload["worklist_json"], core.MAX_PLAN_BYTES)
            value = core.compare(items, expected, plan, True)
            field = "comparison_sha256"
        elif operation == "reconcile":
            value = core.reconcile(items, expected, portfolio.current_ideas(), True)
            field = "reconciliation_sha256"
        else:
            value, checkpoint, packet = core.select(items, expected, payload["candidate_id"], True)
            field = "selection_sha256"
    response = {
        "format": "openworkgraph.implementation-cross-packet-response.v1",
        "operation": operation, "artifact_sha256": value[field], "inventory_sha256": value["inventory_sha256"],
        "artifact_json": contract._json(value).decode("utf-8"), "execution_authorized": False,
        "external_sharing_authorized": False, "portfolio_written": False, "external_model_invoked": False,
    }
    if checkpoint is not None:
        response["checkpoint_json"] = contract._json(checkpoint).decode("utf-8")
        response["packet_preview"] = packet
    return response


async def respond(request, operation):
    payload = await batch.body(request)
    try:
        result = await run_in_threadpool(documents, payload, operation)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
        raise HTTPException(422, "Cross-packet operation refused; inspect exact reviewed checkpoints, independent inventory pin and declared scenario inputs") from None
    batch.require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/ai-opportunity-handoff/cross-packet-inventory")
async def inventory(request: Request):
    return await respond(request, "inventory")


@router.post("/v1/ai-opportunity-handoff/cross-packet-worklist")
async def worklist(request: Request):
    return await respond(request, "worklist")


@router.post("/v1/ai-opportunity-handoff/cross-packet-compare")
async def compare(request: Request):
    return await respond(request, "compare")


@router.post("/v1/ai-opportunity-handoff/cross-packet-reconcile")
async def reconcile(request: Request):
    return await respond(request, "reconcile")


@router.post("/v1/ai-opportunity-handoff/cross-packet-select")
async def select(request: Request):
    return await respond(request, "select")


@router.get("/ai-implementation-cross-packet.js", include_in_schema=False)
def script():
    return FileResponse(SCRIPT, media_type="application/javascript", headers={"Cache-Control": "no-store"})
