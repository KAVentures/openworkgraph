"""Local authenticated collection planning and exact original response reconciliation."""
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from shared import ai_implementation_evidence_collection as collection
from shared import ai_implementation_collection_authoring as authoring
from shared import ai_implementation_review as contract
from . import ai_implementation_batch_routes as batch

router = APIRouter()
SCRIPT = Path(__file__).resolve().parents[1] / "dashboard" / "ai_implementation_evidence_collection.js"
FIELDS = {
    "freeze": {"spec", "confirmed"},
    "inspect": {"plan_json", "expected_plan_sha256", "reads", "confirmed"},
    "prepare": {"plan_json", "expected_plan_sha256", "reads", "expected_report_sha256", "selection", "confirmed"},
    "author": {"plan_json", "expected_plan_sha256", "reads", "expected_report_sha256", "selection",
               "expected_selection_sha256", "authoring_options", "confirmed"},
}


def documents(payload, operation):
    collection.require(operation in FIELDS, "Unknown collection operation")
    collection.exact(payload, FIELDS[operation], "collection request")
    collection.require(payload["confirmed"] is True, "Explicit collection operation confirmation required")
    preview = None
    if operation == "freeze":
        value = collection.freeze(payload["spec"], True)
        field = "plan_sha256"
    else:
        raw = payload["plan_json"]
        collection.require(isinstance(raw, str) and 0 < len(raw.encode("utf-8")) <= collection.MAX_REPORT,
                           "Invalid original collection plan bytes")
        plan = batch.decode(raw)
        expected = payload["expected_plan_sha256"]
        if operation == "inspect":
            value = collection.report(plan, expected, payload["reads"])
            field = "report_sha256"
        elif operation == "prepare":
            value, preview = collection.prepare(plan, expected, payload["reads"], payload["expected_report_sha256"], payload["selection"], True)
            field = "selection_sha256"
        else:
            value = authoring.prepare(plan, expected, payload["reads"], payload["expected_report_sha256"],
                                      payload["selection"], payload["expected_selection_sha256"],
                                      payload["authoring_options"], confirmed=True)
            field = "authoring_sha256"
    result = {
        "format": "openworkgraph.implementation-evidence-collection-response.v1",
        "operation": operation, "artifact_sha256": value[field], "artifact_json": contract._json(value).decode("utf-8"),
        "plan_sha256": value.get("plan_sha256", value.get("original_collection_plan_sha256")),
        "execution_authorized": False, "external_sharing_authorized": False,
        "portfolio_written": False, "external_model_invoked": False,
    }
    if preview is not None:
        result["packet_preview"] = preview
    return result


async def respond(request, operation):
    payload = await batch.body(request)
    try:
        result = await run_in_threadpool(documents, payload, operation)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
        raise HTTPException(422, "Collection operation refused; inspect exact windows, original read responses, reviewed exclusions and byte budget") from None
    batch.require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/ai-opportunity-handoff/evidence-collection-freeze")
async def freeze(request: Request):
    return await respond(request, "freeze")


@router.post("/v1/ai-opportunity-handoff/evidence-collection-inspect")
async def inspect(request: Request):
    return await respond(request, "inspect")


@router.post("/v1/ai-opportunity-handoff/evidence-collection-prepare")
async def prepare(request: Request):
    return await respond(request, "prepare")


@router.post("/v1/ai-opportunity-handoff/evidence-collection-author")
async def author(request: Request):
    return await respond(request, "author")


@router.get("/ai-implementation-evidence-collection.js", include_in_schema=False)
def script():
    return FileResponse(SCRIPT, media_type="application/javascript", headers={"Cache-Control": "no-store"})
