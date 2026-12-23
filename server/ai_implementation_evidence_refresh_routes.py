"""Authenticated, read-only exact original/fresh proposal handoff routes."""
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pathlib import Path
from starlette.concurrency import run_in_threadpool

from shared import ai_implementation_evidence_refresh as refresh
from shared import ai_implementation_review as contract
from shared import ai_implementation_packet as packet_handoff
from . import ai_implementation_batch_routes as batch

router = APIRouter()
SCRIPT = Path(__file__).resolve().parents[1] / "dashboard" / "ai_implementation_evidence_refresh.js"
COMMON = {
    "original_sources", "original_proposal_json", "original_packet_sha256", "original_proposal_sha256",
    "fresh_sources", "fresh_packet_sha256", "fresh_max_bytes", "confirmed",
}
FIELDS = {
    "compare": COMMON,
    "author": COMMON | {"expected_comparison_sha256", "include_original_evidence"},
    "review": COMMON | {"expected_comparison_sha256", "expected_authoring_sha256", "include_original_evidence", "revised_proposal_json"},
}


def source_texts(value):
    refresh.require(isinstance(value, list) and 1 <= len(value) <= contract.MAX_BUNDLES and
                    all(isinstance(s, str) and 0 < len(s.encode("utf-8")) <= refresh.MAX_INPUT_BYTES for s in value),
                    "Select exact original source JSON texts")
    return value


def proposal_text(value):
    refresh.require(isinstance(value, str) and 0 < len(value.encode("utf-8")) <= refresh.MAX_PROPOSAL_BYTES,
                    "Select a bounded exact proposal JSON text")
    return value


def documents(payload, operation):
    refresh.require(operation in FIELDS and isinstance(payload, dict) and set(payload) == FIELDS[operation],
                    "Exact fresh evidence revision inputs required")
    refresh.require(payload["confirmed"] is True, "Explicit confirmation required")
    original_texts = source_texts(payload["original_sources"])
    fresh_texts = source_texts(payload["fresh_sources"])
    original_raw = proposal_text(payload["original_proposal_json"])
    original = [batch.decode(s) for s in original_texts]
    fresh = [batch.decode(s) for s in fresh_texts]
    proposal = batch.decode(original_raw)
    args = (original, proposal, fresh)
    kwargs = {k: payload[k] for k in ("original_packet_sha256", "original_proposal_sha256",
                                       "fresh_packet_sha256", "fresh_max_bytes", "confirmed")}
    if operation == "compare":
        result = refresh.compare(*args, **kwargs)
        pin = "comparison_sha256"
    elif operation == "author":
        result = refresh.authoring(*args, expected_comparison_sha256=payload["expected_comparison_sha256"],
                                   include_original_evidence=payload["include_original_evidence"], **kwargs)
        pin = "authoring_sha256"
    else:
        candidate_raw = proposal_text(payload["revised_proposal_json"])
        candidate = batch.decode(candidate_raw)
        result, preview = refresh.review_revision(*args, candidate,
            expected_comparison_sha256=payload["expected_comparison_sha256"],
            expected_authoring_sha256=payload["expected_authoring_sha256"],
            include_original_evidence=payload["include_original_evidence"], **kwargs)
        pin = "revision_sha256"
        prepared = packet_handoff.preview(fresh, payload["fresh_max_bytes"])
        refresh.require(prepared["packet_sha256"] == result["fresh_packet_sha256"], "Fresh packet preparation changed")
    response = {
        "format": "openworkgraph.ai-implementation-evidence-refresh-result.v1",
        "operation": operation, "artifact_sha256": result[pin],
        "artifact_json": contract._json(result).decode("utf-8"),
        "original_packet_sha256": payload["original_packet_sha256"],
        "fresh_packet_sha256": payload["fresh_packet_sha256"],
        "execution_authorized": False, "external_sharing_authorized": False,
        "portfolio_written": False, "external_model_invoked": False,
    }
    if operation == "review":
        response.update({"fresh_packet_preview": prepared, "fresh_structural_preview": preview})
    return response


async def process(request, operation):
    payload = await batch.body(request)
    try:
        result = await run_in_threadpool(documents, payload, operation)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
        raise HTTPException(422, "Evidence refresh refused; inspect exact original/fresh inputs, review pins and budget") from None
    batch.require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/ai-opportunity-handoff/evidence-refresh-compare")
async def compare(request: Request):
    return await process(request, "compare")


@router.post("/v1/ai-opportunity-handoff/evidence-refresh-author")
async def author(request: Request):
    return await process(request, "author")


@router.post("/v1/ai-opportunity-handoff/evidence-refresh-review")
async def review(request: Request):
    return await process(request, "review")


@router.get("/ai-implementation-evidence-refresh.js", include_in_schema=False)
def script():
    return FileResponse(SCRIPT, media_type="application/javascript", headers={"Cache-Control": "no-store"})
