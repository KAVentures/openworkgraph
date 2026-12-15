"""Owner-only read-only event-log simulation and scenario analysis endpoints.

The simulations use existing local retained logs. No new retention, execution
or sharing authority is implied by the HTTP composition boundary.
"""
from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from . import event_log_simulation as simulation
from . import event_log_simulation_portfolio as simulation_portfolio
from . import event_log_simulation_capacity as simulation_capacity
from . import event_log_domain_packs as domain_packs
from . import event_log_workspace as workspace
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



@router.get("/v1/event-logs/{log_id}/simulation/calibration")
def event_log_simulation_calibration(request: Request, log_id: str,
                                     case_type: str | None = Query(default=None, max_length=200),
                                     max_paths: int = Query(default=10, ge=1, le=simulation.MAX_PATHS),
                                     routing: str = Query(default="paths", max_length=20),
                                     routing_context: str | None = Query(default=None, max_length=80)):
    _require_dashboard(request)
    result = _respond(simulation.calibrate, log_id, case_type, max_paths, routing=routing, routing_context=routing_context)
    _require_dashboard(request)
    return result


@router.post("/v1/event-logs/{log_id}/simulate")
async def event_log_simulate(request: Request, log_id: str,
                             case_type: str | None = Query(default=None, max_length=200)):
    _require_dashboard(request)
    scenario = await _json_body(request, "scenario")
    # CPU-bound and bounded (at most MAX_CASES cases); run off the event loop.
    try:
        result = await run_in_threadpool(simulation.what_if, log_id, scenario, case_type)
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/{log_id}/simulation/portfolio")
async def event_log_simulation_portfolio(request: Request, log_id: str,
                                         case_type: str | None = Query(default=None, max_length=200)):
    """Review 2–4 changed process simulations against one calibrated baseline."""
    _require_dashboard(request)
    spec = await _json_body(request, "simulation portfolio", strict=True, limit=65536)
    try:
        result = await run_in_threadpool(simulation_portfolio.compare, log_id, spec, case_type)
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.post("/v1/event-logs/{log_id}/simulation/capacity-grid")
async def event_log_simulation_capacity(request: Request, log_id: str,
                                       case_type: str | None = Query(default=None, max_length=200)):
    """Bounded, reproducible demand-by-design stress grid on local calibrated paths."""
    _require_dashboard(request)
    spec = await _json_body(request, "capacity grid", strict=True, limit=65536)
    result = await run_in_threadpool(_respond, simulation_capacity.run_grid, log_id, spec, case_type)
    _require_dashboard(request)
    return result


@router.post("/v1/event-logs/{log_id}/simulation/temporal-sensitivity")
async def event_log_simulation_temporal_sensitivity(request: Request, log_id: str,
                                          case_type: str | None = Query(default=None, max_length=200)):
    from . import event_log_simulation_temporal as temporal
    _require_dashboard(request)
    spec = await _json_body(request, "temporal validation settings", strict=True, limit=16384)
    result = await run_in_threadpool(_respond, temporal.review, log_id, spec, case_type)
    _require_dashboard(request)
    return result


@router.post("/v1/event-logs/{log_id}/simulation/validation")
async def event_log_simulation_validation(request: Request, log_id: str,
                                          case_type: str | None = Query(default=None, max_length=200)):
    _require_dashboard(request)
    spec = await _json_body(request, "validation settings")
    try:
        result = await run_in_threadpool(simulation.validate, log_id, spec, case_type)
    except workspace.EventLogWorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    _require_dashboard(request)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})
