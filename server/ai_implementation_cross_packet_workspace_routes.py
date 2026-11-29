"""Local private workspace replay and external advice draft review routes."""
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from shared import ai_implementation_cross_packet_checkpoint as checkpoint
from shared import ai_implementation_cross_packet_advice as advice
from shared import ai_implementation_cross_packet_portfolio as core
from shared import ai_implementation_review as contract
from . import ai_implementation_batch_routes as batch

router = APIRouter()
DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard"
FIELDS = {
    "workspace-create": {"inputs", "confirmed"},
    "workspace-restore": {"workspace_json", "expected_workspace_sha256", "confirmed"},
    "advice-prepare": {"items", "expected_inventory_sha256", "scope", "confirmed"},
    "advice-review": {"items", "expected_inventory_sha256", "scope", "expected_handoff_sha256", "advice_json", "confirmed"},
}


def encode(value):
    return contract._json(value).decode("utf-8")


def documents(payload, operation):
    core.exact(payload, FIELDS[operation], "cross-packet workspace or advice request")
    core.require(payload["confirmed"] is True, "Explicit local review required")
    common = {"format": "openworkgraph.implementation-cross-packet-workspace-response.v1",
              "operation": operation, "execution_authorized": False, "portfolio_written": False,
              "external_model_invoked": False, "external_sharing_authorized": False}
    if operation.startswith("workspace-"):
        if operation == "workspace-create":
            value, replay = checkpoint.create(payload["inputs"], True)
        else:
            value, replay = checkpoint.restore(payload["workspace_json"], payload["expected_workspace_sha256"], True)
        result = {**common, "workspace_sha256": value["workspace_sha256"], "workspace_json": encode(value),
                  "retained_stage": value["retained_stage"], "current_portfolio_snapshot_restored": False,
                  "editor_selection_restored": False, "final_confirmation_restored": False}
        if operation == "workspace-restore":
            result["inventory_json"] = encode(replay["inventory"])
            result["comparison_json"] = None if replay["comparison"] is None else encode(replay["comparison"])
        return result
    args = (payload["items"], payload["expected_inventory_sha256"], payload["scope"])
    if operation == "advice-prepare":
        value = advice.prepare(*args, True)
        field = "handoff_sha256"
    else:
        value = advice.review(*args, payload["expected_handoff_sha256"], payload["advice_json"], True)
        field = "advice_review_sha256"
    return {**common, "artifact_sha256": value[field], "inventory_sha256": value["inventory_sha256"], "artifact_json": encode(value)}


async def respond(request, operation):
    payload = await batch.body(request)
    try:
        result = await run_in_threadpool(documents, payload, operation)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
        raise HTTPException(422, "Cross-packet workspace or advice refused; inspect exact original candidates, independent pins and explicit dispositions") from None
    batch.require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/ai-opportunity-handoff/cross-packet-workspace-create")
async def workspace_create(request: Request):
    return await respond(request, "workspace-create")


@router.post("/v1/ai-opportunity-handoff/cross-packet-workspace-restore")
async def workspace_restore(request: Request):
    return await respond(request, "workspace-restore")


@router.post("/v1/ai-opportunity-handoff/cross-packet-advice-prepare")
async def advice_prepare(request: Request):
    return await respond(request, "advice-prepare")


@router.post("/v1/ai-opportunity-handoff/cross-packet-advice-review")
async def advice_review(request: Request):
    return await respond(request, "advice-review")


@router.get("/ai-implementation-cross-packet-workspace.js", include_in_schema=False)
def workspace_script():
    return FileResponse(DASHBOARD / "ai_implementation_cross_packet_workspace.js", media_type="application/javascript",
                        headers={"Cache-Control": "no-store"})


@router.get("/ai-implementation-cross-packet-advice.js", include_in_schema=False)
def advice_script():
    return FileResponse(DASHBOARD / "ai_implementation_cross_packet_advice.js", media_type="application/javascript",
                        headers={"Cache-Control": "no-store"})
