"""Local retained cost-model management and process-cost analysis.

Existing pricing models remain managed with the retained log. This router
does not create new stores, grant access, or authorize financial decisions.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from . import event_log_workspace as workspace
from .event_log_http import require_event_log_dashboard, respond as _respond
from .local_auth import dashboard_session_valid
from .route_json import read_json_body as _json_body

router = APIRouter()


def _require_dashboard(request: Request) -> None:
    require_event_log_dashboard(request, dashboard_session_valid)


@router.get("/v1/event-logs/{log_id}/cost-model")
def event_log_cost_model(request: Request, log_id: str):
    """The log's saved cost model, or null when none is saved."""
    from . import event_log_costs as cost_model
    _require_dashboard(request)
    result = _respond(lambda: {"log_id": log_id, "saved": cost_model.saved_model(log_id)})
    _require_dashboard(request)
    return result


@router.post("/v1/event-logs/{log_id}/cost-model")
async def event_log_save_cost_model(request: Request, log_id: str):
    """Keep the analyst's prices with the log; the report then includes a cost section."""
    from . import event_log_costs as cost_model
    _require_dashboard(request)
    spec = await _json_body(request, "cost model", strict=True, limit=cost_model.MAX_REQUEST_BYTES)
    _require_dashboard(request)
    try:
        result = await run_in_threadpool(cost_model.save_model, log_id, spec)
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/{log_id}/cost-model/preview")
async def event_log_preview_cost_model(request: Request, log_id: str):
    from . import event_log_costs as cost_model
    _require_dashboard(request)
    spec = await _json_body(request, "cost model file", strict=True, limit=cost_model.MAX_REQUEST_BYTES)
    result = await run_in_threadpool(_respond, cost_model.preview_model, log_id, spec)
    _require_dashboard(request)
    return result


@router.post("/v1/event-logs/{log_id}/cost-model/delete")
def event_log_delete_cost_model(request: Request, log_id: str):
    from . import event_log_costs as cost_model
    _require_dashboard(request)
    result = _respond(cost_model.delete_model, log_id)
    _require_dashboard(request)
    return result


@router.post("/v1/event-logs/{log_id}/costs")
async def event_log_costs(request: Request, log_id: str):
    """Process cost from a user-supplied cost model: per case, activity, variant and resource."""
    from . import event_log_costs as cost_model
    _require_dashboard(request)
    spec = await _json_body(request, "cost model", strict=True, limit=cost_model.MAX_REQUEST_BYTES)
    try:
        result = await run_in_threadpool(cost_model.costs, log_id, spec)
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/{log_id}/costs/cases")
async def event_log_cost_cases(request: Request, log_id: str):
    from . import event_log_costs as cost_model
    _require_dashboard(request)
    spec = await _json_body(request, "case cost settings", strict=True, limit=cost_model.MAX_REQUEST_BYTES)
    result = await run_in_threadpool(_respond, cost_model.case_costs, log_id, spec)
    _require_dashboard(request)
    return result
