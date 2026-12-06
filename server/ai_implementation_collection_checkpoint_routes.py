"""Authenticated, read-only local collection checkpoint replay."""
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from shared import ai_implementation_collection_checkpoint as checkpoint
from shared import ai_implementation_evidence_collection as collection
from shared import ai_implementation_review as contract
from . import ai_implementation_batch_routes as batch

router = APIRouter()
SCRIPT = Path(__file__).resolve().parents[1] / "dashboard" / "ai_implementation_collection_checkpoint.js"


def documents(payload, restoring):
    if restoring:
        collection.exact(payload, {"checkpoint_json", "expected_checkpoint_sha256", "confirmed"}, "private collection restore")
        value, replay = checkpoint.restore(payload["checkpoint_json"], payload["expected_checkpoint_sha256"], confirmed=payload["confirmed"])
    else:
        collection.exact(payload, {"inputs", "confirmed"}, "private collection checkpoint")
        value, replay = checkpoint.create(payload["inputs"], confirmed=payload["confirmed"])
    result = {
        "format": "openworkgraph.implementation-evidence-collection-checkpoint-response.v1",
        "checkpoint_sha256": value["checkpoint_sha256"],
        "checkpoint_json": contract._json(value).decode("utf-8"),
        "retained_stage": value["retained_stage"], "external_sharing_authorized": False,
        "execution_authorized": False, "portfolio_written": False, "approval_restored": False,
        "final_editor_selection_restored": False,
    }
    if restoring:
        result.update({
            "plan_json": contract._json(replay["plan"]).decode("utf-8"),
            "report_json": contract._json(replay["report"]).decode("utf-8") if replay["report"] is not None else None,
            "receipt_json": contract._json(replay["receipt"]).decode("utf-8") if replay["receipt"] is not None else None,
            "packet_preview": replay["packet_preview"],
        })
    return result


async def respond(request, restoring):
    payload = await batch.body(request)
    try:
        result = await run_in_threadpool(documents, payload, restoring)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
        raise HTTPException(422, "Private collection checkpoint refused; inspect exact original plan, all retained read dispositions and stage digests") from None
    batch.require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/ai-opportunity-handoff/evidence-collection-checkpoint")
async def create(request: Request):
    return await respond(request, False)


@router.post("/v1/ai-opportunity-handoff/evidence-collection-restore")
async def restore(request: Request):
    return await respond(request, True)


@router.get("/ai-implementation-collection-checkpoint.js", include_in_schema=False)
def script():
    return FileResponse(SCRIPT, media_type="application/javascript", headers={"Cache-Control": "no-store"})
