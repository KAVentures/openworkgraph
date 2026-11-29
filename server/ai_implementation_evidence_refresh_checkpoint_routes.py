"""Read-only authenticated private checkpoint preparation and replay."""
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from shared import ai_implementation_evidence_refresh_checkpoint as checkpoint
from shared import ai_implementation_review as contract
from . import ai_implementation_batch_routes as batch

router = APIRouter()


def documents(payload, restoring):
    if restoring:
        checkpoint.exact(payload, {"checkpoint_json", "expected_checkpoint_sha256", "confirmed"}, "private restore request")
        value, replay = checkpoint.restore(payload["checkpoint_json"], payload["expected_checkpoint_sha256"], confirmed=payload["confirmed"])
    else:
        checkpoint.exact(payload, {"inputs", "confirmed"}, "private checkpoint request")
        value, replay = checkpoint.create(payload["inputs"], confirmed=payload["confirmed"])
    result = {
        "format": "openworkgraph.ai-implementation-evidence-refresh-checkpoint-result.v1",
        "checkpoint_sha256": value["checkpoint_sha256"],
        "checkpoint_json": contract._json(value).decode("utf-8"),
        "retained_stage": value["retained_stage"], "external_sharing_authorized": False,
        "execution_authorized": False, "portfolio_written": False, "approval_restored": False,
    }
    if restoring:
        # Keep server-canonical JSON texts intact. Browser reserialization of
        # captured numeric fields is not a valid exact original packet.
        result.update({
            "original_packet_preview": replay["original_packet_preview"],
            "original_structural_preview": replay["original_structural_preview"],
            "fresh_packet_preview": replay["fresh_packet_preview"],
            "fresh_structural_preview": replay["fresh_structural_preview"],
            "comparison_json": contract._json(replay["comparison"]).decode("utf-8"),
            "authoring_json": contract._json(replay["authoring"]).decode("utf-8") if replay["authoring"] is not None else None,
            "revision_json": contract._json(replay["revision"]).decode("utf-8") if replay["revision"] is not None else None,
        })
    return result


async def process(request, restoring):
    payload = await batch.body(request)
    try:
        result = await run_in_threadpool(documents, payload, restoring)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
        raise HTTPException(422, "Private revision checkpoint refused; inspect exact original/fresh inputs and retained digest") from None
    batch.require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/ai-opportunity-handoff/evidence-refresh-checkpoint")
async def create(request: Request):
    return await process(request, False)


@router.post("/v1/ai-opportunity-handoff/evidence-refresh-restore")
async def restore(request: Request):
    return await process(request, True)
