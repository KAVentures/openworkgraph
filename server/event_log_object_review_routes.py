"""Owner-only object-centric process review, conformance and evidence export.

Retained rule-set management remains in the event-log workspace. The
standalone replay page and script contain no retained work data.
"""
from __future__ import annotations

import os
import tempfile
from typing import Any, Callable

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from . import event_log_object_constraints as object_constraints
from . import event_log_object_process_model as object_process_model
from . import event_log_object_lifecycle_review as object_lifecycle_review
from . import event_log_domain_packs as domain_packs
from . import event_log_workspace as workspace
from .db import DATA_DIR
from .local_auth import dashboard_session_valid
from .route_json import read_json_body as _json_body

router = APIRouter()


def _require_dashboard(request: Request) -> None:
    auth = str(request.headers.get("authorization") or "")
    if not auth.lower().startswith("owg-session ") or not dashboard_session_valid(auth[len("owg-session "):].strip()):
        raise HTTPException(403, "Local dashboard session required for event logs")



def _respond(operation: Callable[..., Any], *args: Any, **kwargs: Any) -> JSONResponse:
    try:
        return JSONResponse(operation(*args, **kwargs), headers={"Cache-Control": "no-store"})
    except domain_packs.DomainPackConflict as exc:
        raise HTTPException(409, str(exc)) from None
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None



@router.post("/v1/event-logs/{log_id}/object-constraints")
async def event_log_object_constraints(request: Request, log_id: str):
    _require_dashboard(request)
    spec = await _json_body(request, "object rules", strict=True)
    try:
        result = await run_in_threadpool(object_constraints.check, log_id, spec)
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/{log_id}/object-constraints/compare")
async def event_log_compare_object_constraints(request: Request, log_id: str):
    _require_dashboard(request)
    spec = await _json_body(request, "object rule comparison", strict=True)
    result = await run_in_threadpool(_respond, object_constraints.compare, log_id, spec)
    _require_dashboard(request)
    return result


@router.post("/v1/event-logs/{log_id}/object-constraints/violations")
async def event_log_object_constraint_violations(request: Request, log_id: str):
    _require_dashboard(request)
    spec = await _json_body(request, "object rule evidence", strict=True)
    result = await run_in_threadpool(_respond, object_constraints.violations, log_id, spec)
    _require_dashboard(request)
    return result


@router.post("/v1/event-logs/{log_id}/object-constraints/violations/export")
async def export_event_log_object_constraint_violations(request: Request, log_id: str):
    _require_dashboard(request)
    spec = await _json_body(request, "object rule evidence export", strict=True)

    def prepare():
        handle = tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", suffix=".review.csv",
                                             dir=str(DATA_DIR), delete=False)
        try:
            with handle:
                meta = object_constraints.export_violations(log_id, spec, handle)
        except BaseException:
            os.unlink(handle.name)
            raise
        return handle.name, meta

    try:
        filename, meta = await run_in_threadpool(prepare)
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    try:
        _require_dashboard(request)
    except BaseException:
        os.unlink(filename)
        raise
    return FileResponse(filename, media_type="text/csv", filename=f"{log_id}-object-rule-violations.review.csv",
                        headers={"Cache-Control": "no-store", "X-OWG-Rows": str(meta["violations"])},
                        background=BackgroundTask(os.unlink, filename))


@router.post("/v1/event-logs/{log_id}/object-process-model/discovery")
async def event_log_object_process_model_discovery(request: Request, log_id: str):
    _require_dashboard(request)
    spec = await _json_body(request, "object process model discovery", strict=True)
    try:
        result = await run_in_threadpool(object_process_model.discover, log_id, spec)
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/{log_id}/object-process-model/preview")
async def event_log_object_process_model_preview(request: Request, log_id: str):
    _require_dashboard(request)
    spec = await _json_body(request, "object process model", strict=True, limit=object_process_model.MAX_REQUEST_BYTES)
    result = await run_in_threadpool(_respond, object_process_model.preview, log_id, spec)
    _require_dashboard(request)
    return result


@router.post("/v1/event-logs/{log_id}/object-process-model/conformance")
async def event_log_object_process_model_conformance(request: Request, log_id: str):
    _require_dashboard(request)
    # Up to eight bounded type models (40 nodes, 100 transitions and 40 rules each).
    spec = await _json_body(request, "object process model", strict=True, limit=object_process_model.MAX_REQUEST_BYTES)
    try:
        result = await run_in_threadpool(object_process_model.check, log_id, spec)
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.get("/synchronized-object-replay")
def synchronized_object_replay_page():
    from pathlib import Path
    return FileResponse(Path(__file__).resolve().parents[1] / "dashboard" / "synchronized_object_replay.html",
        media_type="text/html", headers={"Cache-Control":"no-store", "X-Content-Type-Options":"nosniff",
        "Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"})


@router.get("/synchronized-object-replay.js")
def synchronized_object_replay_script():
    from pathlib import Path
    return FileResponse(Path(__file__).resolve().parents[1] / "dashboard" / "synchronized_object_replay.js",
                        media_type="application/javascript", headers={"Cache-Control":"no-store", "X-Content-Type-Options":"nosniff"})


@router.post("/v1/event-logs/{log_id}/object-process-model/synchronized-replay")
async def event_log_synchronized_object_replay(request: Request, log_id: str):
    """Atomic retained event membership replay with exact pinned evidence."""
    from . import event_log_synchronized_object_replay as synchronized
    _require_dashboard(request)
    spec = await _json_body(request, "synchronized object replay", strict=True,
                            limit=object_process_model.MAX_REQUEST_BYTES + 4096)
    result = await run_in_threadpool(_respond, synchronized.review, log_id, spec)
    _require_dashboard(request)
    return result


@router.post("/v1/event-logs/{log_id}/object-process-model/conformance/lifecycle-review")
async def event_log_object_lifecycle_review(request: Request, log_id: str):
    """Review exact lifecycle replay populations and their retained event evidence."""
    _require_dashboard(request)
    spec = await _json_body(request, "object lifecycle evidence", strict=True,
                            limit=object_process_model.MAX_REQUEST_BYTES + 4096)
    response = await run_in_threadpool(_respond, object_lifecycle_review.review, log_id, spec)
    _require_dashboard(request)
    return response


@router.post("/v1/event-logs/{log_id}/object-process-model/conformance/arc-evidence")
async def event_log_object_process_arc_evidence(request: Request, log_id: str):
    _require_dashboard(request)
    spec = await _json_body(request, "object arc evidence", strict=True, limit=object_process_model.MAX_REQUEST_BYTES + 4096)
    result = await run_in_threadpool(_respond, object_process_model.arc_evidence, log_id, spec)
    _require_dashboard(request)
    return result
