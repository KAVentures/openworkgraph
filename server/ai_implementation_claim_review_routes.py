"""Authenticated dashboard-only claim review and feedback artifact production."""
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from shared import ai_implementation_claim_review as core
from shared import ai_implementation_review as contract
from . import ai_implementation_batch_routes as batch

router = APIRouter()
SCRIPT = Path(__file__).resolve().parents[1] / "dashboard" / "ai_implementation_claim_review.js"
BASE = {"sources", "proposal_json", "title", "description", "expected_preview_sha256"}
WITH_INVENTORY = BASE | {"expected_inventory_sha256"}
WITH_PLAN = WITH_INVENTORY | {"plan_json", "expected_plan_sha256"}
WITH_REVIEW = WITH_PLAN | {"review_json", "expected_review_sha256"}
FIELDS = {
    "inventory": BASE,
    "freeze": WITH_INVENTORY | {"plan_spec", "confirmed"},
    "review": WITH_PLAN | {"reviewer_specs", "confirmed"},
    "revalidate": WITH_REVIEW | {"confirmed"},
    "feedback": WITH_REVIEW | {"include_original_evidence", "confirmed"},
    "candidate": WITH_REVIEW | {"include_original_evidence", "expected_feedback_sha256", "candidate_proposal_json", "confirmed"},
}


def text_document(value, maximum, label):
    core.require(isinstance(value, str) and 0 < len(value.encode("utf-8")) <= maximum, f"Invalid {label} document bytes")
    return batch.decode(value)


def base(payload):
    sources = payload["sources"]
    core.require(isinstance(sources, list) and 1 <= len(sources) <= contract.MAX_BUNDLES and
                 all(isinstance(s, str) and s for s in sources), "Select exact original evidence documents")
    return {"sources": [batch.decode(s) for s in sources],
            "proposal": text_document(payload["proposal_json"], core.MAX_PROPOSAL_BYTES, "original proposal"),
            "title": payload["title"], "description": payload["description"]}


def documents(payload, operation):
    core.require(operation in FIELDS, "Unknown claim review operation")
    core.exact(payload, FIELDS[operation], "claim review request")
    b = base(payload)
    preview = payload["expected_preview_sha256"]
    if operation == "inventory":
        value = core.inventory(b, preview)
        field = "inventory_sha256"
    else:
        inv = payload["expected_inventory_sha256"]
        core.require(payload["confirmed"] is True, "Explicit review operation confirmation required")
        if operation == "freeze":
            value = core.freeze_plan(b, preview, inv, payload["plan_spec"], True)
            field = "plan_sha256"
        else:
            plan = text_document(payload["plan_json"], core.MAX_BYTES, "frozen plan")
            pp = payload["expected_plan_sha256"]
            if operation == "review":
                value = core.review(b, preview, inv, plan, pp, payload["reviewer_specs"], True)
                field = "review_sha256"
            else:
                review = text_document(payload["review_json"], core.MAX_BYTES, "retained declared review")
                rp = payload["expected_review_sha256"]
                if operation == "revalidate":
                    value = core.require_review(b, preview, inv, plan, pp, review, rp)
                    field = "review_sha256"
                elif operation == "feedback":
                    value = core.feedback(b, preview, inv, plan, pp, review, rp,
                                          include_original_evidence=payload["include_original_evidence"], confirmed=True)
                    field = "feedback_sha256"
                else:
                    value = core.candidate(b, preview, inv, plan, pp, review, rp,
                                           expected_feedback_sha256=payload["expected_feedback_sha256"],
                                           include_original_evidence=payload["include_original_evidence"],
                                           revised_proposal=text_document(payload["candidate_proposal_json"], core.MAX_PROPOSAL_BYTES, "returned proposal"),
                                           confirmed=True)
                    field = "candidate_sha256"
    return {"format": "openworkgraph.implementation-claim-review-result.v1",
            "operation": operation, "artifact_sha256": value[field], "artifact_json": contract._json(value).decode("utf-8"),
            "original_preview_sha256": preview, "execution_authorized": False,
            "external_sharing_authorized": False, "portfolio_written": False, "knowledge_written": False}


async def respond(request, operation):
    payload = await batch.body(request)
    try:
        result = await run_in_threadpool(documents, payload, operation)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
        raise HTTPException(422, "Claim review refused; check exact original evidence, frozen plan, complete declared reviews and independent pins") from None
    batch.require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/ai-opportunity-handoff/claim-review-inventory")
async def inventory(request: Request):
    return await respond(request, "inventory")


@router.post("/v1/ai-opportunity-handoff/claim-review-freeze")
async def freeze(request: Request):
    return await respond(request, "freeze")


@router.post("/v1/ai-opportunity-handoff/claim-review-review")
async def review(request: Request):
    return await respond(request, "review")


@router.post("/v1/ai-opportunity-handoff/claim-review-revalidate")
async def revalidate(request: Request):
    return await respond(request, "revalidate")


@router.post("/v1/ai-opportunity-handoff/claim-review-feedback")
async def feedback(request: Request):
    return await respond(request, "feedback")


@router.post("/v1/ai-opportunity-handoff/claim-review-candidate")
async def candidate(request: Request):
    return await respond(request, "candidate")


@router.get("/ai-implementation-claim-review.js", include_in_schema=False)
def script():
    return FileResponse(SCRIPT, media_type="application/javascript", headers={"Cache-Control": "no-store"})
