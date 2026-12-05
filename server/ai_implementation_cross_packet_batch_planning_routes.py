"""Authenticated all-or-nothing planning updates through ordinary row governance."""
from contextlib import closing
from pathlib import Path
import sqlite3

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from shared import ai_implementation_cross_packet_portfolio as core
from shared import ai_implementation_cross_packet_batch_planning as batch_plan
from . import ai_implementation_batch_routes as batch

router = APIRouter()
SCRIPT = Path(__file__).resolve().parents[1] / "dashboard" / "ai_implementation_cross_packet_batch_planning.js"
FIELDS = {"items", "expected_inventory_sha256", "worklist_json", "expected_comparison_sha256",
          "expected_reconciliation_sha256", "selected_updates", "confirmed"}


def _pipeline():
    from . import automation_pipeline
    return automation_pipeline


def operation(request, payload, committing):
    fields = FIELDS | {"expected_batch_planning_preview_sha256", "confirm_save_all_selected"} if committing else FIELDS
    core.exact(payload, fields, "cross-packet batch planning request")
    core.require(payload["confirmed"] is True, "Explicit selected planning review required")
    if committing:
        core.require(payload["confirm_save_all_selected"] is True, "Explicit atomic save confirmation required")
        core.pin(payload["expected_batch_planning_preview_sha256"])
    spec = core.decode(payload["worklist_json"], core.MAX_PLAN_BYTES)
    pipe = _pipeline()
    batch.require_dashboard(request)
    with pipe._LOCK, closing(pipe._connect()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE" if committing else "BEGIN")
        batch.require_dashboard(request)
        ideas = [pipe._public(row) for row in conn.execute("SELECT * FROM ideas ORDER BY idea_id").fetchall()]
        preview = batch_plan.prepare(payload["items"], payload["expected_inventory_sha256"], spec,
            payload["expected_comparison_sha256"], payload["expected_reconciliation_sha256"],
            payload["selected_updates"], ideas, True)
        if not committing:
            return preview
        core.require(preview["batch_planning_preview_sha256"] == payload["expected_batch_planning_preview_sha256"],
                     "Exact batch planning preview changed")
        by_id = {i["idea_id"]: i for i in ideas}
        checked = [(row["idea_id"], pipe._validate(pipe.Planning, row["proposed_planning"]))
                   for row in preview["planning_previews"]]
        batch.require_dashboard(request)
        # Each ordinary update only adds edges. Every intermediate graph is a
        # subgraph of the checked final acyclic graph. One connection, one
        # transaction: a later refusal rolls back every earlier update.
        saved = []
        for idea_id, planning in checked:
            batch.require_dashboard(request)
            saved.append(pipe._save_planning(conn, idea_id, planning))
        final = {i["idea_id"]: i for i in (pipe._public(row) for row in conn.execute("SELECT * FROM ideas ORDER BY idea_id").fetchall())}
        selected_ids = {k for k, _ in checked}
        core.require(set(final) == set(by_id) and all(final[k] == old for k, old in by_id.items() if k not in selected_ids),
                     "Unselected portfolio records changed")
        core.require(all(final[i["idea_id"]] == i for i in saved), "Actual saved records differ from returned records")
        value = batch_plan.result(preview, saved, [by_id[k] for k, _ in checked], pipe._dependency_graph(conn))
        batch.require_dashboard(request)
        return value


async def respond(request, committing):
    payload = await batch.body(request)
    try:
        result = await run_in_threadpool(operation, request, payload, committing)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError, sqlite3.Error):
        raise HTTPException(422, "Batch planning refused; reconcile the current portfolio and inspect exact selected updates and combined dependencies") from None
    batch.require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/ai-opportunity-handoff/cross-packet-batch-planning-preview")
async def preview(request: Request):
    return await respond(request, False)


@router.post("/v1/ai-opportunity-handoff/cross-packet-batch-planning-confirm")
async def confirm(request: Request):
    return await respond(request, True)


@router.get("/ai-implementation-cross-packet-batch-planning.js", include_in_schema=False)
def script():
    return FileResponse(SCRIPT, media_type="application/javascript", headers={"Cache-Control": "no-store"})
