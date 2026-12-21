"""Authenticated all-or-nothing registration of selected ordinary reviewed ideas."""
from contextlib import closing
from pathlib import Path
import sqlite3

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from shared import ai_implementation_cross_packet_portfolio as core
from shared import ai_implementation_cross_packet_registration as registration
from . import ai_implementation_batch_routes as batch

router = APIRouter()
SCRIPT = Path(__file__).resolve().parents[1] / "dashboard" / "ai_implementation_cross_packet_registration.js"
FIELDS = {"items", "expected_inventory_sha256", "expected_reconciliation_sha256", "selected_candidates", "confirmed"}


def _pipeline():
    from . import automation_pipeline
    return automation_pipeline


def operation(request, payload, committing):
    fields = FIELDS | {"expected_registration_preview_sha256", "confirm_create_unassessed_ideas"} if committing else FIELDS
    core.exact(payload, fields, "cross-packet registration request")
    core.require(payload["confirmed"] is True, "Explicit selected original opportunity review required")
    if committing:
        core.require(payload["confirm_create_unassessed_ideas"] is True, "Explicit atomic registration confirmation required")
        core.pin(payload["expected_registration_preview_sha256"])
    pipe = _pipeline()
    batch.require_dashboard(request)
    with pipe._LOCK, closing(pipe._connect()) as conn, conn:
        # A writer transaction protects the exact current lineage and capacity
        # check against other local processes, not just this server's RLock.
        conn.execute("BEGIN IMMEDIATE" if committing else "BEGIN")
        batch.require_dashboard(request)
        ideas = [pipe._public(row) for row in conn.execute("SELECT * FROM ideas ORDER BY idea_id").fetchall()]
        preview, records = registration.prepare(payload["items"], payload["expected_inventory_sha256"],
            payload["expected_reconciliation_sha256"], payload["selected_candidates"], ideas, pipe.MAX_IDEAS, True)
        if not committing:
            return preview
        core.require(preview["registration_preview_sha256"] == payload["expected_registration_preview_sha256"],
                      "Exact registration preview changed")
        # Validate all rows before insertion. No per-row connection or commit.
        checked = [(pipe._validate(pipe.NewIdea, idea), lineage) for idea, lineage in records]
        batch.require_dashboard(request)
        created = []
        for idea, lineage in checked:
            batch.require_dashboard(request)
            created.append(pipe._insert_idea(conn, idea, ai_proposal_handoff=lineage))
        value = registration.result(preview, created)
        batch.require_dashboard(request)
        return value


async def respond(request, committing):
    payload = await batch.body(request)
    try:
        result = await run_in_threadpool(operation, request, payload, committing)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError, sqlite3.Error):
        raise HTTPException(422, "Cross-packet registration refused; refresh current portfolio and inspect exact selected original drafts and capacity") from None
    batch.require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/ai-opportunity-handoff/cross-packet-registration-preview")
async def preview(request: Request):
    return await respond(request, False)


@router.post("/v1/ai-opportunity-handoff/cross-packet-registration-confirm")
async def confirm(request: Request):
    return await respond(request, True)


@router.get("/ai-implementation-cross-packet-registration.js", include_in_schema=False)
def script():
    return FileResponse(SCRIPT, media_type="application/javascript", headers={"Cache-Control": "no-store"})
