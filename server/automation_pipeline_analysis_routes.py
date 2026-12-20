"""Optional read-only pipeline scenario and planning analysis endpoints.

No retained opportunity, project, measurement or source-management routes
are owned here. Mount before the retained idea-ID catch-all routes.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from . import automation_pipeline as pipeline
from .automation_pipeline_http import _require_dashboard, _respond, _benefit

router = APIRouter()


@router.get("/v1/automation-pipeline/ranking.csv")
def export_implementation_ranking(request: Request, team: str | None = Query(default=None, max_length=80),
                                  order: str = Query(default="weighted_hours", max_length=20)):
    _require_dashboard(request)
    try:
        body = pipeline.export_ranking_csv(team, order)
    except pipeline.PipelineError as exc:
        raise HTTPException(422, str(exc)) from None
    return Response(body, media_type="text/csv", headers={
        "Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="implementation-ranking.csv"'})


@router.get("/v1/automation-pipeline/ranking")
def implementation_ranking(request: Request, team: str | None = None,
                           order: str = Query(default="weighted_hours", max_length=20)):
    _require_dashboard(request)
    if team is not None and len(team) > 80:
        raise HTTPException(status_code=400, detail="team must be at most 80 characters")
    return _respond(lambda: pipeline.implementation_ranking(team, order))




@router.get("/v1/automation-pipeline/budget-scenario/inventory")
async def portfolio_budget_inventory(request: Request):
    from . import automation_budget_scenario as scenario
    _require_dashboard(request)
    return await run_in_threadpool(_respond, scenario.inventory)


@router.post("/v1/automation-pipeline/budget-scenario")
async def portfolio_budget_scenario(request: Request):
    from . import automation_budget_scenario as scenario
    from .route_json import read_json_body as _json_body
    _require_dashboard(request)
    spec = await _json_body(request, "portfolio budget scenario", strict=True, limit=16384)
    _require_dashboard(request)
    return await run_in_threadpool(_respond, scenario.solve, spec)


@router.get("/v1/automation-pipeline/resource-schedule/inventory")
async def resource_schedule_inventory(request: Request):
    from . import automation_resource_schedule as schedule
    _require_dashboard(request)
    return await run_in_threadpool(_respond, schedule.inventory)


@router.post("/v1/automation-pipeline/resource-schedule")
async def resource_schedule(request: Request):
    from . import automation_resource_schedule as schedule
    from .route_json import read_json_body as _json_body
    _require_dashboard(request)
    spec = await _json_body(request, "portfolio resource schedule", strict=True, limit=32768)
    _require_dashboard(request)
    response = await run_in_threadpool(_respond, schedule.solve, spec)
    _require_dashboard(request)
    return response


@router.get("/v1/automation-pipeline/benefit-overlap")
def benefit_overlap_review(request: Request):
    """Read-only potential benefit duplication review, never an aggregate savings claim."""
    _require_dashboard(request)
    from . import automation_benefit_overlap
    return JSONResponse(automation_benefit_overlap.review(), headers={"Cache-Control": "no-store"})


@router.get("/v1/automation-pipeline/benefit-readiness")
def benefit_evidence_readiness(request: Request):
    """One bounded human review worklist; never an additive realized-savings claim."""
    _require_dashboard(request)
    from . import automation_benefit_readiness
    return JSONResponse(automation_benefit_readiness.review(),
                        headers={"Cache-Control": "no-store"})


@router.get("/v1/automation-pipeline/dependency-schedule")
def dependency_schedule_review(request: Request):
    """Bounded human review of declared dependency timing, no delivery predictions."""
    _require_dashboard(request)
    from . import automation_dependency_schedule
    return JSONResponse(automation_dependency_schedule.review(), headers={"Cache-Control": "no-store"})


@router.get("/v1/automation-pipeline/{idea_id}/quality-benefit/inventory")
async def quality_benefit_inventory(request: Request, idea_id: str):
    from . import automation_quality_benefit as quality
    _require_dashboard(request)
    return await run_in_threadpool(_benefit, quality.inventory, idea_id)


@router.post("/v1/automation-pipeline/{idea_id}/quality-benefit")
async def quality_benefit_scenario(request: Request, idea_id: str):
    from . import automation_quality_benefit as quality
    from .route_json import read_json_body as _json_body
    _require_dashboard(request)
    spec = await _json_body(request, "quality and adoption scenario", strict=True, limit=65536)
    _require_dashboard(request)
    return await run_in_threadpool(_benefit, quality.analyze, idea_id, spec)


@router.get("/v1/automation-pipeline/{idea_id}/investment-case/inventory")
async def investment_case_inventory(request: Request, idea_id: str):
    from . import automation_investment_case as investment
    _require_dashboard(request)
    response = await run_in_threadpool(_benefit, investment.inventory, idea_id)
    _require_dashboard(request)
    return response


@router.post("/v1/automation-pipeline/{idea_id}/investment-case")
async def investment_case(request: Request, idea_id: str):
    from . import automation_investment_case as investment
    from .route_json import read_json_body as _json_body
    _require_dashboard(request)
    spec = await _json_body(request, "phased investment business case", strict=True, limit=65536)
    _require_dashboard(request)
    response = await run_in_threadpool(_benefit, investment.evaluate, idea_id, spec)
    _require_dashboard(request)
    return response


@router.post("/v1/automation-pipeline/{idea_id}/investment-case/stress")
async def review(request: Request, idea_id: str):
    from .route_json import read_json_body as _json_body
    from . import automation_investment_stress as stress
    _require_dashboard(request)
    payload = await _json_body(request, "investment stress review", strict=True, limit=65536)
    _require_dashboard(request)
    result = await run_in_threadpool(_benefit, stress.evaluate, idea_id, payload)
    _require_dashboard(request)
    return result
