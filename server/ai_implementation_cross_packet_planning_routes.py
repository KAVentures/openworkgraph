"""Explicit cross-packet planning update through the existing pipeline lock."""
from contextlib import closing
from pathlib import Path
import sqlite3

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from shared import ai_implementation_cross_packet_portfolio as core
from shared import ai_implementation_cross_packet_planning as planning
from . import ai_implementation_batch_routes as batch

router = APIRouter()
SCRIPT = Path(__file__).resolve().parents[1] / "dashboard" / "ai_implementation_cross_packet_planning.js"
FIELDS = {"items", "expected_inventory_sha256", "worklist_json", "expected_comparison_sha256",
          "expected_reconciliation_sha256", "candidate_id", "budget_estimate", "confirmed"}


def _pipeline():
    from . import automation_pipeline
    return automation_pipeline


def operation(request, payload, committing):
    fields = FIELDS | {"expected_preview_sha256", "confirm_save_planning"} if committing else FIELDS
    core.exact(payload, fields, "cross-packet planning request")
    core.require(payload["confirmed"] is True, "Explicit exact scenario planning review required")
    if committing:
        core.require(payload["confirm_save_planning"] is True, "Explicit single-idea planning save required")
        core.pin(payload["expected_preview_sha256"])
    plan = core.decode(payload["worklist_json"], core.MAX_PLAN_BYTES)
    pipe = _pipeline()
    batch.require_dashboard(request)
    with pipe._LOCK, closing(pipe._connect()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE" if committing else "BEGIN")
        batch.require_dashboard(request)
        ideas = [pipe._public(row) for row in conn.execute("SELECT * FROM ideas ORDER BY idea_id").fetchall()]
        value = planning.preview(payload["items"], payload["expected_inventory_sha256"], plan,
                                 payload["expected_comparison_sha256"], payload["expected_reconciliation_sha256"],
                                 payload["candidate_id"], payload["budget_estimate"], ideas, True)
        if not committing:
            return value
        core.require(value["preview_sha256"] == payload["expected_preview_sha256"], "Exact planning preview changed")
        # Same SQLite write transaction protects every prerequisite revision
        # and graph edge checked by the preview against other local processes.
        batch.require_dashboard(request)
        checked = pipe._validate(pipe.Planning, value["proposed_planning"])
        saved = pipe._save_planning(conn, value["idea_id"], checked)
        previous = next(i for i in ideas if i["idea_id"] == value["idea_id"])
        expected = {k: v for k, v in value["proposed_planning"].items() if k != "expected_revision"}
        core.require(saved["idea_id"] == previous["idea_id"] and saved["revision"] == previous["revision"] + 1 and
                     saved["state"] == previous["state"] and saved["assessment"] == previous["assessment"] and
                     saved.get("ai_proposal_handoff") == previous.get("ai_proposal_handoff") and
                     saved.get("planning") == expected and saved["execution_authorized"] is False,
                     "Saved planning differs from the exact selected preview")
        batch.require_dashboard(request)
    return {
        "format": "openworkgraph.implementation-cross-packet-planning-saved.v1",
        "preview_sha256": value["preview_sha256"], "inventory_sha256": value["inventory_sha256"],
        "comparison_sha256": value["comparison_sha256"], "reconciliation_sha256": value["reconciliation_sha256"],
        "candidate_id": value["candidate_id"], "idea_id": saved["idea_id"], "revision": saved["revision"],
        "state": saved["state"], "portfolio_written": True,
        "assessment_changed": False, "approval_changed": False, "new_idea_created": False,
        "execution_authorized": False, "deployment_verified": False, "external_sharing_authorized": False,
    }


async def respond(request, committing):
    payload = await batch.body(request)
    try:
        result = await run_in_threadpool(operation, request, payload, committing)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError, sqlite3.Error):
        raise HTTPException(422, "Cross-packet planning refused; reconcile exact current saved lineage and inspect assumptions, dependencies and preview again") from None
    batch.require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/ai-opportunity-handoff/cross-packet-planning-preview")
async def preview(request: Request):
    return await respond(request, False)


@router.post("/v1/ai-opportunity-handoff/cross-packet-planning-confirm")
async def confirm(request: Request):
    return await respond(request, True)


@router.get("/ai-implementation-cross-packet-planning.js", include_in_schema=False)
def script():
    return FileResponse(SCRIPT, media_type="application/javascript", headers={"Cache-Control": "no-store"})
